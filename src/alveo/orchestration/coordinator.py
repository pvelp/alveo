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
    log: ChatLog, store: Path, board: Board, blockers: list[str], context: Context | None = None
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
                review.append(
                    {"task": task, "role": result["role"], "feature": feature, "state": state}
                )
        if state in _STOP:
            blockers.append(f"{task} · {state}")
        if context and state == "stale":
            context.flag(result, "stale-input")
    for token, attempt in board.attempts.items():
        if attempt.replacement:
            continue
        job = attempt.job
        step = board.next_step(token)
        if step == "patch" and attempt.integration:
            state = application_state(log, attempt.integration)
            if state == "pending":
                try:
                    _plan(log, board, attempt.integration)
                except (OSError, ValueError):
                    step = "stale"
            else:
                step = state
        elif step not in _STOP and step != "waiting":
            try:
                revision = _revision(log, store, attempt)
                if context and set(revision.scope.create).difference(revision.changes):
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
    if report["staffing"]["roles"]:
        return "roster"
    if report["open"] == 0:
        return "done"
    if not report["staff"]:
        return "connect"
    return "assign" if report["ready"] else "select"


def _snapshot(
    log: ChatLog,
    store: Path,
    feature: str | None,
    roster: Roster | None,
    turn: TurnCheck | None = None,
) -> dict[str, Any]:
    board = replay(log)
    context = Context()
    if turn:
        context.check_turn(log, board, turn)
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
        **_results(log, store, board, blockers, context),
        "context": context.issues[:32],
        "context_remaining": max(0, len(context.issues) - 32),
    }
    occupied = {
        row["task"]
        for key in ("pending", "delivery", "review")
        for row in report[key]
        if row["feature"] == feature
    }
    report.update(plan(log, store, board, feature, blockers, occupied))
    action = _next(report)
    report["next"] = {"action": action, "detail": _STEPS[action]}
    if roster is not None:
        if not isinstance(roster, Roster) or not set(roster.roles) <= set(
            report["staffing"]["roles"]
        ):
            raise ValueError("Select only the current proposed additions.")
        # This path can only compile a Roster preview, never approve or continue a group.
        _check_snapshots(log, board, roster.threads)
        report["roster"] = _coordinate(log, store, roster, approval=None)
    return report


def observations(
    root: Path,
    store: Path,
    feature: str | None = None,
    roster: Roster | None = None,
    *,
    watch: bool = False,
    turn: TurnCheck | None = None,
) -> Iterator[dict[str, Any]]:
    """Pin the journal across observations and release the lock before yielding."""
    if watch and roster is not None:
        raise ValueError("Preview the roster separately from observation.")
    if turn and (watch or roster):
        raise ValueError("Check a single completed turn separately.")
    binding = previous = None
    while True:
        with chat_history(root, store) as log:
            if binding is not None and log.binding != binding:
                raise ValueError("The registration or journal changed. Check the original store.")
            binding = log.binding
            report = _snapshot(log, store, feature, roster, turn)
        if report != previous:
            yield report
            previous = report
        if not watch:
            return
        time.sleep(2)
