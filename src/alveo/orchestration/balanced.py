"""Authority for continuing one reviewed group of local code proposals."""

from pathlib import Path

from alveo.bootstrap.project import registered_manifest
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Execution, Grant, Integrate, Next
from alveo.orchestration.runs import _digest


def authorize(log: ChatLog, claim: Claim, reviewer: str) -> Grant:
    manifest, _, _ = registered_manifest(log.project.root)
    limit = min(1, manifest.quality.max_repair_attempts) if manifest.quality else 1
    if not claim.pending or any(
        not job.code or not job.thread or job.thread == reviewer for job in claim.pending
    ):
        raise ValueError("Balanced requires scoped code work and a separate reviewer.")
    group = _digest([log.binding, log.last, claim.model_dump(mode="json"), reviewer, limit])
    return Grant(group="ALVEO-" + group[:24], reviewer=reviewer, max_repair_attempts=limit)


def _tokens(board: Board, claim: Claim) -> list[str]:
    return [board.repairs.get(job.token, job.token) for job in claim.pending]


def state(board: Board, claim: Claim, running: Execution | None = None) -> str:
    grant = claim.grant
    assert grant
    if grant.group in board.stopped:
        return "blocked"
    if any(board.groups.get(t) == grant.group for t in board.pending):
        return "waiting"
    for token in _tokens(board, claim):
        attempt = board.attempts.get(token)
        if not attempt or attempt.replacement:
            return "blocked"
        step = attempt.next_step()
        if step == "checking" and running and running in (attempt.test, attempt.integration):
            continue
        if step == "repair" and (not grant.max_repair_attempts or token in board.repairs.values()):
            return "exhausted"
        if step in ("blocked", "checking", "combined-failure", "patch"):
            return step
    return "active"


def describe(board: Board, claim: Claim) -> dict[str, object]:
    assert claim.grant
    return {
        **claim.grant.model_dump(mode="json"),
        "tokens": _tokens(board, claim),
        "repairs": {
            p.token: board.repairs[p.token] for p in claim.pending if p.token in board.repairs
        },
        "state": state(board, claim),
    }


def recheck(
    log: ChatLog, store: Path, board: Board, group: str, running: Execution | None = None
) -> None:
    """Check all peers before a message, worktree, test or combined patch."""
    from alveo.orchestration.chat_delivery import REVIEWER, _revision, selected

    claim = board.grants[group]
    grant = claim.grant
    assert grant
    if (
        claim.coordinator != board.coordinator
        or claim.project != board.project
        or grant.reviewer != board.members.get(REVIEWER)
        or state(board, claim, running) != "active"
    ):
        raise ValueError("This Balanced group is no longer eligible. Inspect --status.")
    for original, token in zip(claim.pending, _tokens(board, claim), strict=True):
        current = selected(board, token)
        job = current.job
        code = original.code
        assert code
        expected = code
        if token != original.token:
            expected = code.model_copy(update={"stage": "repair", "previous": original.token})
        if (
            board.groups.get(token) != group
            or board.members.get(code.author) != original.thread
            or job.thread != original.thread
            or job.role != code.author
            or job.code != expected
            or job.parent != original.parent
            or job.task != original.task
            or job.feature != original.feature
            or (current.review and current.review.thread != grant.reviewer)
        ):
            raise ValueError("The reviewed assignment or recipient changed.")
        _revision(log, store, current)


def continuation(
    log: ChatLog, store: Path, board: Board, command: Next | Integrate, approval: str | None
) -> bool:
    """Require the exact group and step. A retried test must never send a review."""
    tokens = [command.token] if isinstance(command, Next) else command.tokens
    group = command.group
    if any(board.groups.get(t) != group for t in tokens):
        raise ValueError("Use the original group for every approved task.")
    if group is None:
        if isinstance(command, Next) and command.step is not None:
            raise ValueError("Only Balanced continuations take a step.")
        return False
    if approval is not None:
        raise ValueError("Do not reuse an approval for a Balanced continuation.")
    claim = board.grants[group]
    latest = _tokens(board, claim)
    if isinstance(command, Next):
        attempt = board.attempts.get(command.token)
        if command.token not in latest or not attempt or command.step != attempt.next_step():
            raise ValueError("Select the current proposal and step from --status.")
    elif len(tokens) != len(latest) or set(tokens) != set(latest):
        raise ValueError("Combine exactly the current proposals in the approved group.")
    recheck(log, store, board, group)
    return True
