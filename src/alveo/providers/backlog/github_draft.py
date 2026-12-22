"""Draft PR previews and explicit, single-use GitHub grants for open Spec Kit tasks."""

import json
import os
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.project import _publish_registration, _read_managed_file
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.runs import _digest, _project
from alveo.providers.backlog.github import _REPOSITORY, _TARGET
from alveo.providers.backlog.github_ci import _validate_ref, _validate_required
from alveo.providers.specs.speckit import read_speckit_task_snapshot
from alveo.security.secrets import validate_task_text
from alveo.storage import _DATABASE_NAME, EventInput, JsonValue, LocalEventStore, StoredEvent

_KINDS = ("github.read", "github.draft", "github.ack", "github.drafted", "github.ci")
_HISTORY_ERROR = "GitHub checkpoint mismatch. Reconcile the original journal. Never resend."


def _checkpoint(log: ChatLog, journal: LocalEventStore | None) -> bytes | None:
    """Detect lost or rolled-back SQLite history independently of the chat cursor."""
    scope = log.project.scope
    latest = None
    if journal:
        for kind in _KINDS:
            row = journal.latest_event(scope, kind=kind, correlation_id=log.binding)
            if row and (not latest or row.sequence > latest.sequence):
                latest = row
    expected = _digest(asdict(latest)).encode() if latest else None
    with _store_dir(log.location[0], log.location) as fd:
        saved, _ = _read_managed_file(fd, f".github-{scope.project_id}", private=True)
    if saved != expected:
        raise ValueError(_HISTORY_ERROR)
    return expected


def _advance(log: ChatLog, previous: bytes | None, row: StoredEvent) -> bytes:
    """Durably fence each approval and acknowledgement before the next external call."""
    name = f".github-{log.project.scope.project_id}"
    value = _digest(asdict(row)).encode()
    with _store_dir(log.location[0], log.location) as fd:
        if _read_managed_file(fd, name, private=True)[0] != previous:
            raise ValueError(_HISTORY_ERROR)
        if previous is None:
            _publish_registration(fd, value, name=name)
        else:
            staged = f".github-{uuid4().hex}.tmp"
            _publish_registration(fd, value, name=staged)
            os.replace(staged, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
    return value


class _Scope(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    version: int = Field(ge=1, le=1)
    repository_id: str = Field(pattern=r"^[a-zA-Z0-9_=-]{1,128}$")
    visibility: Literal["PRIVATE", "PUBLIC", "INTERNAL"]
    account: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9-]{0,38}$")
    base: str
    base_head: str


def _source(log: ChatLog, feature: str, task: str) -> str:
    if log.project.provider != "spec-kit" or not re.fullmatch(r"T[0-9]{3,12}", task):
        raise ValueError("Select a registered Spec Kit project and canonical task.")
    source = read_speckit_task_snapshot(log.project.root, feature, task)
    if (
        source.context.feature != feature
        or source.context.missing_artifacts
        or source.task.completed
    ):
        raise ValueError("Select an open task in a complete canonical feature directory.")
    return _digest([log.binding, feature, task, source.context.to_dict()])


def draft(
    root: Path,
    store: Path,
    feature: str,
    task: str,
    url: str,
    branch: str,
    head: str,
    required: list[str],
    payload: object,
    *,
    connect: bool,
    follow: bool,
    approval: str | None,
    repair: object | None = None,
) -> dict[str, object]:
    scope = _Scope.model_validate(payload)
    target = _REPOSITORY.fullmatch(url)
    if not target or scope.base == branch or scope.base_head == head:
        raise ValueError("Select one repository URL and distinct base and head revisions.")
    repo = target["repo"]
    _validate_ref(branch, head)
    _validate_ref(scope.base, scope.base_head)
    _validate_required(required)
    for value in (repo, branch, scope.base, scope.account, scope.repository_id, *required):
        validate_task_text(value)
    with chat_history(root, store) as log:
        source = _source(log, feature, task)
        key = _digest(["github.draft", log.project.scope.project_id, scope.repository_id, branch])
        details = {
            **scope.model_dump(),
            "repository": repo,
            "branch": branch,
            "head": head,
            "required": required,
            "title": f"Review {task}",
            "body": f"Proposed revision `{head}`\n\n`ALVEO-draft-{key[:24]}`",
        }
        if repair is not None:
            from alveo.providers.backlog.github_repair import prepare

            if connect or follow:
                raise ValueError("Repair cannot contact GitHub.")
            return prepare(log, store, feature, task, source, details, key, repair, approval)
        if connect:
            return _connected(log, store, feature, task, source, details, key, follow, approval)
        if follow or approval is not None:
            raise ValueError("A local preview grants no GitHub operation.")
        return {
            **details,
            "state": "preview",
            "advisory": True,
            "digest": _digest([source, details]),
            "next": "Verify the audience and both revisions independently before owner review.",
        }


def _record(event: StoredEvent, log: ChatLog, kind: str, parent: str | None) -> dict[str, Any]:
    payload = json.loads(event.payload_json)
    if (
        event.kind != kind
        or event.correlation_id != log.binding
        or event.actor_id != "local-cli"
        or event.causation_id != parent
        or event.revision != 1
        or event.schema_version != 1
        or not isinstance(payload, dict)
    ):
        raise ValueError("Check the original GitHub reservation. Never resend.")
    return payload


def _connected(
    log: ChatLog,
    store: Path,
    feature: str,
    task: str,
    source: str,
    details: dict[str, Any],
    key: str,
    follow: bool,
    approval: str | None,
) -> dict[str, object]:
    from alveo.providers.backlog.github_transport import GitHub, tool

    project = log.project
    location = log.location
    scope = project.scope
    journal = None
    if os.path.lexists(location[0] / _DATABASE_NAME):
        journal = LocalEventStore(store, create=False, expected_location=location)
    checkpoint = _checkpoint(log, journal)
    sequence = journal.head_sequence(scope) if journal else 0
    done = _digest(["github.drafted", key])
    acknowledged = _digest(["github.ack", key])
    claim = journal.get_event(scope, key) if journal else None
    response = journal.get_event(scope, acknowledged) if journal else None
    receipt = journal.get_event(scope, done) if journal else None
    fingerprint = _digest([source, details])
    saved = None
    expected = None
    if claim:
        record = _record(claim, log, "github.draft", None)
        if record.get("plan") != fingerprint:
            raise ValueError("Check the reserved task, head and original scope. Never resend.")
    if response:
        expected = _record(response, log, "github.ack", key)
        if not claim or expected.get("plan") != fingerprint:
            raise ValueError("Check the original draft acknowledgement.")
    if receipt:
        saved = _record(receipt, log, "github.drafted", key)
        url = saved.get("url")
        target = _TARGET.fullmatch(url) if isinstance(url, str) else None
        if (
            not claim
            or not target
            or target["kind"] != "pull"
            or target["repo"] != details["repository"]
            or saved.get("plan") != fingerprint
            or (expected is not None and saved != expected)
        ):
            raise ValueError("Check the original draft receipt.")
    if claim and not follow:
        if approval is not None:
            raise ValueError("Already reserved. Use --follow. Never resend.")
        return {"state": "draft", "url": saved["url"]} if saved else {"state": "reconcile"}
    if follow and not claim:
        raise ValueError("No matching draft reservation.")
    operation = "inspect-ci" if saved else ("reconcile" if claim else "create-draft")
    binary = tool(project.root)
    digest = _digest(["github.connect", operation, fingerprint, binary, sequence, expected, saved])
    if approval is None:
        return {
            **details,
            "operation": operation,
            "state": "preview",
            "gh_sha256": binary[1],
            "digest": digest,
            **({"url": saved["url"]} if saved else {}),
        }
    if approval != digest:
        raise ValueError("GitHub scope or journal changed. Review a new preview.")

    journal = journal or LocalEventStore(store, expected_location=location)

    def verify() -> None:
        if (
            _project(project.root) != project
            or _source(log, feature, task) != source
            or tool(project.root) != binary
            or journal.head_sequence(scope) != sequence
            or _checkpoint(log, journal) != checkpoint
        ):
            raise ValueError("Inputs changed. Check the original reservation before continuing.")

    def append(kind: str, event_id: str, payload: dict[str, JsonValue], parent: str | None) -> None:
        nonlocal sequence, checkpoint
        event = EventInput(
            kind=kind,
            event_id=event_id,
            actor_id="local-cli",
            correlation_id=log.binding,
            causation_id=parent,
            payload=payload,
        )
        row = journal.append(scope, event, expected_sequence=sequence)
        checkpoint = _advance(log, checkpoint, row)
        sequence = row.sequence

    client = GitHub(binary[0], details)
    # Consume the exact read permission before starting gh, even if the request fails.
    append(
        "github.read", digest, {"plan": fingerprint, "operation": operation}, key if claim else None
    )
    verify()
    if not claim:
        client.observe(empty=True)
        verify()
        # A committed reservation is permanent. Any interruption now requires readback.
        append("github.draft", key, {"plan": fingerprint, "approval": digest}, None)
        verify()
        created = client.create()
        expected = {"plan": fingerprint, **created}
        append("github.ack", acknowledged, expected, key)
        verify()
    observed = client.observe(ci=saved is not None)
    verify()
    if saved:
        if observed["id"] != saved.get("id") or observed["url"] != saved["url"]:
            raise ValueError("The PR identity changed. Stop and verify independently.")
        append(
            "github.ci",
            _digest(["github.ci", digest]),
            {"head": details["head"], "state": observed["state"], "checks": observed["checks"]},
            digest,
        )
        observed.pop("id")
        return {**observed, "head": details["head"]}
    if expected is not None and expected != {"plan": fingerprint, **observed}:
        raise ValueError("Readback differs from the draft response. Reconcile before continuing.")
    append(
        "github.drafted",
        done,
        {"plan": fingerprint, "url": observed["url"], "id": observed["id"]},
        key,
    )
    return {"state": "draft", "url": observed["url"]}
