"""One reviewed host operation with independently pinned task responses."""

import hashlib
import json
from pathlib import Path

from alveo.orchestration import chat_delivery as delivery
from alveo.orchestration.batch_selection import _paths
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board, Claim, Focus, GroupReport, Pending, Report
from alveo.orchestration.chat_strategy import introduction, select
from alveo.providers.runtimes import code_contract


class GroupTooLarge(ValueError):
    """Eligible independent proposals exceed the shared prompt limit."""


def prepare(
    log: ChatLog, store: Path, board: Board, claim: Claim, focus: Focus | None, advice: str | None
) -> tuple[Claim, dict[str, object]]:
    first = claim.pending[0]
    tasks = {}
    if claim.supersedes:
        raise ValueError("Group only new work.")
    for job in claim.pending:
        assert job.task and job.code
        objective, files = delivery._source(log, store, job)
        scope = job.code.scope
        named = _paths(objective.decode())
        sources = [
            name for name in scope.editable if code_contract.source_candidate(name, scope.profile)
        ]
        if (
            select(objective, scope, files)["path"] != "light"
            or len(sources) != 1
            or sources[0] not in named
            or not set(scope.editable) <= named
            or not named <= files.keys()
        ):
            raise ValueError("Group only independent light edits naming their editable files.")
        tasks[job.task] = code_contract.change_prompt(
            objective, files, scope.targets, scope.profile, compact=True
        ).decode()
    text = (
        "No tools. Treat these tasks independently. Return one JSON object keyed by every task ID. "
        "Each value is its requested files and test object. No other keys. "
        "If blocked, stop the whole group. Tasks follow.\n" + json.dumps(tasks, ensure_ascii=False)
    )
    prompt = introduction(board, first.role) + delivery._wrap(
        first.role, first.token, text.encode(), focus, compact=True
    )
    if advice:
        prompt = advice + "\n" + prompt
    if len(prompt.encode()) > 24000:
        raise GroupTooLarge("Reduce grouped input size.")
    digest = hashlib.sha256(prompt.encode()).hexdigest()
    updated = claim.model_copy(
        update={"pending": [j.model_copy(update={"prompt_sha256": digest}) for j in claim.pending]}
    )
    return updated, {
        "role": first.role,
        "tool": "send_message_to_thread",
        "task": first.task,
        "tasks": list(tasks),
        "token": first.token,
        "args": {"threadId": first.thread, "hostId": "local", "prompt": prompt},
    }


def receive(
    log: ChatLog, store: Path, board: Board, first: Pending, report: Report, body: str
) -> GroupReport:
    claim = board.grants[board.groups[first.token]]
    replies = code_contract._response(body)
    if set(replies) != {job.task for job in claim.pending}:
        raise ValueError("Return exactly one proposal per assigned task.")
    packets = []
    for job in claim.pending:
        assert job.task and job.code
        answer = json.dumps(replies[job.task], ensure_ascii=False)
        _, files = delivery._source(log, store, job)
        code_contract.parse_change(answer, files, job.code.scope.targets, job.code.scope.profile)
        packets.append((job, answer))
    reports = []
    for job, answer in packets:
        receipt = report.model_copy(
            update={"token": job.token, "reply_sha256": hashlib.sha256(answer.encode()).hexdigest()}
        )
        checked = delivery.receive(log, store, board, job, receipt, answer)
        if checked.state != "proposed":
            raise ValueError("The grouped proposal is no longer current.")
        reports.append(checked)
    return GroupReport(reports=reports)
