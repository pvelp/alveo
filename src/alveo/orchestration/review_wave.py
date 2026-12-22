"""Optional per-task reviewer bindings within a single approved assignment."""

from alveo.orchestration.chat_protocol import Board, Claim, Grant, Next, Thread
from alveo.orchestration.runs import _digest


def validate(board: Board, claim: Claim, grant: Grant) -> None:
    primary = board.members.get("quality-reviewer")
    qa = board.members.get("qa")
    recipients = set(grant.reviewers.values()) | {grant.reviewer}
    if (
        grant.itinerary
        or primary != grant.reviewer
        or claim.coordinator in recipients
        or any(
            not p.code or p.code.failure or p.code.handoff or p.thread in recipients
            for p in claim.pending
        )
    ):
        raise ValueError("Check the approved review scope.")
    if grant.reviewers and (
        len(claim.pending) < 2
        or not qa
        or qa == primary
        or len(grant.reviewers) != len(claim.pending)
        or any(
            not job.task
            or not job.feature
            or grant.reviewers.get(job.task) != (primary if i % 2 == 0 else qa)
            for i, job in enumerate(claim.pending)
        )
    ):
        raise ValueError("Check independent QA and quality reviewer assignments.")


def bind(board: Board, claim: Claim, grant: Grant, parallel: bool, recovery: bool) -> Grant:
    reviewers = {}
    if parallel:
        qa = board.members.get("qa")
        if not qa:
            raise ValueError("Attach an independent QA reviewer.")
        reviewers = {
            job.task or "": qa if i % 2 else grant.reviewer for i, job in enumerate(claim.pending)
        }
    result = grant.model_copy(
        update={
            "reviewers": reviewers,
            "review_recovery": recovery,
            "group": "ALVEO-" + _digest([grant.group, reviewers, recovery])[:24],
        }
    )
    validate(board, claim, result)
    return result


def batch(board: Board, first: Next, capacity: int) -> list[Next]:
    """The first recipient is mandatory. Busy peers keep their original binding."""
    result = [first]
    if board.pending or first.step != "review" or not first.group:
        return result
    claim = board.grants[first.group]
    role = board.review_role(board.attempts[first.token].job)
    tokens = [board.repair_chain(peer.token)[-1] for peer in claim.pending]
    pending = [t for t in tokens if board.next_step(t) == "review"]
    for token in pending:
        if (
            token in board.reassessments
            and token != first.token
            and board.review_role(board.attempts[token].job) == role
        ):
            raise ValueError("Complete the pending reassessment on this reviewer first.")
    if capacity < 2 or not claim.grant or not claim.grant.reviewers:
        return result
    threads: dict[str, Thread] = {t.id: t for t in first.threads}
    for token in sorted(pending, key=lambda t: t not in board.reassessments):
        other = board.review_role(board.attempts[token].job)
        thread = threads[board.members[other]]
        if role != other and thread.status == "idle":
            result.append(first.model_copy(update={"token": token}))
            break
    return result
