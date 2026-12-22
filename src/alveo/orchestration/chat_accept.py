"""One separate owner approval for a verified private integration."""

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.project import _publish_registration
from alveo.orchestration import chat_delivery
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Attempt, Board, Execution
from alveo.orchestration.chat_team import fingerprint_at
from alveo.orchestration.runs import _digest, _project
from alveo.providers.runtimes import chat_worktree, code_contract
from alveo.providers.runtimes._packet_store import read_packet
from alveo.providers.specs.speckit import _ARTIFACT_LIMIT, SpecKitContext, read_speckit_context
from alveo.storage import EventInput, LocalEventStore
from alveo.storage._atomic import rename_no_replace

_CLAIM = "codex.patch-applying"
_RECEIPT = "codex.patch-applied"


def _event(
    log: ChatLog, integration: Execution, kind: str, digest: str, checklist: str | None = None
) -> EventInput:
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
            **({"checklist_sha256": checklist} if checklist else {}),
        },
    )


@dataclass(frozen=True)
class Application:
    state: str
    checklist: str | None = None
    claim_sequence: int | None = None
    receipt_sequence: int | None = None
    claim_time: str | None = None
    receipt_time: str | None = None


def application_state(log: ChatLog, integration: Execution) -> str:
    """Read durable application history. Never infer success from the current source bytes."""
    return application(log, integration).state


def application(log: ChatLog, integration: Execution) -> Application:
    journal = LocalEventStore(log.location[0], create=False, expected_location=log.location)
    digest = ""
    sequence = 0
    claim_time = None
    checklist = None
    for kind in (_CLAIM, _RECEIPT):
        event = _event(log, integration, kind, digest, checklist)
        row = journal.get_event(log.project.scope, event.event_id)
        if not row:
            if kind == _CLAIM:
                receipt = _event(log, integration, _RECEIPT, digest)
                if journal.get_event(log.project.scope, receipt.event_id):
                    raise ValueError("Missing original patch approval.")
                return Application("pending")
            return Application("reconcile", claim_sequence=sequence, claim_time=claim_time)
        payload = json.loads(row.payload_json)
        if not isinstance(payload, dict) or row.sequence <= sequence:
            raise ValueError("Check patch approval evidence.")
        if kind == _CLAIM:
            sequence = row.sequence
            claim_time = row.created_at
            stored = payload.get("digest")
            if not isinstance(stored, str) or not re.fullmatch("[0-9a-f]{64}", stored):
                raise ValueError("Check patch approval evidence.")
            digest = stored
            checklist = payload.get("checklist_sha256")
            if checklist is not None and (
                not isinstance(checklist, str) or not re.fullmatch("[0-9a-f]{64}", checklist)
            ):
                raise ValueError("Check the original checklist receipt.")
            event = _event(log, integration, kind, digest, checklist)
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
        if kind == _RECEIPT:
            return Application(
                "applied", checklist, sequence, row.sequence, claim_time, row.created_at
            )
    raise ValueError("Missing patch receipt.")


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


def _reviewed_jobs(log: ChatLog, board: Board, event: Execution) -> list[Attempt]:
    if (
        event.stage != "integrate"
        or event.state != "passed"
        or not event.patch_sha256
        or not event.tests
        or not 1 <= len(event.tokens) <= 32
    ):
        raise ValueError("Missing integrated test or patch evidence.")
    jobs = [chat_delivery.selected(board, token) for token in event.tokens]
    if _project(log.project.root, provider=None) != log.project:
        raise ValueError("The reviewed registration changed.")
    from alveo.orchestration.review_context import check_link

    for attempt in jobs:
        job = attempt.job
        check_link(log, log.location[0], board, job)
        if (
            not job.code
            or not job.thread
            or attempt.integration != event
            or board.next_step(job.token) != "patch"
            or not attempt.test
            or attempt.test.stage != "test"
            or attempt.test.tokens != [job.token]
            or not attempt.test.tests
            or attempt.test.state != "passed"
            or any(
                gate.token not in attempt.test.regression_tests
                or gate.token not in event.regression_tests
                for gate in board.regressions(job.token)
            )
            or not attempt.review
            or attempt.review.state != "approve"
            or not attempt.review.thread
            or attempt.review.thread == job.thread
            or board.members.get(board.review_role(job)) != attempt.review.thread
            or (board.members.get(job.code.author) != job.thread and not board.local_author(job))
        ):
            raise ValueError("Check the independent review and passing tests for every task.")
    return jobs


def _verify_bundle(
    log: ChatLog, event: Execution, files: dict[str, str], changes: dict[str, str], profile: str
) -> tuple[bytes, Path, dict[str, tuple[int, int, int, int]]]:
    store = log.location[0]
    patch = code_contract.make_patch(files, changes, profile=profile)
    if (
        not event.patch_sha256
        or event.snapshot != _digest([files, changes])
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
    return patch, backup, versions


def _plan(
    log: ChatLog,
    board: Board,
    event: Execution,
    *,
    complete: bool = False,
) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    from alveo.orchestration.chat_conflicts import require_settled

    store = log.location[0]
    jobs = _reviewed_jobs(log, board, event)
    for attempt in jobs:
        job = attempt.job
        assert job.code
        require_settled(log, board, job.feature, job.task, job.code.scope)
    files, changes = chat_delivery._bundle(log, store, board, event.tokens)
    code = jobs[0].job.code
    assert code
    profile = code.scope.profile
    patch, backup, versions = _verify_bundle(log, event, files, changes, profile)
    plan: dict[str, Any] = {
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
    if complete:
        from alveo.providers.specs.task_updates import checklist_edit

        feature = jobs[0].job.feature
        if (
            log.project.provider != "spec-kit"
            or not feature
            or any(a.job.feature != feature or not a.job.task for a in jobs)
        ):
            raise ValueError("Completion requires integrated tasks from one Spec Kit feature.")
        tasks = sorted(str(a.job.task) for a in jobs)
        path, before, after = checklist_edit(log.project.root, feature, tasks)
        if path in files or path in changes:
            raise ValueError("The canonical checklist cannot be part of the code patch.")
        location = PurePosixPath(path)
        with _directory(None, log.project.root.parts[1:]) as root:
            with _directory(root, location.parent.parts) as parent:
                versions[path] = _version(parent, location.name)
        # Revalidate the task and source pins across both independent reads.
        if chat_delivery._bundle(log, store, board, event.tokens) != (files, changes):
            raise ValueError("The task or source files changed during completion preview.")
        files[path] = before.decode()
        changes[path] = after.decode()
        plan["completion"] = {
            "path": path,
            "tasks": tasks,
            "before": hashlib.sha256(before).hexdigest(),
            "after": hashlib.sha256(after).hexdigest(),
        }
        plan["targets"] = sorted(changes)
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


def _verify_files(root: int, expected: dict[str, str], checklist: str | None) -> None:
    for key, value in expected.items():
        limit = _ARTIFACT_LIMIT if key == checklist else 24000
        if _read(root, PurePosixPath(key), limit) != value.encode():
            raise ValueError("Check the incomplete patch and private backup.")


def _surrounding_context(root: Path, feature: str) -> SpecKitContext:
    """The checklist itself is verified bytewise, including while held in backup."""
    context = read_speckit_context(root, feature)
    return replace(
        context,
        artifacts=tuple(ref for ref in context.artifacts if ref.kind != "tasks"),
        missing_artifacts=tuple(p for p in context.missing_artifacts if p != f"{feature}/tasks.md"),
    )


def _apply(
    log: ChatLog,
    board: Board,
    event: Execution,
    plan: dict[str, Any],
    files: dict[str, str],
    changes: dict[str, str],
    context: SpecKitContext | None,
) -> None:
    with (
        _store_dir(log.location[0], log.location) as store,
        _directory(None, log.project.root.parts[1:]) as root,
    ):
        name = Path(plan["backup"]).name
        os.mkdir(name, 0o700, dir_fd=store)
        os.fsync(store)
        with _directory(store, (name,)) as backup:
            checklist = plan.get("completion", {}).get("path")
            expected = files | changes
            code = {key: value for key, value in expected.items() if key != checklist}

            def verify_code() -> None:
                _verify_files(root, code, None)
                if context is None:
                    return
                if (
                    _project(log.project.root) != log.project
                    or fingerprint_at(log.project.root, store) != log._team
                    or _surrounding_context(log.project.root, plan["features"][0]) != context
                ):
                    raise ValueError("The project, feature or team changed.")
                for token in event.tokens:
                    job = chat_delivery.selected(board, token).job
                    if not job.code or not job.parent or log.cancelled(job.parent):
                        raise ValueError("The reviewed task changed.")
                    missing = tuple(path for path in job.code.scope.create if path not in changes)
                    if missing:
                        code_contract.read_sources(
                            root, (), missing, profile=job.code.scope.profile
                        )

            order = sorted(changes, key=lambda key: (key == checklist, key))
            for index, key in enumerate(order):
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
                    if key == checklist:
                        verify_code()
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
                                    or _read(
                                        backup, path, _ARTIFACT_LIMIT if key == checklist else 24000
                                    )
                                    != files[key].encode()
                                ):
                                    raise ValueError("The original changed during application.")
                                if key == checklist:
                                    verify_code()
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
            verify_code()
            if checklist:
                _verify_files(root, {checklist: expected[checklist]}, checklist)


def accept_patch(
    root: Path,
    store: Path,
    task: str,
    approval: str | None,
    *,
    feature: str | None = None,
    complete: bool = False,
) -> dict[str, Any]:
    with chat_history(root, store) as log:
        board = chat_delivery.replay(log)
        event = _integration(board, task, feature)
        prior = application(log, event)
        state, checklist = prior.state, prior.checklist
        summary = {
            "integration": event.key,
            "patch_sha256": event.patch_sha256,
            "backup": str(log.location[0] / ("patch-" + event.key)),
        }
        if state != "pending":
            if approval is not None:
                raise ValueError("Patch already claimed. Check its receipt and backup.")
            if checklist:
                summary["checklist_sha256"] = checklist
            return {**summary, "state": state}
        plan, files, changes = _plan(log, board, event, complete=complete)
        if approval is None:
            if complete:
                from alveo.orchestration.coordinator import after_completion

                text = changes[plan["completion"]["path"]].removeprefix("\ufeff")
                advisory = after_completion(log, board, plan["features"][0], text)
                return {**plan, "after_completion": advisory}
            return plan
        if approval != plan["digest"]:
            raise ValueError("The patch or approval changed. Preview again.")
        if complete:
            checklist = plan["completion"]["after"]
            summary["checklist_sha256"] = checklist
        journal = LocalEventStore(store, create=False, expected_location=log.location)
        claim = journal.append(
            log.project.scope,
            _event(log, event, _CLAIM, approval, checklist),
            expected_sequence=log._head,
        )
        try:
            context = (
                _surrounding_context(log.project.root, plan["features"][0]) if complete else None
            )
            if (
                claim.sequence != log._head + 1
                or _plan(log, board, event, complete=complete)[0] != plan
            ):
                raise ValueError
            if journal.head_sequence(log.project.scope) != claim.sequence:
                raise ValueError
            _apply(log, board, event, plan, files, changes, context)
            receipt = journal.append(
                log.project.scope,
                _event(log, event, _RECEIPT, approval, checklist),
                expected_sequence=claim.sequence,
            )
        except (OSError, ValueError):
            raise ValueError(
                "Application needs reconciliation. Inspect the checkout and private backup "
                "with team accept before further work."
            ) from None
        from alveo.learning.chat_lessons import after_application

        return {**summary, "state": "applied", **after_application(log, board, receipt)}
