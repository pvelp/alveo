"""Conservative name matching for a previously marked decision."""

import re
from pathlib import Path
from unicodedata import normalize

from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Grant

_LABEL = re.compile(
    r"(?:(?:the )?(?:agreed )?|согласованн(?:ая|ый|ое|ую) )"
    r"([\w-]+(?: [\w-]+){1,7}?)(?: (?:is|equals) |\s*=\s*)\S"
)
_REFERENCE = re.compile(
    r"(?:^|[.!?]\s+)(?:apply|activate|use|honou?r|implement|respect|enforce|restore|применить|использовать)"
    r" (?:(?:the )?(?:earlier|prior|agreed|previous|previously agreed)|"
    r"ранее согласованн(?:ую|ое|ый)) "
)


def matches(objective: str, fact: str) -> bool:
    """Match a whole named subject, never a partial word or generic similarity."""
    text = normalize("NFC", objective).casefold().strip()
    rule = normalize("NFC", fact).casefold().strip()
    label = _LABEL.match(rule)
    references = list(_REFERENCE.finditer(text))
    if not label or len(references) != 1:
        return False
    tail = text[references[0].end() :]
    name = label[1]
    clause = re.split(r"[.!?]", tail, maxsplit=1)[0].strip()
    if re.search(r"[,;]|\b(and|or|but|not|и|или|но|не)\b", clause):
        return False
    return bool(
        re.fullmatch(re.escape(name) + r"(?: (?:when|if|in|for|to|при|для) [\w -]+)?", clause)
    )


def choose(objective: str, candidates: dict[str, str]) -> str:
    sources = [task for task, fact in candidates.items() if matches(objective, fact)]
    if len(sources) != 1:
        raise ValueError("Select exactly one prior decision by name or use its task ID.")
    return sources[0]


def discover(log: ChatLog, store: Path, board: Board, claim: Claim, grant: Grant) -> str:
    """Return a suggestion from this reviewer's own verified, marked objectives."""
    from alveo.orchestration import chat_delivery, review_context

    target = review_context.review_target(board, claim, grant)
    objective = chat_delivery._brief(log, store, target).decode()
    candidates: dict[str, str] = {}
    for attempt in board.attempts.values():
        job = attempt.job
        if (
            attempt.replacement
            or not job.task
            or job.task == target.task
            or job.feature != target.feature
            or not job.code
            or not job.code.decision_objective
            or not attempt.review
            or attempt.review.thread != grant.reviewer
            or attempt.review.state != "approve"
            or not attempt.integration
            or attempt.integration.state != "passed"
        ):
            continue
        if len(candidates) >= 32:
            raise ValueError("More than 32 marked decisions. Supply the original task ID.")
        origin = review_context._origin(board, claim, grant, job.task)
        candidates[job.task] = review_context._read(log, store, origin)
    return choose(objective, candidates)
