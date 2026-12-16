"""Drive one existing Balanced grant until fresh host input or owner review is needed."""

from pathlib import Path

from alveo.orchestration import balanced
from alveo.orchestration import chat_delivery as delivery
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Advance, Board, Integrate, Next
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
    if state != "active":
        return {"state": state}
    if board.pending:
        return {"state": "reconcile"}
    tokens = balanced._tokens(board, claim)
    for step in ("test", "repair", "review"):
        for token in tokens:
            attempt = delivery.selected(board, token)
            if attempt.next_step() != step:
                continue
            if step == "test":
                return Next(
                    action="next",
                    coordinator=cmd.coordinator,
                    group=cmd.group,
                    token=token,
                    step="test",
                )
            balanced.recheck(log, log.location[0], board, cmd.group)
            role = delivery.REVIEWER if step == "review" else attempt.job.role
            if not fresh or not cmd.threads:
                return {"state": "refresh", "step": step, "role": role}
            target = next(t for t in cmd.threads if t.id == board.members[role])
            if target.status != "idle":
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
    if not tokens or any(board.next_step(t) != "integrate" for t in tokens):
        raise ValueError("Check all current proposals before continuing.")
    return Integrate(
        action="integrate", coordinator=cmd.coordinator, group=cmd.group, tokens=tokens
    )


def advance(root: Path, store: Path, cmd: Advance) -> dict[str, object]:
    checks: list[dict[str, object]] = []
    previous: delivery.Run | None = None
    head = 0
    # At most one test per bound employee and one terminal transition.
    for _ in range(33):
        with chat_history(root, store) as log:
            board = delivery.replay(log)
            if previous is None:
                if cursor(log, cmd.group) != cmd.cursor:
                    raise ValueError("Stale group position. Refresh status before continuing.")
            else:
                test = delivery.selected(board, previous.event.tokens[0]).test
                if (
                    log.binding != previous.binding
                    or log._head != head + 2
                    or not test
                    or test.key != previous.event.key
                    or test.state not in ("passed", "failed")
                ):
                    raise ValueError("The journal changed during execution. Refresh status.")
            selected = _select(log, board, cmd, fresh=previous is None)
            if isinstance(selected, dict):
                return {
                    **selected,
                    "group": cmd.group,
                    "accepted": False,
                    "calls": [],
                    "checks": checks,
                }
            head = log._head
            # The normal command validates policy, host observations, scopes,
            # cancellation, grants and revisions before reserving any effect.
            output = _coordinate(log, store, selected, None)
            if isinstance(output, dict):
                return {**output, "checks": checks}
        result = delivery.execute(root, store, output)
        if output.event.stage == "integrate":
            return {**result, "group": cmd.group, "checks": checks}
        job = delivery.selected(board, output.event.tokens[0]).job
        checks.append({"task": job.task, "state": result["state"], "tests": result["tests"]})
        previous = output
    raise ValueError("Group exceeds roster capacity. Inspect the journal.")
