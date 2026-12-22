"""Drive one existing Balanced grant until fresh host input or owner review is needed."""

from collections.abc import Callable
from pathlib import Path

from alveo.orchestration import balanced
from alveo.orchestration import chat_delivery as delivery
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Advance, Board, Integrate, Next
from alveo.orchestration.checked_repair import ProofRun
from alveo.orchestration.overlap import approved_window
from alveo.orchestration.project_chats import _check_snapshots, _coordinate
from alveo.orchestration.runs import _digest


def cursor(log: ChatLog, group: str) -> str:
    """One position in the existing journal, never a new capability."""
    return _digest(["advance-v1", log.binding, log.last, log._head, group])


def _select(
    log: ChatLog, board: Board, cmd: Advance, *, fresh: bool
) -> Next | Integrate | dict[str, object]:
    claim = board.grants.get(cmd.group)
    if not claim or not claim.grant or cmd.coordinator != board.coordinator:
        raise ValueError("Use the approved group and the original coordinator.")
    if fresh and cmd.threads:
        _check_snapshots(log, board, cmd.threads)
    state = balanced.state(board, claim)
    if state == "patch":
        from alveo.orchestration.chat_accept import _plan, application_state

        integration = delivery.selected(board, balanced._tokens(board, claim)[0]).integration
        if not integration:
            raise ValueError("Check the original integration receipt.")
        state = application_state(log, integration)
        if state == "pending":
            try:
                _plan(log, board, integration)
            except (OSError, ValueError):
                return {"state": "stale"}
            state = "patch"
    window = approved_window(log, board, claim) if state == "waiting" else None
    if state != "active" and not window:
        return {"state": state}
    if board.pending and not window:
        return {"state": "reconcile"}
    tokens = [window.ready] if window else balanced._tokens(board, claim)
    # Preserve the last reviewer turn needed to resume an interrupted assessment.
    ordered = sorted(tokens, key=lambda token: token not in board.reassessments)
    for step in ("test", "repair", "review"):
        for token in ordered:
            attempt = delivery.selected(board, token)
            if attempt.next_step() != step or not balanced.ready(board, claim, token):
                continue
            if step == "test":
                return Next(
                    action="next",
                    coordinator=cmd.coordinator,
                    group=cmd.group,
                    token=token,
                    step="test",
                    threads=cmd.threads if fresh and window else [],
                )
            role = board.review_role(attempt.job) if step == "review" else attempt.job.role
            local = step == "repair" and board.local_author(attempt.job)
            if not fresh or not cmd.threads:
                balanced.recheck(log, log.location[0], board, cmd.group)
                return {"state": "refresh", "step": step, "role": "coordinator" if local else role}
            if not local:
                target = next(t for t in cmd.threads if t.id == board.members[role])
                if target.status != "idle":
                    balanced.recheck(log, log.location[0], board, cmd.group)
                    return {"state": "wait", "step": step, "role": role}
                if target.turn != board.last_turns.get(target.id):
                    raise ValueError("Record the latest employee activity before continuing.")
            return Next(
                action="next",
                coordinator=cmd.coordinator,
                group=cmd.group,
                token=token,
                step="repair" if step == "repair" else "review",
                threads=cmd.threads,
            )
    if window:
        return {"state": "waiting"}
    if not tokens or any(board.next_step(t) != "integrate" for t in tokens):
        raise ValueError("Check all current proposals before continuing.")
    itinerary = claim.grant.itinerary
    if itinerary and itinerary.wave < itinerary.waves:
        from alveo.orchestration.milestone import next_wave

        if not fresh or not cmd.threads:
            try:
                balanced.recheck(log, log.location[0], board, cmd.group)
            except (OSError, ValueError):
                return {"state": "stale"}
            return {"state": "refresh", "step": "wave"}
        if any(t.status != "idle" for t in cmd.threads):
            balanced.recheck(log, log.location[0], board, cmd.group)
            return {"state": "wait", "step": "wave"}
        return next_wave(log, board, claim, cmd.threads)
    return Integrate(
        action="integrate", coordinator=cmd.coordinator, group=cmd.group, tokens=tokens
    )


def advance(
    root: Path,
    store: Path,
    cmd: Advance,
    *,
    guard: Callable[[], None] | None = None,
    return_position: bool = False,
) -> dict[str, object]:
    checks: list[dict[str, object]] = []
    previous: delivery.Run | None = None
    head = 0
    # At most one test per employee, one integration and a possible repair refresh.
    for _ in range(34):
        with chat_history(root, store) as log:
            board = delivery.replay(log)
            if previous is None:
                if cursor(log, cmd.group) != cmd.cursor:
                    raise ValueError("Stale group position. Refresh status before continuing.")
            else:
                attempt = delivery.selected(board, previous.event.tokens[0])
                test = attempt.test if previous.event.stage == "test" else attempt.integration
                if (
                    log.binding != previous.binding
                    or log._head != head + 2
                    or not test
                    or test.key != previous.event.key
                    or test.state not in ("passed", "failed")
                ):
                    raise ValueError("The journal changed during execution. Refresh status.")
            # Selection can itself reserve the next milestone wave.
            if guard:
                guard()
            selected = _select(log, board, cmd, fresh=previous is None)
            if isinstance(selected, dict):
                if return_position and selected["state"] in ("refresh", "wait"):
                    selected = {**selected, "cursor": cursor(log, cmd.group)}
                return {
                    **selected,
                    "group": cmd.group,
                    "accepted": False,
                    "calls": selected.get("calls", []),
                    "checks": checks,
                }
            head = log._head
            # The normal command validates policy, host observations, scopes,
            # cancellation, grants and revisions before reserving any effect.
            output = _coordinate(log, store, selected, None, board=board)
            if isinstance(output, dict):
                return {**output, "checks": checks}
        if isinstance(output, ProofRun):
            return {**output.finish(root, store, guard), "checks": checks}
        result = delivery.execute(root, store, output)
        if output.event.stage == "integrate" and result["next"] not in ("repair", "exhausted"):
            return {**result, "group": cmd.group, "checks": checks}
        job = delivery.selected(board, output.event.tokens[0]).job
        checks.append({"task": job.task, "state": result["state"], "tests": result["tests"]})
        previous = output
    raise ValueError("Group exceeds roster capacity. Inspect the journal.")
