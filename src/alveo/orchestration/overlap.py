"""Eligibility for an independent proposal beside a confirmed author."""

from dataclasses import dataclass

from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Execution, Grant, Next
from alveo.orchestration.review_wave import validate
from alveo.providers.runtimes.chat_code import disjoint


@dataclass(frozen=True)
class Window:
    ready: str
    running: str
    turn: str


def validate_pair(board: Board, claim: Claim, grant: Grant) -> None:
    validate(board, claim, grant)
    if (
        len(claim.pending) != 2
        or claim.supersedes
        or not grant.reviewers
        or grant.review_recovery
        or grant.group_author
        or grant.coordinator_author
        or claim.coordinator != board.coordinator
        or claim.project != board.project
        or len({job.thread for job in claim.pending}) != 2
        or len({job.feature for job in claim.pending}) != 1
        or len({job.token for job in claim.pending}) != 2
    ):
        raise ValueError("Select exactly two independent assignments with separate reviewers.")
    scopes = []
    for job in claim.pending:
        pin = job.code
        if (
            not pin
            or pin.stage != "change"
            or pin.previous
            or pin.author != job.role
            or job.thread != board.members.get(job.role)
            or not job.thread
            or not job.feature
        ):
            raise ValueError("Check both original authors and code scopes.")
        scopes.append(pin.scope)
    left, right = scopes
    if left.profile != right.profile or set(left.context).intersection(right.context):
        raise ValueError("Use the same profile and entirely disjoint inputs.")
    disjoint(scopes)


def inspect_pair(
    log: ChatLog, board: Board, claim: Claim, executing: Execution | None = None
) -> Window | None:
    """Eligibility never grants permission. Reconstruct it on each locked snapshot."""
    from alveo.orchestration.chat_delivery import _source
    from alveo.orchestration.coordinator import _observed_at, _running_status

    grant = claim.grant
    if not grant or len(board.pending) != 1 or grant.group in board.stopped:
        return None
    try:
        validate_pair(board, claim, grant)
        (running,) = board.pending.values()
        if running.state != "running" or not running.thread:
            return None
        turn = board.running.get(running.token)
        if (
            not turn
            or _running_status(log.running_since.get(running.token), _observed_at()) != "running"
            or turn == running.before
            or board.last_turns.get(running.thread) != running.before
        ):
            return None
        ready = None
        for job in claim.pending:
            if board.groups.get(job.token) != grant.group or job.token in board.repairs:
                return None
            if job.token == running.token:
                if job.model_copy(update={"state": "running"}) != running:
                    return None
            else:
                attempt = board.attempts.get(job.token)
                if (
                    not attempt
                    or attempt.job.model_copy(update={"state": job.state}) != job
                    or attempt.replacement
                    or (
                        attempt.next_step() not in ("test", "review")
                        and not (
                            executing
                            and executing.stage == "test"
                            and executing.state == "checking"
                            and executing.tokens == [job.token]
                            and executing == attempt.test
                        )
                    )
                ):
                    return None
                ready = job.token
            _source(log, log.location[0], job)
        if not ready or running.token not in {job.token for job in claim.pending}:
            return None
        return Window(ready, running.token, turn)
    except (ValueError, OSError):
        return None


def approved_window(
    log: ChatLog, board: Board, claim: Claim, executing: Execution | None = None
) -> Window | None:
    if not claim.grant or not claim.grant.overlap or not board.pending:
        return None
    return inspect_pair(log, board, claim, executing)


def require_next(log: ChatLog, board: Board, command: object) -> None:
    """Only the ready author can continue. Bind a review to a fresh sibling turn."""
    if not isinstance(command, Next) or not command.group:
        raise ValueError("Reconcile outstanding calls before a new wave. Use --status.")
    claim = board.grants.get(command.group)
    window = approved_window(log, board, claim) if claim else None
    if not window or window.ready != command.token or command.step not in ("test", "review"):
        raise ValueError("Reconcile outstanding calls before a new wave. Use --status.")
    if command.step == "review" or command.threads:
        sibling = board.pending[window.running].thread
        if not any(t.id == sibling for t in command.threads) or any(
            (t.status != "active" or t.turn != window.turn)
            if t.id == sibling
            else (t.status != "idle" or t.turn != board.last_turns.get(t.id))
            for t in command.threads
        ):
            raise ValueError("Confirm the same active author and current idle peers.")
