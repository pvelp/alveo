"""Recover the coordinator's local view without claiming a turn or an effect."""

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from alveo.orchestration.chat_accept import _plan, application_state
from alveo.orchestration.chat_context import Context, TurnCheck
from alveo.orchestration.chat_delivery import _revision, replay
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Board, Roster
from alveo.orchestration.chat_routing import recheck
from alveo.orchestration.coordinator_planning import plan
from alveo.orchestration.coordinator_waves import Availability
from alveo.orchestration.office_requests import OfficeChat, OfficeGroup, chat_pins, preview
from alveo.orchestration.project_chats import _check_snapshots, _coordinate
from alveo.providers.specs.speckit import list_speckit_tasks

_STOP = {
    "blocked",
    "cancelled",
    "checking",
    "combined-failure",
    "exhausted",
    "failed",
    "reconcile",
    "stale",
}
_STEPS = {
    "reconcile": "Check the original host turn. Never resend an uncertain call.",
    "wait": "Refresh the host after an active employee becomes available.",
    "observe": "Observe the recorded running turns in the original host.",
    "inspect": "Resolve the listed blockers before continuing.",
    "review": "Review the current proposal independently.",
    "test": "Check the approved scope and test the current proposal.",
    "repair": "Check the original repair allowance and author before requesting changes.",
    "integrate": "Check the complete reviewed group before preparing a combined patch.",
    "patch": "Preview delivery of the verified patch for separate approval.",
    "verify": "Verify the applied changes and check canonical acceptance separately.",
    "roster": "Review the suggested team additions against current host activity.",
    "assign": "Refresh host availability and preview a ready assignment for approval.",
    "connect": "Verify the original journal and review a roster before assigning work.",
    "select": "Select a canonical feature or local request to plan the next assignment.",
    "done": "No open tasks in the selected feature. Check acceptance evidence.",
}


def _results(
    log: ChatLog,
    store: Path,
    board: Board,
    blockers: list[str],
    context: Context | None = None,
    *,
    text_work: list[dict[str, object]] | None = None,
) -> dict[str, Any]:
    review = []
    delivery = []
    # Collapse retries per canonical task. Historical failures must not hide a later result.
    latest = {(r["feature"], r["task"]): r for r in board.results if r["task"]}
    active = {(job.feature, job.task) for job in board.pending.values()}
    completed: dict[str, set[str]] = {}
    for (feature, task), result in latest.items():
        state = str(result["state"])
        if (feature, task) in active or state == "not-sent":
            continue
        if isinstance(feature, str) and result["code"] is None:
            if feature not in completed:
                try:
                    rows = list_speckit_tasks(log.project.root, feature).tasks
                    completed[feature] = {row.id for row in rows if row.completed}
                except (ValueError, OSError):
                    completed[feature] = set()
            if task in completed[feature]:
                continue
        if state == "review":
            parent = str(result["parent"])
            if log.cancelled(parent) or not recheck(
                log.project.root,
                store,
                feature=str(feature) if feature else None,
                task=str(task),
                role=str(result["role"]),
                digest=parent,
            ):
                state = "stale"
            else:
                if context:
                    context.checked.add(str(result["token"]))
                review.append(
                    {"task": task, "role": result["role"], "feature": feature, "state": state}
                )
        if text_work is not None and result["code"] is None and state in ("review", "stale"):
            text_work.append({"role": result["role"], "state": state, "task": task})
        if state in _STOP:
            blockers.append(f"{task} · {state}")
        if context and state == "stale":
            context.flag(result, "stale-input")
    conflicts: dict[str, dict[str, object]] = {}
    for token, attempt in board.attempts.items():
        if attempt.replacement:
            continue
        job = attempt.job
        conflict = None
        step = board.next_step(token)
        if step == "patch" and attempt.integration:
            state = application_state(log, attempt.integration)
            if state == "pending":
                try:
                    _plan(log, board, attempt.integration)
                    if context and attempt.review:
                        context.checked.update((token, attempt.review.token))
                except (OSError, ValueError):
                    from alveo.orchestration.chat_conflicts import conflict_report

                    step = "stale"
                    key = attempt.integration.key
                    if key not in conflicts:
                        conflicts[key] = conflict_report(log, board, attempt.integration)
                    conflict = conflicts[key]
            else:
                step = state
        elif step not in _STOP and step != "waiting":
            try:
                revision = _revision(log, store, attempt)
                if context:
                    context.checked.add(token)
                    if attempt.review:
                        context.checked.add(attempt.review.token)
                    if set(revision.scope.create).difference(revision.changes):
                        context.flag(job, "omitted-create", attempt)
            except (OSError, ValueError):
                step = "stale"
        if context:
            if step == "stale":
                context.flag(job, "stale-input", attempt)
            elif step != "waiting":
                context.check_failures(board, attempt)
        if step in _STOP:
            blockers.append(f"{job.task} · {step}")
        delivery.append(
            {
                "task": job.task,
                "feature": job.feature,
                "role": job.role,
                "state": step,
                **({"conflict": conflict} if conflict else {}),
                "mode": "balanced" if token in board.groups else "guided",
                "test": attempt.test.state if attempt.test else None,
                "review": attempt.review.state if attempt.review else None,
                "patch_sha256": attempt.integration.patch_sha256 if attempt.integration else None,
            }
        )
    return {"review": review, "delivery": delivery}


def _next(report: dict[str, Any]) -> str:
    if report["pending"]:
        return (
            "reconcile"
            if any(
                p["state"] == "reserved"
                or any(
                    all(p[key] == issue[key] for key in ("role", "task", "feature"))
                    for issue in report["context"]
                )
                for p in report["pending"]
            )
            else "observe"
        )
    if report["blockers"]:
        return "inspect"
    for step in ("test", "repair", "review", "integrate", "patch"):
        if any(row["state"] == step for row in report["delivery"]):
            return step
    if report["review"]:
        return "review"
    if report["feature"] and any(
        row["state"] == "applied"
        and row["feature"] == report["feature"]
        and row["task"] in report["in_progress"]
        for row in report["delivery"]
    ):
        return "verify"
    if report.get("availability") and report["ready"] and not report["availability"]["slots"]:
        return "wait"
    if report.get("availability", {}).get("plan_id"):
        return "assign"
    if report.get("code_limit"):
        return "scope"
    if report["staffing"]["roles"]:
        return "roster"
    if report["open"] == 0:
        return "done"
    if not report["staff"]:
        return "connect"
    return "assign" if report["ready"] else "select"


def _decision(report: dict[str, Any]) -> dict[str, Any]:
    """Highlight owner boundaries even while an unrelated worker is still running."""
    action = report["next"]["action"]
    rows = report["delivery"]
    guided = [row for row in rows if row["mode"] == "guided"]
    owner = True
    if action == "reconcile":
        pass
    elif report["blockers"] or report["context"]:
        action = "inspect"
    elif any(row["state"] == "patch" for row in rows):
        action = "patch"
    elif report["review"]:
        action = "review"
    elif step := next(
        (
            row["state"]
            for row in guided
            if row["state"] in {"test", "repair", "review", "integrate"}
        ),
        None,
    ):
        action = step
    elif action in {"test", "repair", "review", "integrate", "wait", "observe"}:
        owner = False
    return {
        "owner_required": owner,
        "action": action,
        "detail": report["code_limit"] if action == "scope" else _STEPS[action],
        "feature": report["feature"],
        "blockers": report["blockers"],
        "signals": sorted({item["signal"] for item in report["context"]}),
        "patches": sorted({row["patch_sha256"] for row in rows if row["state"] == "patch"}),
    }


def _recorded(
    log: ChatLog,
    store: Path,
    board: Board,
    context: Context,
    *,
    text_work: list[dict[str, object]] | None = None,
) -> dict[str, Any]:
    staff = {
        role: "direct activity" if ident in board.activity else "bound"
        for role, ident in board.members.items()
    }
    pending = []
    blockers = []
    for job in board.pending.values():
        context.check_pending(log, store, job)
        staff[job.role] = job.state
        pending.append(
            {"task": job.task, "feature": job.feature, "role": job.role, "state": job.state}
        )
        if job.state == "reserved":
            blockers.append(f"{job.role} · delivery unconfirmed")
    report: dict[str, Any] = {
        "schema_version": 1,
        "provider": log.project.provider,
        "staff": staff,
        "pending": pending,
        "blockers": blockers,
        "accepted": False,
        **_results(log, store, board, blockers, context, text_work=text_work),
        "context": context.issues[:32],
        "context_remaining": max(0, len(context.issues) - 32),
        "context_health": context.health(board),
        "recovery": context.recovery,
    }
    return report


def _occupied(report: dict[str, Any], feature: str | None) -> set[str]:
    return {
        row["task"]
        for key in ("pending", "delivery", "review")
        for row in report[key]
        if row["feature"] == feature
    }


def after_completion(log: ChatLog, board: Board, feature: str, text: str) -> dict[str, Any]:
    """Estimate the next wave without changing the authoritative checklist."""
    from alveo.orchestration.batch_selection import _policy
    from alveo.orchestration.coordinator_waves import forecast, wave_limit

    report = _recorded(log, log.location[0], board, Context())
    policy = _policy(log.project.root, chat_store=log.location[0])
    capacity = policy.parallel - 1
    return forecast(text, _occupied(report, feature), wave_limit(board, capacity))


def _planning(
    log: ChatLog,
    store: Path,
    board: Board,
    feature: str | None,
    report: dict[str, Any],
    *,
    office: bool,
    availability: Availability | None = None,
) -> dict[str, Any]:
    occupied = _occupied(report, feature)
    return plan(
        log,
        store,
        board,
        feature,
        report["blockers"],
        occupied,
        office=office,
        availability=availability,
    )


def _snapshot(
    log: ChatLog,
    board: Board,
    store: Path,
    feature: str | None,
    roster: Roster | None,
    turn: TurnCheck | None = None,
    office: OfficeGroup | None = None,
    availability: Availability | None = None,
) -> dict[str, Any]:
    context = Context()
    if turn:
        context.check_turn(log, board, turn)
    report = _recorded(log, store, board, context)
    report.update(
        _planning(
            log, store, board, feature, report, office=office is not None, availability=availability
        )
    )
    if office is not None:
        if not feature:
            raise ValueError("Select the current Spec Kit feature.")
        report["office"] = preview(log, store, feature, report.pop("queue"), office)
    action = _next(report)
    report["next"] = {
        "action": action,
        "detail": report["code_limit"] if action == "scope" else _STEPS[action],
    }
    report["decision"] = _decision(report)
    if sequence := report.get("sequence"):
        waves = sequence["waves"]
        report["milestone"] = {
            **report["milestone"],
            "authorized": False,
            "projected_tasks": sum(map(len, waves)),
            "projected_waves": len(waves),
            "boundary": (
                "limit"
                if sequence["truncated"]
                else sequence["blocked"][0]["reason"]
                if sequence["blocked"]
                else "feature-end"
            ),
        }
    if roster is not None:
        if not isinstance(roster, Roster) or not set(roster.roles) <= set(
            report["staffing"]["roles"]
        ):
            raise ValueError("Select only the current proposed additions.")
        # This path can only compile a Roster preview, never approve or continue a group.
        _check_snapshots(log, board, roster.threads)
        report["roster"] = _coordinate(log, store, roster, approval=None)
    return report


def _grace_periods(report: dict[str, Any], board: Board) -> dict[str, int]:
    """Give live operations time to report. Silence never implies success."""
    blockers = report["blockers"]
    if (
        not blockers
        or report["context"]
        or report["review"]
        or any(item["state"] == "patch" for item in report["delivery"])
    ):
        return {}
    if not all(item.endswith((" · checking", " · delivery unconfirmed")) for item in blockers):
        return {}
    periods = {job.token: 30 for job in board.pending.values() if job.state == "reserved"}
    for attempt in board.attempts.values():
        execution = attempt.integration or attempt.test
        if not attempt.replacement and execution and execution.state == "checking":
            periods[execution.key] = 180
    return periods


def observations(
    root: Path,
    store: Path,
    feature: str | None = None,
    roster: Roster | None = None,
    *,
    watch: bool = False,
    until_decision: bool = False,
    turn: TurnCheck | None = None,
    office: OfficeGroup | None = None,
    availability: Availability | None = None,
) -> Iterator[dict[str, Any]]:
    """Pin the journal across observations and release the lock before yielding."""
    if availability and (watch or turn or roster or office or not feature):
        raise ValueError("Refresh availability separately with the selected feature.")
    if office and (watch or turn or roster or not feature):
        raise ValueError("Preview the office group separately with its original feature.")
    if watch and roster is not None:
        raise ValueError("Preview the roster separately from observation.")
    if turn and (watch or roster):
        raise ValueError("Check a single completed turn separately.")
    binding = previous = None
    since: dict[str, float] = {}
    while True:
        with chat_history(root, store) as log:
            if binding is not None and log.binding != binding:
                raise ValueError("The registration or journal changed. Check the original store.")
            binding = log.binding
            board = replay(log)
            report = _snapshot(log, board, store, feature, roster, turn, office, availability)
        if until_decision and watch:
            if report["decision"]["owner_required"]:
                now = time.monotonic()
                periods = _grace_periods(report, board)
                since = {key: since.get(key, now) for key in periods}
                if not periods or any(
                    now - since[key] >= timeout for key, timeout in periods.items()
                ):
                    yield report
                    return
            else:
                since.clear()
        elif report != previous:
            yield report
            previous = report
        if not watch:
            return
        time.sleep(2)


def match_chat(root: Path, store: Path, selection: OfficeChat) -> dict[str, object]:
    """Check a local role selection. No thread ID, prompt, or navigation is returned."""
    with chat_history(root, store) as log:
        board = replay(log)
        _check_snapshots(log, board, selection.threads)
        text_work: list[dict[str, object]] = []
        report = _recorded(log, store, board, Context(), text_work=text_work)
        role = selection.request.role
        ident = board.members.get(role)
        pending = next((p for p in board.pending.values() if p.role == role), None)
        running = board.running.get(pending.token) if pending else None
        expected = running if pending else board.last_turns.get(ident or "")
        if (
            selection.coordinator != board.coordinator
            or chat_pins(log, board, report, text_work).get(role) != selection.request.pin
            or not any(
                t.id == ident
                and t.turn == expected
                and t.status == ("active" if running else "idle")
                for t in selection.threads
            )
        ):
            raise ValueError("Refresh the original office and employee status.")
        return {"role": role, "state": "matched", "opened": False}
