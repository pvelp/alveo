"""Compact, read-only task outcomes from one validated project chat snapshot."""

from alveo.orchestration import balanced, chat_accept, chat_delivery, chat_routing
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Attempt, Board


def _outcome(attempt: Attempt) -> str:
    if attempt.late_failure:
        return "failed"
    if attempt.integration:
        return "integrated"
    if attempt.review:
        return attempt.review.state
    return attempt.test.state if attempt.test else "proposed"


def _steps(log: ChatLog, board: Board, attempt: Attempt) -> dict[str, str]:
    """Validate peers together, including the complete read-only handoff chain."""
    token = attempt.job.token
    store = log.location[0]
    step = board.next_step(token)
    if step == "patch" and attempt.integration:
        event = attempt.integration
        if chat_accept.application_state(log, event) != "pending":
            return {}
        chat_accept._plan(log, board, event)
        return dict.fromkeys(event.tokens, "patch")
    if step not in ("test", "review", "repair", "integrate"):
        return {}
    group = board.groups.get(token)
    if not group:
        chat_delivery._bundle(log, store, board, [token])
        return {token: step}
    claim = board.grants[group]
    assert claim.grant
    checked = balanced.recheck(log, store, board, group)
    tokens = list(checked.revisions)
    chat_delivery._bundle(log, store, board, tokens, checked=checked)
    steps = {t: board.next_step(t) for t in tokens}
    if any(not balanced.ready(board, claim, t) for t in tokens):
        return {}
    itinerary = claim.grant.itinerary
    if set(steps.values()) != {"integrate"}:
        return {t: "wait" if s == "integrate" else s for t, s in steps.items()}
    if itinerary and itinerary.wave < itinerary.waves:
        return dict.fromkeys(tokens, "wave")
    return steps


def memory(log: ChatLog, board: Board) -> list[dict[str, str | None]]:
    """Choose the latest receipt before checking freshness. Never fall back to older work."""
    seen = {(p.feature, p.task) for p in board.pending.values()}
    checked: set[str] = set()
    steps: dict[str, str] = {}
    rows = []
    for receipt in reversed(board.results):
        if not receipt["task"]:
            continue
        feature = str(receipt["feature"]) if receipt["feature"] else None
        task = str(receipt["task"])
        if (feature, task) in seen:
            continue
        seen.add((feature, task))
        token = str(receipt["token"])
        if receipt["code"] is None:
            role = str(receipt["role"])
            parent = str(receipt["parent"])
            if (
                receipt["state"] != "review"
                or board.members.get(role) != receipt["thread"]
                or log.cancelled(parent)
                or not chat_routing.recheck(
                    log.project.root,
                    log.location[0],
                    feature=feature,
                    task=task,
                    role=role,
                    digest=parent,
                )
            ):
                continue
            outcome, step = "received", "review"
        else:
            # A new handoff clears the child's test and review without replacing
            # its proposal. Resolve the review's subject and use only live evidence.
            code = receipt["code"]
            if isinstance(code, dict) and code.get("stage") == "review":
                if receipt["state"] not in ("approve", "request_changes"):
                    continue
                token = str(code["previous"])
            attempt = board.attempts.get(token)
            if not attempt or attempt.replacement:
                continue
            job = attempt.job
            # A guided integration can cover several jobs without a Balanced group.
            key = (
                attempt.integration.key
                if attempt.integration
                else board.groups.get(job.token, job.token)
            )
            if key not in checked:
                checked.add(key)
                try:
                    steps.update(_steps(log, board, attempt))
                except (OSError, ValueError):
                    continue
            if job.token not in steps:
                continue
            role, outcome, step = job.role, _outcome(attempt), steps[job.token]
        rows.append(
            {"feature": feature, "task": task, "role": role, "outcome": outcome, "next": step}
        )
        if len(rows) == 32:
            break
    return rows
