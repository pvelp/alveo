"""Consume a verified local CI receipt, never arbitrary CI messages or logs."""

import re
import struct
import zlib
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from dulwich.errors import ObjectFormatException, PackedRefsException
from dulwich.index import Stage, UnsupportedIndexFormat, commit_tree
from dulwich.object_store import MemoryObjectStore
from dulwich.objects import Blob
from pydantic import Field

from alveo.bootstrap.discovery import (
    _GIT_READ_LIMIT,
    _discovery_root,
    _git_index,
    _head_revision,
    _head_tree,
    _read,
)
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import FailurePin, HostId, RepairAssignment, Thread
from alveo.orchestration.runs import _digest
from alveo.providers.backlog.github_draft import _checkpoint, _record
from alveo.providers.runtimes.chat_code import Scope, snapshot
from alveo.storage import StoredEvent


class _Request(ConfigModel):
    coordinator: HostId
    threads: list[Thread] = Field(min_length=2, max_length=32)
    author: StableId
    scope: Scope


def _latest(log: ChatLog) -> StoredEvent:
    journal = log._journal
    if not journal:
        raise ValueError("Record a verified CI observation first.")
    row = journal.latest_event(log.project.scope, kind="github.ci", correlation_id=log.binding)
    if not row or _checkpoint(log, journal) != _digest(asdict(row)).encode():
        raise ValueError("Reconcile GitHub activity and refresh the verified checks.")
    return row


def recheck_failure(log: ChatLog, failure: FailurePin, scope: Scope, source: str) -> None:
    if _latest(log).event_id != failure.receipt:
        raise ValueError("The reviewed CI observation changed.")
    # No git subprocess, filters, config includes or object alternates. Only
    # accept an index whose exact tree can be verified against the local commit.
    git = PurePosixPath(".git")
    files = snapshot(log.project.root, scope)
    if _digest(files) != source:
        raise ValueError("The proposed source differs from the checked files.")
    try:
        with _discovery_root(log.project.root) as root:
            if (
                _read(root, git / "HEAD", 4096).strip()
                != f"ref: refs/heads/{failure.branch}".encode()
                or _head_revision(root, git) != failure.head
            ):
                raise ValueError("Check the original CI branch and revision.")
            index = _git_index(_read(root, git / "index", _GIT_READ_LIMIT))
            tree = _head_tree(root, git, expected=failure.head)
            tracked = {e.name: e.sha for e in index if e.stage() == Stage.NORMAL}
            if (
                len(tracked) != len(index)
                or tree
                != commit_tree(MemoryObjectStore(), ((e.name, e.sha, e.mode) for e in index))
                or any(
                    tracked.get(name.encode()) != Blob.from_string(text.encode()).id
                    for name, text in files.items()
                )
            ):
                raise ValueError("CI repair requires unchanged tracked files at the checked head.")
    except (
        OSError,
        KeyError,
        AssertionError,
        struct.error,
        zlib.error,
        ObjectFormatException,
        PackedRefsException,
        UnsupportedIndexFormat,
    ) as exc:
        raise ValueError("Cannot verify the local Git checkout for CI repair.") from exc


def prepare(
    log: ChatLog,
    store: Path,
    feature: str,
    task: str,
    source: str,
    details: dict[str, Any],
    key: str,
    raw: object,
    approval: str | None,
) -> dict[str, object]:
    from alveo.orchestration.project_chats import _coordinate

    request = _Request.model_validate(raw)
    scope = request.scope

    def suite(name: str) -> bool:
        if scope.profile == "unittest":
            return PurePosixPath(name).match("test*.py")
        return bool(re.search(r"\.test\.[cm]?[jt]s$", name))

    if (
        scope.profile not in ("unittest", "web")
        or scope.create
        or not scope.editable
        or any(map(suite, scope.editable))
        or not any(map(suite, scope.context))
    ):
        raise ValueError("Choose tracked targets and read-only regression inputs.")
    row = _latest(log)
    journal = log._journal
    assert journal is not None
    if not row.causation_id:
        raise ValueError("Missing CI read authorization.")
    read = journal.get_event(log.project.scope, row.causation_id)
    proof = _record(row, log, "github.ci", row.causation_id)
    outcomes = proof.get("checks")
    if (
        not read
        or read.sequence + 1 != row.sequence
        or _record(read, log, "github.read", key)
        != {"operation": "inspect-ci", "plan": _digest([source, details])}
        or row.event_id != _digest(["github.ci", row.causation_id])
        or proof.get("head") != details["head"]
        or proof.get("state") != "investigate"
        or not isinstance(outcomes, list)
        or len(outcomes) != len(details["required"])
        or "failure" not in outcomes
        or any(c not in ("failure", "success") for c in outcomes)
        or not timedelta()
        <= datetime.now(UTC) - datetime.fromisoformat(row.created_at)
        <= timedelta(minutes=5)
    ):
        raise ValueError("Refresh the exact draft checks. Only confirmed failures permit repair.")
    if any(
        job.get("code") and (job["code"].get("failure") or {}).get("receipt") == row.event_id
        for record in log.records
        if record.get("kind") == "claim"
        for job in _jobs(record)
    ):
        raise ValueError("This CI observation already has a group. Resume that group.")
    failure = FailurePin(head=details["head"], branch=details["branch"], receipt=row.event_id)
    command = RepairAssignment(
        action="assign",
        mode="balanced",
        coordinator=request.coordinator,
        threads=request.threads,
        feature=feature,
        assigned={task: request.author},
        code={task: scope},
        failure=failure,
    )
    report = _coordinate(log, store, command, approval)
    assert isinstance(report, dict)
    return {
        **report,
        "ci": {
            "repository": details["repository"],
            "branch": failure.branch,
            "head": failure.head,
            "failed": [
                name
                for name, state in zip(details["required"], outcomes, strict=True)
                if state == "failure"
            ],
        },
    }


def _jobs(record: dict[str, Any]) -> list[dict[str, Any]]:
    return list(record["pending"])
