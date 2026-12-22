"""Authority for continuing one reviewed group of local code proposals."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from alveo.bootstrap.project import registered_manifest
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Execution, Grant, Integrate, Next
from alveo.orchestration.runs import _digest

if TYPE_CHECKING:
    from alveo.orchestration.chat_delivery import Revision


def authorize(log: ChatLog, claim: Claim, reviewer: str, *, repair_limit: int = 1) -> Grant:
    manifest, _, _ = registered_manifest(log.project.root)
    cap = manifest.quality.max_repair_attempts if manifest.quality else 1
    limit = min(2, repair_limit, cap)
    if not claim.pending or any(
        not job.code or not job.thread or job.thread == reviewer for job in claim.pending
    ):
        raise ValueError("Balanced requires scoped code work and a separate reviewer.")
    group = _digest([log.binding, log.last, claim.model_dump(mode="json"), reviewer, limit])
    return Grant(
        group="ALVEO-" + group[:24],
        reviewer=reviewer,
        max_repair_attempts=limit,
        post_review_repair=True,
    )


def _tokens(board: Board, claim: Claim) -> list[str]:
    return [board.repair_chain(job.token)[-1] for job in claim.pending]


def state(board: Board, claim: Claim, running: Execution | None = None) -> str:
    grant = claim.grant
    assert grant
    if grant.group in board.stopped:
        return "blocked"
    for job in claim.pending:
        reproduction = board.reproductions.get(job.token)
        if reproduction and reproduction.state == "checking":
            return "checking"
    probe = board.probes.get(grant.group)
    if probe and probe.state in ("checking", "blocked"):
        return probe.state
    if any(board.groups.get(t) == grant.group for t in board.pending):
        return "waiting"
    for token in _tokens(board, claim):
        attempt = board.attempts.get(token)
        if not attempt or attempt.replacement:
            return "blocked"
        step = attempt.next_step()
        if step == "checking" and running and running in (attempt.test, attempt.integration):
            continue
        if step == "repair" and not board.repair_available(token):
            return "exhausted"
        if step in ("blocked", "checking", "combined-failure", "patch"):
            return step
    return "active"


def unresolved(log: ChatLog, board: Board) -> list[str]:
    """Use one selection rule for a returning chat and the next delivery step."""
    from alveo.orchestration.chat_accept import application_state

    groups = []
    for key, claim in board.grants.items():
        if key in board.stopped:
            continue
        if state(board, claim) == "patch":
            event = board.attempts[_tokens(board, claim)[0]].integration
            if event and application_state(log, event) == "applied":
                continue
        groups.append(key)
    return groups


def describe(board: Board, claim: Claim) -> dict[str, object]:
    assert claim.grant
    return {
        **claim.grant.model_dump(mode="json"),
        "tokens": _tokens(board, claim),
        "repairs": {
            token: board.repairs[token]
            for job in claim.pending
            for token in board.repair_chain(job.token)[:-1]
        },
        "state": state(board, claim),
    }


@dataclass(frozen=True)
class CheckedGroup:
    """One validated snapshot for a synchronous operation under the journal lock."""

    revisions: dict[str, Revision]
    milestone: dict[str, Any] | None


def recheck(
    log: ChatLog, store: Path, board: Board, group: str, running: Execution | None = None
) -> CheckedGroup:
    """Return checked peers for this synchronous validation only. Never persist them."""
    from alveo.orchestration.chat_delivery import REVIEWER, _revision, _wave_revisions, selected

    claim = board.grants[group]
    grant = claim.grant
    assert grant
    if grant.behavior:
        from alveo.orchestration.behavior_evidence import checked as verify_behavior

        verify_behavior(log, store, board, claim)
    elif grant.decision:
        from alveo.orchestration.review_context import evidence

        evidence(log, store, board, claim)
    if grant.reviewers or grant.review_recovery:
        from alveo.orchestration.review_wave import validate

        validate(board, claim, grant)
    from alveo.orchestration.overlap import approved_window

    status = state(board, claim, running)
    window = approved_window(log, board, claim, running) if status == "waiting" else None
    if (
        claim.coordinator != board.coordinator
        or claim.project != board.project
        or grant.reviewer != board.members.get(REVIEWER)
        or (
            grant.coordinator_author
            and (len(claim.pending) != 1 or not board.local_author(claim.pending[0]))
        )
        or (status != "active" and not window)
    ):
        raise ValueError("This Balanced group is no longer eligible. Inspect --status.")
    plan = None
    if grant.itinerary:
        from alveo.orchestration.milestone import revalidate

        plan = revalidate(log, board, claim)
    attempts = []
    for original in claim.pending:
        if window and window.running == original.token:
            continue
        chain = board.repair_chain(original.token)
        token = chain[-1]
        current = selected(board, token)
        job = current.job
        code = original.code
        assert code
        expected = code
        if token != original.token:
            expected = code.model_copy(update={"stage": "repair", "previous": chain[-2]})
        if (
            board.groups.get(token) != group
            or code.stage != "change"
            or code.previous
            or (not grant.coordinator_author and board.members.get(code.author) != original.thread)
            or job.thread != original.thread
            or job.role != code.author
            or job.code != expected
            or job.parent != original.parent
            or job.task != original.task
            or job.feature != original.feature
            or (
                current.review
                and current.review.thread != grant.reviewers.get(job.task or "", grant.reviewer)
            )
        ):
            raise ValueError("The reviewed assignment or recipient changed.")
        attempts.append(current)
    if len(attempts) > 1 and not grant.itinerary:
        revisions = _wave_revisions(log, store, attempts)
    else:
        revisions = {a.job.token: _revision(log, store, a) for a in attempts}
    return CheckedGroup(revisions, plan)


def ready(board: Board, claim: Claim, token: str) -> bool:
    """Recheck only after upstream modules again have independent approval."""
    pin = board.attempts[token].job.code
    if not pin or not pin.handoff:
        return True
    inputs = set(pin.scope.context)
    for dependency in _tokens(board, claim):
        parent = board.attempts[dependency]
        code = parent.job.code
        if code and inputs.intersection(code.scope.create) and parent.next_step() != "integrate":
            return False
    return True


def continuation(
    log: ChatLog, store: Path, board: Board, command: Next | Integrate, approval: str | None
) -> CheckedGroup | None:
    """Require the exact group and step. A retried test must never send a review."""
    if board.pending:
        from alveo.orchestration.overlap import require_next

        require_next(log, board, command)
    tokens = [command.token] if isinstance(command, Next) else command.tokens
    group = command.group
    if any(board.groups.get(t) != group for t in tokens):
        raise ValueError("Use the original group for every approved task.")
    if group is None:
        if isinstance(command, Next) and command.step is not None:
            raise ValueError("Only Balanced continuations take a step.")
        return None
    if approval is not None:
        raise ValueError("Do not reuse an approval for a Balanced continuation.")
    claim = board.grants[group]
    latest = _tokens(board, claim)
    if isinstance(command, Next):
        attempt = board.attempts.get(command.token)
        if (
            command.token not in latest
            or not attempt
            or command.step != attempt.next_step()
            or not ready(board, claim, command.token)
        ):
            raise ValueError("Select the current proposal and step from --status.")
    elif (
        claim.grant
        and claim.grant.itinerary
        and claim.grant.itinerary.wave < claim.grant.itinerary.waves
    ):
        raise ValueError("Finish the approved milestone before integration.")
    elif len(tokens) != len(latest) or set(tokens) != set(latest):
        raise ValueError("Combine exactly the current proposals in the approved group.")
    return recheck(log, store, board, group)
