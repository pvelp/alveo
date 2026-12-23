"""Recover the coordinator's local view without claiming a turn or an effect."""

import time
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from alveo.orchestration import balanced
from alveo.orchestration.chat_accept import _plan, application_state
from alveo.orchestration.chat_context import Context, TurnCheck
from alveo.orchestration.chat_delivery import _revision, replay
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Board, Pending, Roster
from alveo.orchestration.chat_routing import recheck
from alveo.orchestration.coordinator_planning import plan
from alveo.orchestration.coordinator_waves import Availability
from alveo.orchestration.office_requests import (
    OfficeChat,
    OfficeGroup,
    OfficeTarget,
    chat_pins,
    preview,
)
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
    "wave": "Refresh the original roster before advancing the next approved wave.",
    "integrate": "Check the complete reviewed group before preparing a combined patch.",
    "patch": "Preview delivery of the verified patch for separate approval.",
    "verify": "Verify the applied changes and check canonical acceptance separately.",
    "roster": "Review the suggested team additions against current host activity.",
    "assign": "Refresh host availability and preview a ready assignment for approval.",
    "connect": "Verify the original journal and review a roster before assigning work.",
    "select": "Select a canonical feature or local request to plan the next assignment.",
    "done": "No open tasks in the selected feature. Check acceptance evidence.",
}


def _pending_tasks(board: Board, job: Pending) -> list[Pending]:
    """A grouped reservation occupies every task but has just one host watchdog."""
    return board.grants[board.groups[job.token]].pending if board.grouped(job.token) else [job]


def _pending_state(board: Board, job: Pending) -> str:
    gap = board.references.get(job.token)
    return "reference-required" if gap and not gap.prompt_sha256 else job.state


def _results(
    log: ChatLog,
    store: Path,
    board: Board,
    blockers: list[str],
    context: Context | None = None,
    *,
    text_work: list[dict[str, object]] | None = None,
    outcomes: dict[str, str] | None = None,
) -> dict[str, Any]:
    review = []
    delivery = []
    # Collapse retries per canonical task. Historical failures must not hide a later result.
    latest = {(r["feature"], r["task"]): r for r in board.results if r["task"]}
    active = {
        (task.feature, task.task)
        for job in board.pending.values()
        for task in _pending_tasks(board, job)
    }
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
                if outcomes is not None and state == "review":
                    outcomes[str(result["token"])] = "closed"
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
        if outcomes is not None and result["code"] is None:
            outcomes[str(result["token"])] = state
        if (
            result.get("reassess")
            and board.last_turns.get(str(result["thread"])) == result["turn"]
            and board.groups.get(str(result["token"])) not in board.stopped
        ):
            continue
        if state in _STOP:
            blockers.append(f"{task} · {result.get('stop_reason') or state}")
        if context and state == "stale":
            context.flag(result, "stale-input")
    conflicts: dict[str, dict[str, object]] = {}
    validated: set[str] = set()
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
                group = board.groups.get(token)
                if group:
                    claim = board.grants[group]
                    grant = claim.grant
                    if grant and grant.itinerary:
                        from alveo.orchestration.milestone import revalidate

                        if group not in validated:
                            revalidate(log, board, claim)
                            validated.add(group)
                        if step == "integrate" and grant.itinerary.wave < grant.itinerary.waves:
                            step = "wave"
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
        if outcomes is not None:
            outcomes[token] = step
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


def _matching_patches(report: dict[str, Any]) -> list[str]:
    # A patch can combine several tasks. Never offer just part of it.
    features: dict[str, set[str | None]] = {}
    for row in report["delivery"]:
        if row["state"] == "patch":
            features.setdefault(row["patch_sha256"], set()).add(row["feature"])
    return sorted(digest for digest, owners in features.items() if owners == {report["feature"]})


def _next(report: dict[str, Any]) -> str:
    if "reference-required" in report["watchdog"].values():
        return "inspect"
    if report["pending"]:
        return (
            "reconcile"
            if any(
                p["state"] == "reserved"
                or report.get("watchdog", {}).get(p["role"]) in {"unknown", "overdue"}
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
    for step in ("test", "repair", "review", "wave", "integrate", "patch"):
        if any(row["state"] == step for row in report["delivery"]):
            if step == "patch" and not _matching_patches(report):
                return "select"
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


def _detail(report: dict[str, Any], action: str) -> str:
    if action == "select" and any(row["state"] == "patch" for row in report["delivery"]):
        return "Select the original feature before previewing its pending patch."
    if action == "assign" and report.get("availability", {}).get("reuse"):
        return (
            "Match the requested roles and preview the Balanced group without repeating setup. "
            "Check the plan ID and verify the runner before execution."
        )
    if action == "inspect" and "reference-required" in report["watchdog"].values():
        return "Preview the missing review reference correction for separate owner approval."
    if action in ("observe", "reconcile") and report.get("wait_guidance"):
        return str(report["wait_guidance"]["detail"])
    if action == "reconcile" and any(
        status in {"overdue", "unknown"} for status in report.get("watchdog", {}).values()
    ):
        return "Check the original turn and receipt. Do not resend or cancel based on timing alone."
    if action == "scope":
        return str(report["code_limit"])
    holds = report.get("sequence", {}).get("blocked", [])
    if action == "inspect" and holds and not report["context"]:
        first = holds[0]
        task, reason = first["task"], first["reason"]
        if report["blockers"] == [f"{task} · {reason}"]:
            if reason == "manual":
                return f"Confirm the prerequisite for {task} with the owner before assignment."
            if reason == "missing" and first["requires"]:
                return f"Check the missing task {first['requires'][0]} referenced by {task}."
            if reason == "cycle":
                return f"Resolve the dependency cycle involving {task}."
            if reason == "order":
                return f"Check the task order and phase of {task} against its prerequisites."
    return _STEPS[action]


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
        action = "patch" if _matching_patches(report) else "select"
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
    elif action in {"test", "repair", "review", "wave", "integrate", "wait", "observe"}:
        owner = False
    return {
        "owner_required": owner,
        "action": action,
        "detail": _detail(report, action),
        "feature": report["feature"],
        "blockers": report["blockers"],
        "signals": sorted({item["signal"] for item in report["context"]}),
        "patches": _matching_patches(report),
    }


def _checkpoints(board: Board, report: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize current code work by grant, without exposing grant or turn IDs."""
    grouped: dict[str, dict[tuple[str | None, str], dict[str, Any]]] = {}
    attempts = (t for t, a in board.attempts.items() if not a.replacement)
    for token, row in zip(attempts, report["delivery"], strict=True):
        key = board.groups.get(token, token)
        grouped.setdefault(key, {})[row["feature"], row["task"]] = row
    for token, job in board.pending.items():
        if not job.code or not job.task:
            continue
        key = board.groups.get(token, job.code.previous or token)
        batch = grouped.setdefault(key, {})
        for item in _pending_tasks(board, job):
            if item.task:
                batch.setdefault((item.feature, item.task), {}).update(
                    state=_pending_state(board, job), role=job.code.author
                )

    # A rejected first response ends the reservation without creating an attempt.
    seen = {task for rows in grouped.values() for task in rows}
    for result in reversed(board.results):
        if not result["task"]:
            continue
        task = (str(result["feature"]) if result["feature"] else None, str(result["task"]))
        if task in seen:
            continue
        seen.add(task)
        if result["code"] and result["state"] in _STOP:
            token = str(result["token"])
            grouped.setdefault(board.groups.get(token, token), {})[task] = result

    summaries = []
    for key, batch in grouped.items():
        claim = board.grants.get(key)
        grant = claim.grant if claim else None
        trip = grant.itinerary if grant else None
        steps = Counter(r["state"] for r in batch.values())
        visible = [r for r in batch.values() if r["state"] not in _STOP]
        summaries.append(
            {
                "mode": "balanced" if grant else "guided",
                "features": sorted({feature for feature, _ in batch if feature}),
                "tasks": sorted(task if feature else "request" for feature, task in batch),
                "roles": sorted({r["role"] for r in batch.values()}),
                "steps": dict(sorted(steps.items())),
                "tests_passed": sum(r.get("test") == "passed" for r in visible),
                "reviews_passed": sum(r.get("review") == "approve" for r in visible),
                "combined": "passed" if steps["patch"] == len(batch) else None,
                "wave": trip.wave if trip else None,
                "waves": trip.waves if trip else None,
                "authorized": False,
            }
        )
    return summaries


def _summary(decision: dict[str, Any]) -> dict[str, int]:
    """Count recorded code work once per grant. Individual checks are provisional."""
    steps: Counter[str] = Counter()
    for batch in decision["checkpoints"]:
        steps.update(batch["steps"])
    verified = steps["patch"] + steps["applied"]
    return {
        "code_tasks": steps.total(),
        "verified": verified,
        "applied": steps["applied"],
        "unresolved": steps.total() - verified,
        "patches_ready": len(decision["patches"]),
    }


def _observed_at() -> datetime:
    return datetime.now(UTC)


def _wait_reason(start: str | None, now: datetime) -> str:
    if not start:
        return "unknown"
    try:
        elapsed = now - datetime.fromisoformat(start)
    except (ValueError, TypeError, OverflowError):
        return "unknown"
    if elapsed < timedelta():
        return "unknown"
    if elapsed >= timedelta(minutes=5):
        return "overdue"
    return "slow" if elapsed >= timedelta(minutes=1) else "running"


def _running_status(start: str | None, now: datetime) -> str:
    reason = _wait_reason(start, now)
    return "running" if reason == "slow" else reason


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
    now = _observed_at()
    watchdog = {}
    waits = []
    checked: set[str] = set()
    for job in board.pending.values():
        state = _pending_state(board, job)
        for task in _pending_tasks(board, job):
            context.check_pending(log, store, task)
            pending.append(
                {"task": task.task, "feature": task.feature, "role": job.role, "state": state}
            )
        group = board.groups.get(job.token)
        if group and group not in checked:
            checked.add(group)
            claim = board.grants[group]
            if claim.grant and claim.grant.itinerary:
                from alveo.orchestration.milestone import revalidate

                try:
                    revalidate(log, board, claim)
                except (OSError, ValueError):
                    blockers.append(f"{job.role} · milestone changed")
        staff[job.role] = state
        if state == "reference-required":
            blockers.append(f"{job.role} · reference-required")
            watchdog[job.role] = "reference-required"
        elif job.state == "reserved":
            blockers.append(f"{job.role} · delivery unconfirmed")
            watchdog[job.role] = "unconfirmed"
        else:
            # A slow turn is advisory. Keep the existing five-minute reconciliation gate.
            reason = _wait_reason(log.running_since.get(job.token), now)
            if job.code and reason != "running":
                waits.append({"role": job.role, "stage": job.code.stage, "reason": reason})
            status = "running" if reason == "slow" else reason
            watchdog[job.role] = status
            if status != "running":
                blockers.append(f"{job.role} · turn timing {status}")
    report: dict[str, Any] = {
        "schema_version": 1,
        "provider": log.project.provider,
        "staff": staff,
        "pending": pending,
        "watchdog": watchdog,
        "blockers": blockers,
        "accepted": False,
        **_results(log, store, board, blockers, context, text_work=text_work),
        "context": context.issues[:32],
        "context_remaining": max(0, len(context.issues) - 32),
        "context_health": context.health(board),
        "recovery": context.recovery,
    }
    if waits:
        report["wait_guidance"] = {
            "turns": waits,
            "detail": (
                "Check the original host turn. Wait while active. "
                "Use observe for the matching completed reply. "
                "If uncertain, reconcile the original receipt and never resend."
            ),
        }
    report["context_checks"] = context.checks(board, report["context_health"])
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


def _overlap_step(log: ChatLog, board: Board, group: str, report: dict[str, Any]) -> None:
    """Only direct an eligible running pair to the normal guarded chat cycle."""
    from alveo.orchestration.overlap import approved_window

    window = approved_window(log, board, board.grants[group])
    if not window:
        return
    attempt = board.attempts[window.ready]
    step = attempt.next_step()
    try:
        balanced.recheck(log, log.location[0], board, group)
    except (ValueError, OSError):
        return
    attempts = (t for t, a in board.attempts.items() if not a.replacement)
    for token, row in zip(attempts, report["delivery"], strict=True):
        if token != window.ready:
            continue
        row["state"] = step
        report["next"] = {
            "action": step,
            "detail": (
                f"Continue {attempt.job.task} via team coordinate --chat while the other author "
                "is working. Refresh all host observations before reserving a review."
            ),
        }
        report["decision"].update(report["next"])
        return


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
        "detail": _detail(report, action),
    }
    report["decision"] = _decision(report)
    if feature and action == "inspect" and len(report["blockers"]) == 1:
        from alveo.orchestration.teams import reassignment

        for task in report["ready"]:
            if report["blockers"] != [f"{task} · failed"]:
                continue
            if suggestion := reassignment(log, board, feature, task):
                report["decision"]["reassignment"] = suggestion
                report["decision"]["detail"] = (
                    f"Check availability for {suggestion['role']} on {task}. "
                    "Preview a new assignment for separate approval."
                )
    if not report["decision"]["owner_required"] and board.grants:
        groups = balanced.unresolved(log, board)
        if groups:
            group = groups[0]
            claim = board.grants[group]
            if (
                len(groups) != 1
                or any(board.groups.get(token) != group for token in board.pending)
                or (feature and any(job.feature != feature for job in claim.pending))
            ):
                report["decision"].update(
                    owner_required=True,
                    action="select",
                    detail="Select the original group and its feature before continuing.",
                )
            else:
                report["decision"]["continuation"] = "balanced"
                if action == "observe" and claim.grant and claim.grant.overlap:
                    _overlap_step(log, board, group, report)
    report["decision"]["checkpoints"] = _checkpoints(board, report)
    report["decision"]["summary"] = _summary(report["decision"])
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
    notify: bool = False,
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
        if (until_decision or notify) and watch:
            if report["decision"]["owner_required"]:
                now = time.monotonic()
                periods = _grace_periods(report, board)
                since = {key: since.get(key, now) for key in periods}
                if periods and all(now - since[key] < timeout for key, timeout in periods.items()):
                    time.sleep(2)
                    continue
                if until_decision:
                    yield report
                    return
            else:
                since.clear()
        if not (until_decision and watch) and report != previous:
            yield report
            previous = report
        if not watch:
            return
        time.sleep(2)


def match_chat(root: Path, store: Path, selection: OfficeChat | OfficeTarget) -> dict[str, object]:
    """Check a role without opening a thread or echoing private host metadata."""
    with chat_history(root, store) as log:
        board = replay(log)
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
        ):
            raise ValueError("Refresh the original office and employee status.")
        status = "active" if running else "idle"
        if isinstance(selection, OfficeTarget):
            target = selection.target
            # Idle chat identity needs no transcript. Active work must match the exact turn.
            if (
                target.id != ident
                or target.projectId != board.project
                or target.cwd != str(log.project.root)
                or target.archived
                or target.status != status
                or ((running or target.turn is not None) and target.turn != expected)
            ):
                raise ValueError("Refresh the original office and employee status.")
            return {
                "role": role,
                "state": "target-matched",
                "tool": "navigate_to_codex_page",
                "opened": False,
            }
        _check_snapshots(log, board, selection.threads)
        if not any(
            t.id == ident and t.turn == expected and t.status == status for t in selection.threads
        ):
            raise ValueError("Refresh the original office and employee status.")
        return {"role": role, "state": "matched", "opened": False}
