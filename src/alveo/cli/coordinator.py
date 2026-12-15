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


def _human(report: dict[str, Any]) -> str:
    lines = ["ALVEO team · recorded locally · refresh host activity before acting"]
    staff = ", ".join(f"{role} ({state})" for role, state in report["staff"].items())
    lines.append(f"Staff  {staff or 'no recorded members'}")
    if report["feature"]:
        ready = ", ".join(report["ready"]) or "none"
        lines.append(f"{report['feature']}  {report['open']} open · ready {ready}")
    for key in ("pending", "review", "delivery"):
        for item in report[key]:
            task = item["task"] or "roster"
            if item["feature"]:
                task = f"{item['feature']}/{task}"
            if key == "delivery":
                task += f" ({item['mode']})"
            lines.append(f"{key.title()}  {task} · {item['role']} · {item['state']}")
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
    lines.append("Next  " + report["next"]["detail"])
    return "\n".join(lines)


def resume(
    store: Annotated[Path, typer.Option(help="Existing private journal outside the project.")],
    root: ProjectRoot = Path("."),
    feature: Annotated[
        str | None, typer.Option(help="Relative Spec Kit feature directory.")
    ] = None,
    watch: Annotated[
        bool, typer.Option("--watch", help="Print changes until Ctrl-C. No host calls.")
    ] = False,
    roster: Annotated[
        bool, typer.Option("--roster", help="Preview suggested roster JSON from stdin.")
    ] = False,
    check_turn: Annotated[
        bool, typer.Option("--check-turn", help="Check a completed turn marker from JSON on stdin.")
    ] = False,
    json_output: JsonOutput = False,
) -> None:
    """Resume from the local team journal without sending or accepting work."""
    from alveo.orchestration.chat_context import TurnCheck
    from alveo.orchestration.chat_protocol import Roster
    from alveo.orchestration.coordinator import observations

    command = None
    turn = None
    try:
        if roster or check_turn:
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
            if check_turn:
                turn = TurnCheck.model_validate(payload)
            else:
                command = Roster.model_validate(payload)
        for report in observations(root, store, feature, command, watch=watch, turn=turn):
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
