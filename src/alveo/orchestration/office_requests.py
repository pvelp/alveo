"""Validate offline office selections against private coordinator records."""

import re
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from alveo.config.models import ConfigModel, StableId
from alveo.context.request import CHAT_REQUEST_LIMIT
from alveo.orchestration.advisor import Digest
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Assign, Board, Claim, HostId, ProjectId, Thread
from alveo.orchestration.project_chats import _coordinate
from alveo.orchestration.runs import _digest, plan_run
from alveo.providers.specs.speckit import SpecKitContext


class Choice(ConfigModel):
    task: str = Field(pattern=r"^T[0-9]{3,8}$")
    role: StableId
    pin: Digest


class OfficeGroup(ConfigModel):
    requests: list[Choice] = Field(min_length=1, max_length=32)
    coordinator: HostId
    threads: list[Thread] = Field(min_length=1, max_length=32)


def _pin(log: ChatLog, parent: str) -> str:
    # Parent already covers registration, feature identity, journal and exact inputs.
    return _digest(["office-v1", log.binding, log.last, parent])


def queue(
    log: ChatLog,
    store: Path,
    context: SpecKitContext,
    candidates: dict[str, str],
    suggestions: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Only the IDs, optional suggestions and opaque change detectors leave the host."""
    if not context.feature or context.missing_artifacts:
        return []
    roles = {row["task"]: row["role"] for row in suggestions}
    rows = []
    for task, brief in candidates.items():
        if not re.fullmatch(r"T[0-9]{3,8}", task) or len(brief.encode()) > CHAT_REQUEST_LIMIT:
            continue
        parent = plan_run(log.project.root, context.feature, task, store)
        if parent.project != log.project or parent.artifacts != context.artifacts:
            raise ValueError("The feature changed. Refresh the office.")
        if not log.cancelled(parent.digest):
            rows.append(
                {"task": task, "role": roles.get(task, ""), "pin": _pin(log, parent.digest)}
            )
    return rows


def preview(
    log: ChatLog,
    store: Path,
    feature: str,
    rows: list[dict[str, str]],
    group: OfficeGroup,
) -> dict[str, Any]:
    """Never accept host options from the board or reserve calls through resume."""
    current = {row["task"]: row["pin"] for row in rows}
    # The CLI sorts JSON keys. Match that order before hashing the call list.
    chosen = dict(sorted((item.task, item.role) for item in group.requests))
    if len(chosen) != len(group.requests) or any(
        current.get(item.task) != item.pin for item in group.requests
    ):
        raise ValueError("Refresh the original office and select distinct current tasks.")
    command = Assign(
        action="assign",
        coordinator=group.coordinator,
        threads=group.threads,
        feature=feature,
        assigned=chosen,
    )
    result = _coordinate(log, store, command, approval=None)
    if not isinstance(result, dict) or result["state"] != "preview":
        raise ValueError("Check task eligibility and current staff availability.")
    # Selection reopens the feature. Detect drift even during this single preview.
    claim = Claim.model_validate(result["operation"])
    expected = {item.task: (item.role, item.pin) for item in group.requests}
    if (
        claim.grant
        or len(claim.pending) != len(expected)
        or any(
            job.code
            or not job.task
            or not job.parent
            or job.feature != feature
            or expected.get(job.task) != (job.role, _pin(log, job.parent))
            for job in claim.pending
        )
    ):
        raise ValueError("The selected work changed. Refresh the office before planning.")
    return {"command": command.model_dump(mode="json", exclude_unset=True), "preview": result}


class ChatChoice(ConfigModel):
    action: Literal["open-chat"]
    role: StableId
    pin: Digest


class OfficeChat(ConfigModel):
    request: ChatChoice
    coordinator: HostId
    threads: list[Thread] = Field(min_length=1, max_length=32)


class ChatMetadata(ConfigModel):
    """An authenticated coordinator supplies these fields separately from the page."""

    id: HostId
    projectId: ProjectId
    hostId: Literal["local"]
    cwd: str
    archived: bool
    status: Literal["active", "idle"]
    turn: HostId | None = None


class OfficeTarget(ConfigModel):
    request: ChatChoice
    coordinator: HostId
    target: ChatMetadata


def chat_pins(
    log: ChatLog, board: Board, report: dict[str, Any], text_work: list[dict[str, object]]
) -> dict[str, str]:
    """Opaque change detectors only. A matching pin is never a host credential."""
    held = {row["role"] for row in [*text_work, *report["delivery"]] if row["state"] == "stale"}
    held.update(job.role for job in board.pending.values() if job.token not in board.running)
    return {
        role: _digest(["office-open-chat-v1", log.binding, log.last, role])
        for role, thread in board.members.items()
        if thread != board.coordinator
        and role not in {"coordinator", "lead", "specialist"}
        and role not in held
        and report["context_health"].get(role) != "attention"
    }
