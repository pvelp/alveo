"""One separate owner approval for a verified private integration."""

import json
import os
import re
import stat
from pathlib import Path, PurePosixPath
from typing import Any

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.project import _publish_registration
from alveo.orchestration import chat_delivery
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Board, Execution
from alveo.orchestration.runs import _digest, _project
from alveo.providers.runtimes import chat_worktree, code_contract
from alveo.providers.runtimes._packet_store import read_packet
from alveo.storage import EventInput, LocalEventStore
from alveo.storage._atomic import rename_no_replace

_CLAIM = "codex.patch-applying"
_RECEIPT = "codex.patch-applied"


def _event(log: ChatLog, integration: Execution, kind: str, digest: str) -> EventInput:
    return EventInput(
        kind=kind,
        actor_id="local-cli",
        correlation_id=log.binding,
        event_id=_digest([kind, log.binding, integration.key]),
        causation_id=integration.key
        if kind == _CLAIM
        else _digest([_CLAIM, log.binding, integration.key]),
        payload={
            "integration": integration.key,
            "patch_sha256": integration.patch_sha256,
            "digest": digest,
        },
    )


def application_state(log: ChatLog, integration: Execution) -> str:
    """Read durable application history. Never infer success from the current source bytes."""
    journal = LocalEventStore(log.location[0], create=False, expected_location=log.location)
    digest = ""
    sequence = 0
    for kind in (_CLAIM, _RECEIPT):
        event = _event(log, integration, kind, digest)
        row = journal.get_event(log.project.scope, event.event_id)
        if not row:
            if kind == _CLAIM:
                receipt = _event(log, integration, _RECEIPT, digest)
                if journal.get_event(log.project.scope, receipt.event_id):
                    raise ValueError("Missing original patch approval.")
                return "pending"
            return "reconcile"
        payload = json.loads(row.payload_json)
        if not isinstance(payload, dict) or row.sequence <= sequence:
            raise ValueError("Check patch approval evidence.")
        if kind == _CLAIM:
            sequence = row.sequence
            stored = payload.get("digest")
            if not isinstance(stored, str) or not re.fullmatch("[0-9a-f]{64}", stored):
                raise ValueError("Check patch approval evidence.")
            digest = stored
            event = _event(log, integration, kind, digest)
        if (
            row.actor_id != event.actor_id
            or row.kind != kind
            or row.correlation_id != log.binding
            or row.causation_id != event.causation_id
            or row.schema_version != 1
            or row.revision != 1
            or payload != event.payload
        ):
            raise ValueError("Check the original patch receipt.")
    return "applied"


def _integration(board: Board, task: str, feature: str | None) -> Execution:
    matches = [
        a
        for a in board.attempts.values()
        if a.job.task == task
        and not a.replacement
        and (feature is None or feature == a.job.feature)
    ]
    if len(matches) != 1 or board.next_step(matches[0].job.token) != "patch":
        raise ValueError("Select a reviewed task with passing integration. Use --feature for ties.")
    event = matches[0].integration
    if not event or not event.patch_sha256 or not event.tests or event.stage != "integrate":
        raise ValueError("Missing integrated test or patch evidence.")
    return event


def _version(parent: int, name: str) -> tuple[int, int, int, int]:
    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o7022
    ):
        raise ValueError("Use regular owner-controlled patch targets.")
    return info.st_dev, info.st_ino, stat.S_IMODE(info.st_mode), info.st_ctime_ns


def _plan(
    log: ChatLog,
    board: Board,
    event: Execution,
) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    store = log.location[0]
    jobs = [chat_delivery.selected(board, token) for token in event.tokens]
    if not jobs or _project(log.project.root, provider=None) != log.project:
        raise ValueError("The reviewed registration changed.")
    for attempt in jobs:
        job = attempt.job
        if (
            not job.code
            or attempt.integration != event
            or board.next_step(job.token) != "patch"
            or not attempt.test
            or not attempt.test.tests
            or attempt.test.state != "passed"
            or not attempt.review
            or attempt.review.state != "approve"
            or not attempt.review.thread
            or attempt.review.thread == job.thread
            or board.members.get(chat_delivery.REVIEWER) != attempt.review.thread
            or board.members.get(job.code.author) != job.thread
        ):
            raise ValueError("Check the independent review and passing tests for every task.")
    files, changes = chat_delivery._bundle(log, store, board, event.tokens)
    code = jobs[0].job.code
    assert code and event.patch_sha256
    profile = code.scope.profile
    patch = code_contract.make_patch(files, changes, profile=profile)
    if (
        event.snapshot != _digest([files, changes])
        or event.profile != chat_delivery._profile(profile)
        or read_packet(store, event.patch_sha256, expected_location=log.location) != patch
    ):
        raise ValueError("The reviewed snapshot, test profile or patch changed.")
    chat_worktree.verify(chat_worktree.path_for(store, event.key), files | changes, profile=profile)
    backup = store / ("patch-" + event.key)
    if os.path.lexists(backup):
        raise ValueError("The private backup path is occupied. Preserve it for review.")
    versions = {}
    with _directory(None, log.project.root.parts[1:]) as root:
        if os.fstat(root).st_dev != log.location[1][0]:
            raise ValueError("Use a private journal on the same volume as the project.")
        for path in changes.keys() & files.keys():
            location = PurePosixPath(path)
            with _directory(root, location.parent.parts) as parent:
                versions[path] = _version(parent, location.name)
    plan = {
        "tasks": [attempt.job.task for attempt in jobs],
        "features": [attempt.job.feature for attempt in jobs],
        "profile": profile,
        "tests": event.tests,
        "integration": event.key,
        "patch_sha256": event.patch_sha256,
        "patch": patch.decode(),
        "root": str(log.project.root),
        "backup": str(backup),
        "targets": sorted(changes),
        "create": sorted(changes.keys() - files.keys()),
        "versions": versions,
    }
    digest = _digest([_CLAIM, log.binding, log.last, event.model_dump(mode="json"), plan])
    return {**plan, "digest": digest, "state": "preview"}, files, changes


def _parents(root: int, path: PurePosixPath) -> None:
    for depth, name in enumerate(path.parent.parts):
        with _directory(root, path.parts[:depth]) as parent:
            try:
                os.mkdir(name, 0o700, dir_fd=parent)
            except FileExistsError:
                continue
            os.fsync(parent)


def _apply(
    log: ChatLog, plan: dict[str, Any], files: dict[str, str], changes: dict[str, str]
) -> None:
    with (
        _store_dir(log.location[0], log.location) as store,
        _directory(None, log.project.root.parts[1:]) as root,
    ):
        name = Path(plan["backup"]).name
        os.mkdir(name, 0o700, dir_fd=store)
        os.fsync(store)
        with _directory(store, (name,)) as backup:
            for index, key in enumerate(sorted(changes)):
                path = PurePosixPath(key)
                stage = f".new-{index}"
                version = plan["versions"].get(key)
                _publish_registration(backup, changes[key].encode(), name=stage)
                if version:
                    os.chmod(stage, version[2], dir_fd=backup)
                    _parents(backup, path)
                else:
                    _parents(root, path)
                with _directory(root, path.parent.parts) as parent:
                    if version:
                        if _version(parent, path.name) != version:
                            raise ValueError("A target changed during application.")
                        # Retain the original inode, including any late writes by an editor.
                        with _directory(backup, path.parent.parts) as saved:
                            rename_no_replace(parent, path.name, saved, path.name)
                            try:
                                os.fsync(saved)
                                if (
                                    _version(saved, path.name)[:3] != version[:3]
                                    or _read(backup, path, 24000) != files[key].encode()
                                ):
                                    raise ValueError("The original changed during application.")
                                rename_no_replace(backup, stage, parent, path.name)
                            except BaseException:
                                # Never replace a concurrent edit. On conflict the original stays
                                # in the private backup and the claim requires reconciliation.
                                rename_no_replace(saved, path.name, parent, path.name)
                                raise
                    else:
                        rename_no_replace(backup, stage, parent, path.name)
                    os.fsync(parent)
                    os.fsync(backup)
            for key, value in (files | changes).items():
                if _read(root, PurePosixPath(key), 24000) != value.encode():
                    raise ValueError("Check the incomplete patch and private backup.")


def accept_patch(
    root: Path,
    store: Path,
    task: str,
    approval: str | None,
    *,
    feature: str | None = None,
) -> dict[str, Any]:
    with chat_history(root, store) as log:
        board = chat_delivery.replay(log)
        event = _integration(board, task, feature)
        state = application_state(log, event)
        summary = {
            "integration": event.key,
            "patch_sha256": event.patch_sha256,
            "backup": str(log.location[0] / ("patch-" + event.key)),
        }
        if state != "pending":
            if approval is not None:
                raise ValueError("Patch already claimed. Check its receipt and backup.")
            return {**summary, "state": state}
        plan, files, changes = _plan(log, board, event)
        if approval is None:
            return plan
        if approval != plan["digest"]:
            raise ValueError("The patch or approval changed. Preview again.")
        journal = LocalEventStore(store, create=False, expected_location=log.location)
        claim = journal.append(
            log.project.scope, _event(log, event, _CLAIM, approval), expected_sequence=log._head
        )
        try:
            if claim.sequence != log._head + 1 or _plan(log, board, event)[0] != plan:
                raise ValueError
            if journal.head_sequence(log.project.scope) != claim.sequence:
                raise ValueError
            _apply(log, plan, files, changes)
            journal.append(
                log.project.scope,
                _event(log, event, _RECEIPT, approval),
                expected_sequence=claim.sequence,
            )
        except (OSError, ValueError):
            raise ValueError(
                "Application needs reconciliation. Inspect the checkout and private backup "
                "with team accept before further work."
            ) from None
        return {**summary, "state": "applied"}
