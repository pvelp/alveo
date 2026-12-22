"""One-shot summary or a foreground observer of local journal transitions."""

import json
import sqlite3
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError

from alveo.cli._output import JsonOutput, ProjectRoot, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def _project_line(decision: dict[str, Any]) -> list[str]:
    counts = decision["summary"]
    if not counts["code_tasks"]:
        return []
    return [
        f"Project code · {counts['verified']}/{counts['code_tasks']} verified · "
        f"{counts['applied']} applied · {counts['unresolved']} unresolved · "
        f"{counts['patches_ready']} patches ready"
    ]


def _human(report: dict[str, Any]) -> str:
    lines = ["ALVEO team · recorded locally · refresh host activity before acting"]
    lines.extend(_project_line(report["decision"]))
    staff = ", ".join(f"{role} ({state})" for role, state in report["staff"].items())
    lines.append(f"Staff  {staff or 'no recorded members'}")
    if stack := report.get("stack"):
        names = ", ".join(stack["stacks"]) or "unknown"
        lines.append(f"Stack  {names} · {stack['state']}")
        if stack["checks"]:
            lines.append("Suggested checks (not run)  " + ", ".join(stack["checks"]))
    if health := report["context_health"]:
        statuses = ", ".join(f"{role} ({state})" for role, state in health.items())
        lines.append(f"Context Health · observed checks only  {statuses}")
        for role, check in report.get("context_checks", {}).items():
            if check["reason"] in {"activity", "unconfirmed", "recovered"}:
                lines.append(f"  {role} · {check['next']}")
    if report["feature"]:
        ready = ", ".join(report["ready"]) or "none"
        lines.append(f"{report['feature']}  {report['open']} open · ready {ready}")
    if sequence := report.get("sequence"):
        for i, tasks in enumerate(sequence["waves"], start=1):
            lines.append(f"Projected wave {i} · " + ", ".join(tasks))
        for hold in sequence["blocked"]:
            refs = ", ".join(hold["requires"])
            detail = f" · {refs}" if refs else ""
            lines.append(f"Held  {hold['task']} · {hold['reason']}{detail}")
        if sequence["truncated"]:
            lines.append("Forecast limited. Refresh after canonical progress.")
    if checkpoint := report.get("milestone", {}).get("code_checkpoint"):
        lines.append(f"Code planning stops at {checkpoint['task']} · {checkpoint['reason']}")
    if availability := report.get("availability"):
        mode = "Balanced code" if availability["mode"] == "balanced" else "Guided text"
        busy = ", ".join(availability["busy"]) or "none"
        lines.append(f"{mode} · {availability['slots']} slots · busy {busy}")
    for suggestion in report.get("suggested_assignments", []):
        lines.append(
            f"Suggested  {suggestion['task']} · {suggestion['role']} · {suggestion['reason']}"
        )
    for key in ("pending", "review", "delivery"):
        for item in report[key]:
            task = item["task"] or "roster"
            if item["feature"]:
                task = f"{item['feature']}/{task}"
            if key == "delivery":
                task += f" ({item['mode']})"
            lines.append(f"{key.title()}  {task} · {item['role']} · {item['state']}")
            if conflict := item.get("conflict"):
                lines.append(f"  Conflict check  {conflict['decision']}")
    if files := report["files"]:
        lines.append(f"File proposal  {files['task']} · {files['mode']}")
        for kind in ("context", "create"):
            if files[kind]:
                lines.append(f"  {kind}  {', '.join(files[kind])}")
    if report["references"]:
        lines.append("Task references (names only)  " + ", ".join(report["references"]))
    for role, reason in report["staffing"]["missing"].items():
        lines.append(f"Missing  {role} · {reason}")
    if roles := report["staffing"]["roles"]:
        lines.append("Proposed roster additions  " + ", ".join(roles))
    lines.extend(f"Blocked  {reason}" for reason in report["blockers"])
    for issue in report["context"]:
        task = f"{issue['feature']}/{issue['task']}" if issue["feature"] else issue["task"]
        lines.append(f"Context  {task} · {issue['role']} · {issue['signal']}")
        lines.append(f"  {issue['checkpoint']}  {issue['reminder']}")
    if report["context_remaining"]:
        lines.append(f"Additional context warnings  {report['context_remaining']}")
    for role, draft in report["recovery"].items():
        task = f"{draft['feature']}/{draft['task']}" if draft["feature"] else draft["task"]
        lines.append(f"Prepared for the next reviewed handoff · {role} · {task}")
        lines.append(f"  {draft['reminder']}")
    lines.append("Next  " + report["decision"]["detail"])
    return "\n".join(lines)


def _checkpoint_line(batch: dict[str, Any]) -> str:
    count = len(batch["tasks"])
    scope = ", ".join(batch["tasks"])
    if batch["features"]:
        scope = ", ".join(batch["features"]) + " · " + scope
    if batch["wave"]:
        scope += f" · wave {batch['wave']}/{batch['waves']}"
    steps = ", ".join(f"{n} {name}" for name, n in batch["steps"].items())
    combined = " · combined passed" if batch["combined"] else ""
    return (
        f"{batch['mode'].title()} · {scope} · {steps} · "
        f"{batch['tests_passed']}/{count} tested · "
        f"{batch['reviews_passed']}/{count} reviewed{combined}"
    )


def resume(
    store: Annotated[
        Path | None, typer.Option(help="Private journal. Defaults to the one from start.")
    ] = None,
    root: ProjectRoot = Path("."),
    feature: Annotated[
        str | None, typer.Option(help="Relative Spec Kit feature directory.")
    ] = None,
    quality: Annotated[
        bool, typer.Option("--quality", help="Show local outcomes by role and task type.")
    ] = False,
    notify: Annotated[
        bool, typer.Option("--notify", help="Show redacted local alerts. Add --watch for changes.")
    ] = False,
    quiet: Annotated[
        bool, typer.Option("--quiet", help="With --notify, show only blocks and decisions.")
    ] = False,
    watch: Annotated[
        bool, typer.Option("--watch", help="Print changes until Ctrl-C. No host calls.")
    ] = False,
    decisions: Annotated[
        bool,
        typer.Option(
            "--decisions",
            help="Show the next decision. With --watch wait for owner input, then exit.",
        ),
    ] = False,
    roster: Annotated[
        bool, typer.Option("--roster", help="Preview suggested roster JSON from stdin.")
    ] = False,
    office: Annotated[
        bool, typer.Option("--office", help="Preview selected office requests from JSON on stdin.")
    ] = False,
    check_turn: Annotated[
        bool, typer.Option("--check-turn", help="Check a completed turn marker from JSON on stdin.")
    ] = False,
    availability: Annotated[
        bool,
        typer.Option(
            "--availability",
            help="Suggest work from current thread observations on stdin. Defaults to Guided.",
        ),
    ] = False,
    json_output: JsonOutput = False,
) -> None:
    """Resume from the local team journal without sending or accepting work."""
    from alveo.orchestration.chat_context import TurnCheck
    from alveo.orchestration.chat_protocol import Roster
    from alveo.orchestration.coordinator import match_chat, observations
    from alveo.orchestration.coordinator_waves import Availability
    from alveo.orchestration.office_requests import OfficeChat, OfficeGroup, OfficeTarget

    activity = None
    group = None
    command = None
    turn = None
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.start_environment import default_store

    try:
        if store is None:
            store = default_store(_root_path(root))
            if not store.exists():
                raise ValueError("Run alveo start in this folder or supply the original --store.")
        if quiet and not notify:
            raise ValueError("Use --quiet with --notify.")
        if notify:
            from alveo.orchestration.notifications import notices

            if decisions or quality or roster or check_turn or office or availability:
                raise ValueError("Use --notify separately from other report modes.")
            reports = observations(root, store, feature, watch=watch, notify=True)
            for events in notices(reports, quiet=quiet):
                if json_output and (events or not watch):
                    typer.echo(json.dumps({"notifications": events}, sort_keys=True))
                elif not json_output:
                    for event in events:
                        typer.echo(f"{event['message']} ({event['count']})")
            return
        if quality:
            from alveo.orchestration import worker_quality

            if decisions or watch or roster or check_turn or office or availability:
                raise ValueError("Use --quality alone with optional --feature and --json.")
            metrics = worker_quality.quality(root, store, feature)
            typer.echo(
                json.dumps(metrics, sort_keys=True)
                if json_output
                else worker_quality.describe(metrics)
            )
            return
        if decisions and (roster or check_turn or office or availability):
            raise ValueError("Use --decisions separately from input previews.")
        if availability and (
            watch or roster or check_turn or office or not feature or sys.stdin.isatty()
        ):
            raise ValueError("Use --availability with --feature and stdin alone.")
        if office and (watch or roster or check_turn or not json_output or sys.stdin.isatty()):
            raise ValueError("Use --office with --json and stdin alone.")
        if roster or check_turn or office or availability:
            if check_turn and (watch or roster or sys.stdin.isatty()):
                raise ValueError("Use --check-turn alone with JSON on stdin.")
            if roster and (watch or not feature or not json_output or sys.stdin.isatty()):
                raise ValueError("Use --roster with --feature, --json and stdin without --watch.")
            data = sys.stdin.buffer.read(65537)
            if len(data) > 65536:
                raise ValueError("The input exceeds the size limit.")
            payload = json.loads(
                data.decode(),
                object_pairs_hook=_json_mapping,
                parse_constant=_reject_json_constant,
            )
            if availability:
                activity = Availability.model_validate(payload)
            elif office:
                if isinstance(payload, dict) and "request" in payload:
                    if feature:
                        raise ValueError("Check a single employee separately from task selection.")
                    selection = (
                        OfficeTarget.model_validate(payload)
                        if "target" in payload
                        else OfficeChat.model_validate(payload)
                    )
                    match = match_chat(root, store, selection)
                    typer.echo(json.dumps(match, sort_keys=True))
                    return
                if not feature:
                    raise ValueError("Use --feature for office task selections.")
                group = OfficeGroup.model_validate(payload)
            elif check_turn:
                turn = TurnCheck.model_validate(payload)
            else:
                command = Roster.model_validate(payload)
        for report in observations(
            root,
            store,
            feature,
            command,
            watch=watch,
            until_decision=decisions,
            turn=turn,
            office=group,
            availability=activity,
        ):
            if decisions:
                summary = report["decision"]
                actor = "Owner" if summary["owner_required"] else "Coordinator"
                lines = [
                    f"{actor} · {summary['detail']}",
                    *_project_line(summary),
                    *(_checkpoint_line(batch) for batch in summary["checkpoints"]),
                    *summary["blockers"],
                    *summary["signals"],
                    *summary["patches"],
                ]
                typer.echo(json.dumps(summary, sort_keys=True) if json_output else "\n".join(lines))
                return
            if not (watch or office or roster or check_turn or availability):
                from alveo.bootstrap.stack import advice

                report["stack"] = advice(root)
            typer.echo(json.dumps(report, sort_keys=True) if json_output else _human(report))
    except KeyboardInterrupt:
        if not watch:
            raise
    except (ValidationError, json.JSONDecodeError, RecursionError, UnicodeError, KeyError):
        fail(ValueError("Check the input JSON and original project journal."))
    except (OSError, sqlite3.Error):
        fail(ValueError("Check access to the project and its original private journal."))
    except ValueError as exc:
        fail(exc)
