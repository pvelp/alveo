"""Select eligible Balanced authors and explain participation before approval."""

from alveo.orchestration.chat_protocol import Assign, Board, Claim
from alveo.orchestration.chat_strategy import local_author_eligible
from alveo.providers.runtimes.chat_code import Scope


def specialist_order(command: Assign, free: tuple[str, ...]) -> tuple[str, ...]:
    """Break roster ties only. Explicit assignments and task hints still win."""
    scopes = command.code
    if (
        command.coordinator_author
        and not command.assigned
        and isinstance(scopes, dict)
        and len(scopes) == 1
    ):
        profile = next(iter(scopes.values())).profile
        preferred = {"unittest": "backend", "web": "frontend"}.get(profile)
        if preferred in free:
            return tuple(sorted(free, key=lambda role: role != preferred))
    return free


def use_coordinator(
    command: Assign, strategy: dict[str, str] | None, scope: Scope, jobs: int
) -> bool:
    """The host must explicitly permit a single isolated author turn."""
    return (
        command.coordinator_author
        and strategy is not None
        and jobs == 1
        and isinstance(command.code, dict)
        and local_author_eligible(strategy["path"], scope)
    )


_SPECIALIST_REASONS = {
    "risk-signal": "A risk signal requires a specialist.",
    "size-or-uncertainty": "The change is too large or uncertain for isolated authorship.",
    "group-or-repair": "Multiple assignments or repair work require specialist authors.",
    "incomplete-review": "Incomplete review requires a full specialist assignment.",
    "grouped-author": "One specialist covers the requested group of independent changes.",
    "scope": "The scope exceeds one existing module and one read-only test.",
}


def describe(
    board: Board, claim: Claim, strategy: dict[str, str], *, exact: bool
) -> dict[str, object]:
    """Report the bound chats once each, including reviewers due after checks."""
    grant = claim.grant
    assert grant
    roles = {thread: role for role, thread in board.members.items()}
    recipients = dict.fromkeys((grant.reviewer, *grant.reviewers.values()))
    reviewers = [roles[thread] for thread in recipients]
    participants = ["coordinator"]
    if exact:
        route = "exact-edit"
        reason = "A unique local replacement needs no author turn."
    elif grant.coordinator_author:
        route = "coordinator"
        reason = "One isolated change with read-only tests fits the enabled coordinator role."
    else:
        route = "specialist"
        participants.extend(dict.fromkeys(job.role for job in claim.pending))
        code = claim.pending[0].code
        assert code
        if strategy["reason"] in _SPECIALIST_REASONS:
            reason = _SPECIALIST_REASONS[strategy["reason"]]
        elif local_author_eligible(strategy["path"], code.scope):
            reason = "Coordinator authorship was not enabled for this assignment."
        else:
            reason = "Coordinator authorship requires one source and a read-only test."
    return {
        "route": route,
        "reason": reason,
        "participants": participants + reviewers,
        "reviewers": reviewers,
    }
