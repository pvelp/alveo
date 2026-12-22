"""One correction for an omitted excerpt in an otherwise complete finding."""

import hashlib
import json
from pathlib import Path

from alveo.orchestration import chat_delivery as delivery
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Pending, Reference, ReferenceEvent, Report
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import code_contract


def _current(log: ChatLog, store: Path, board: Board, job: Pending) -> delivery.Revision:
    group = board.groups.get(job.token)
    if (
        not group
        or group in board.stopped
        or job.thread != board.members.get(board.review_role(job))
        or not job.code
        or job.code.stage != "review"
        or not job.code.previous
    ):
        raise ValueError("Check the original Balanced review.")
    attempt = delivery.selected(board, job.code.previous)
    if (
        attempt.next_step() != "review"
        or not attempt.test
        or not attempt.test.tests
        or attempt.test.state != "passed"
        or attempt.job.thread == job.thread
        or attempt.job.code is None
        or attempt.job.code.model_copy(update={"stage": "review", "previous": attempt.job.token})
        != job.code
    ):
        raise ValueError("Check the tested revision.")
    from alveo.orchestration.review_context import check_link

    check_link(log, store, board, job)
    delivery._mutation_checks(board, attempt.job.token)
    for gate in board.regressions(attempt.job.token):
        from alveo.orchestration.chat_regression import suite

        suite(log, gate)
    for peer in board.grants[group].pending:
        delivery._source(log, store, peer)
    return delivery._revision(log, store, attempt)


def _stop(log: ChatLog, board: Board, job: Pending, report: Report) -> dict[str, object]:
    failed = report.model_copy(update={"state": "failed", "stop_reason": "incomplete-review"})
    log.append(failed.model_dump(mode="json"))
    return {**board.receipt(job, failed), "accepted": False}


def observe(
    log: ChatLog, store: Path, board: Board, job: Pending, report: Report, body: str
) -> dict[str, object] | None:
    if not job.code or job.code.stage != "review" or job.token not in board.groups:
        return None
    grant = board.grants[board.groups[job.token]].grant
    if grant and grant.evidence_review:
        return None
    prior = board.references.get(job.token)
    try:
        data = code_contract._response(body)
    except ValueError:
        if prior and prior.prompt_sha256:
            return _stop(log, board, job, report)
        raise
    if prior:
        if prior.prompt_sha256 is None:
            raise ValueError("Only the missing excerpt may change on the approved review.")
        if "stop" in data:
            return None
        if _digest(data) != prior.expected:
            return _stop(log, board, job, report)
        _current(log, store, board, job)
        return None
    findings = data.get("findings")
    if (
        data.get("verdict") != "request_changes"
        or not isinstance(findings, list)
        or len(findings) != 1
        or not isinstance(findings[0], dict)
    ):
        return None
    finding = findings[0]
    evidence = finding.get("evidence")
    if (
        not isinstance(evidence, dict)
        or evidence.get("severity") != "normal"
        or "excerpt" in evidence
    ):
        return None
    if job.code.previous in board.reassessments:
        return _stop(log, board, job, report)
    rev = _current(log, store, board, job)
    if not job.code.previous or not board.repair_available(job.code.previous):
        return _stop(log, board, job, report)
    files = rev.files | rev.changes
    path, line = finding.get("path"), finding.get("line")
    if (
        not isinstance(path, str)
        or path not in files
        or type(line) is not int
        or not 1 <= line <= len(files[path].splitlines())
    ):
        raise ValueError("A reference requires one verified path and line.")
    evidence["excerpt"] = files[path].splitlines()[line - 1].strip()
    code_contract.parse_review(
        json.dumps(data, ensure_ascii=False), files, profile=rev.scope.profile
    )
    assert report.turn and report.reply_sha256
    event = ReferenceEvent(
        token=job.token, turn=report.turn, original=report.reply_sha256, expected=_digest(data)
    )
    board.apply(event)
    log.append(event.model_dump(mode="json"))
    return {"state": "reference-required", "token": job.token, "calls": [], "accepted": False}


def reserve(
    log: ChatLog, store: Path, board: Board, command: Reference, approval: str | None
) -> dict[str, object]:
    th = command.thread
    gap = board.references.get(command.token)
    job = board.pending.get(command.token)
    if (
        not gap
        or gap.prompt_sha256
        or not job
        or board.last_turns.get(th.id) != job.before
        or any(
            peer not in board.references or board.references[peer].prompt_sha256
            for peer in board.pending
            if peer != command.token
        )
        or th.id != job.thread
        or th.status != "idle"
        or th.turn != gap.turn
        or board.running.get(job.token) != gap.turn
    ):
        raise ValueError("Refresh the original incomplete review.")
    _current(log, store, board, job)
    from alveo.orchestration.review_gap import INSTRUCTIONS

    prompt = (
        "Your one finding omitted evidence.excerpt. No tools or delegation. "
        "Check the resulting line in the original review. Repeat exactly the same JSON, "
        "adding only evidence.excerpt with the trimmed resulting line. "
        f"If uncertain, stop. {INSTRUCTIONS}Start with this exact first line:\n" + job.token
    )
    event = gap.model_copy(update={"prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()})
    calls = [
        {
            "tool": "send_message_to_thread",
            "role": job.role,
            "task": job.task,
            "token": job.token,
            "args": {"threadId": job.thread, "hostId": "local", "prompt": prompt},
        }
    ]
    digest = _digest([log.binding, log.last, command.model_dump(mode="json"), calls])
    if approval is not None:
        if digest != approval:
            raise ValueError("Preview the current correction again.")
        board.apply(event)
        log.append(event.model_dump(mode="json"))
    return {
        "state": "reserved" if approval else "preview",
        "digest": digest,
        "calls": calls,
        "group": board.groups[job.token],
        "accepted": False,
    }
