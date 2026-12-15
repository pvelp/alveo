"""Publish a reviewed checkbox edit without replacing a file another editor can change."""

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError, field_validator

from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.project import _lock_project, registered_manifest
from alveo.config.models import ConfigModel
from alveo.domain.canonical import ArtifactRef
from alveo.domain.roles import SchemaV1
from alveo.orchestration.packages import PackageError, require_admissible_package
from alveo.orchestration.runs import _Project, check_run, show_run
from alveo.orchestration.runs import _project as _registered_project
from alveo.orchestration.scheduler import DurableScheduler, TaskPhase, TaskState
from alveo.orchestration.scheduler import _project as _scheduler_snapshot
from alveo.security.authority import AuthorityRole
from alveo.security.policy import Principal
from alveo.security.verification import (
    AcceptanceProof,
    VerificationError,
    _source_event,
    require_current_acceptance,
)
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    LocalEventStore,
    StoredEvent,
)

from .speckit import _ARTIFACT_LIMIT, _parsed_task_rows

_KIND = "spec-kit.task-handoff"
_DIGEST = re.compile(r"[a-f0-9]{64}")
_HANDOFF_ID = re.compile(r"task-handoff-[a-f0-9]{64}")
_VERIFICATION_ID = re.compile(r"verification-[a-f0-9]{64}")
type Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
type Ref = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class TaskHandoffError(ValueError):
    """The selected task cannot produce an authorized, current handoff."""


class _VerificationRequired(TaskHandoffError):
    """The trusted caller must present the live verification context."""


class TaskCompletionHandoff(ConfigModel):
    schema_version: SchemaV1 = 1
    status: Literal["awaiting-owner-application"] = "awaiting-owner-application"
    handoff_id: Ref
    run_id: Digest
    package_id: Ref
    package_sha256: Digest
    task_id: Ref
    registration_instance: Digest
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    preimage_sha256: Digest
    postimage_sha256: Digest
    byte_offset: Annotated[int, Field(ge=0, lt=_ARTIFACT_LIMIT)]
    before_marker: Literal[" "] = " "
    after_marker: Literal["x"] = "x"
    result_sha256: Digest
    evidence_ref: Ref
    review_ref: Ref

    @field_validator("path")
    @classmethod
    def check_path(cls, value: str) -> str:
        artifact = ArtifactRef("tasks", value, "0" * 64)
        if PurePosixPath(artifact.path).name != "tasks.md":
            raise ValueError("A handoff must identify its canonical tasks document.")
        return value

    def apply_to(self, preimage: bytes) -> bytes:
        """Reconstruct the proposed bytes after checking the exact preimage. No file write."""
        if (
            len(preimage) > _ARTIFACT_LIMIT
            or _hash(preimage) != self.preimage_sha256
            or preimage[self.byte_offset : self.byte_offset + 1] != b" "
        ):
            raise TaskHandoffError("The canonical task preimage changed. Review a new handoff.")
        proposed = _complete(preimage, self.byte_offset)
        if _hash(proposed) != self.postimage_sha256:
            raise TaskHandoffError("The handoff does not reproduce its recorded postimage.")
        return proposed


def _hash(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _handoff_id(path: str, preimage: str, *, instance: str | None = None) -> str:
    identity = [path, preimage] if instance is None else [instance, path, preimage]
    encoded = json.dumps(identity, ensure_ascii=True, separators=(",", ":")).encode()
    return "task-handoff-" + _hash(encoded)


def _read_tasks(root: Path, path: str) -> bytes:
    with _directory(None, root.parts[1:]) as fd:
        return _read(fd, PurePosixPath(path), _ARTIFACT_LIMIT)


def _observed_digest(root: Path, path: str) -> str | None:
    try:
        return _hash(_read_tasks(root, path))
    except (OSError, ValueError):
        return None


def _complete(data: bytes, index: int) -> bytes:
    return data[:index] + b"x" + data[index + 1 :]


def _checkbox_offset(data: bytes, task_id: str) -> int:
    try:
        text = data.decode("utf-8-sig")
        match = None
        for task, offset in _parsed_task_rows(text):
            if task.id == task_id:
                match = (task, offset)
    except (UnicodeDecodeError, ValueError):
        raise TaskHandoffError("The task document needs an unambiguous UTF-8 checklist.") from None
    if match is None or match[0].completed or not match[0].summary:
        raise TaskHandoffError("The exact task has no open canonical checkbox.")
    offset = len(text[: match[1]].encode()) + (3 if data.startswith(b"\xef\xbb\xbf") else 0)
    if data[offset : offset + 1] != b" ":
        raise TaskHandoffError("Cannot bind the canonical checkbox byte.")
    return offset


def checklist_edit(root: Path, feature: str, tasks: list[str]) -> tuple[str, bytes, bytes]:
    """Derive a single byte-preserving checkbox edit for an integrated task group."""
    from .speckit import _read_task_context

    context, _ = _read_task_context(root, feature)
    if context.feature != feature or not tasks or len(set(tasks)) != len(tasks):
        raise TaskHandoffError("Choose distinct tasks from one canonical Spec Kit feature.")
    path = f"{feature}/tasks.md"
    before = after = _read_tasks(root, path)
    source = next(ref for ref in context.artifacts if ref.kind == "tasks")
    if source.path != path or _hash(before) != source.sha256:
        raise TaskHandoffError("The canonical checklist changed during inspection.")
    for task in tasks:
        after = _complete(after, _checkbox_offset(after, task))
    return path, before, after


def _record(event: StoredEvent) -> TaskCompletionHandoff:
    try:
        handoff = TaskCompletionHandoff.model_validate_json(event.payload_json)
    except ValidationError:
        raise TaskHandoffError("The recorded task handoff is invalid.") from None
    if (
        event.kind != _KIND
        or event.event_id != handoff.handoff_id
        or event.event_id
        not in {
            _handoff_id(handoff.path, handoff.preimage_sha256),
            _handoff_id(
                handoff.path, handoff.preimage_sha256, instance=handoff.registration_instance
            ),
        }
        or event.correlation_id != handoff.run_id
        or event.causation_id != handoff.run_id
    ):
        raise TaskHandoffError("The recorded task handoff has an invalid authority binding.")
    return handoff


def _qualified_handoff(
    project: _Project,
    store: LocalEventStore,
    run_id: str,
    task: TaskState | None,
    expected_sha256: str,
) -> TaskCompletionHandoff:
    if (
        task is None
        or task.phase is not TaskPhase.ACCEPTED
        or task.package.scope != project.scope
        or task.package.run_id != run_id
        or task.holds_resources
        or task.cleanup is None
        or task.lease is None
        or task.result_digest is None
        or task.review_ref is None
        or task.evidence_ref is None
    ):
        raise TaskHandoffError("The exact run and package require independently accepted evidence.")
    run = show_run(project.root, store.location[0], run_id, location=store.location)
    feature, task_id = run.get("feature"), run.get("task_id")
    if not isinstance(feature, str) or not isinstance(task_id, str):
        raise TaskHandoffError("The stored run has no canonical task binding.")
    path = ArtifactRef("tasks", feature + "/tasks.md", expected_sha256).path
    before = _read_tasks(project.root, path)
    if _hash(before) != expected_sha256:
        raise TaskHandoffError("The canonical task preimage changed. Review a new handoff.")
    if check_run(project.root, store.location[0], run_id)["freshness"] != "current":
        raise TaskHandoffError("The accepted run is stale or no longer authorizes this task.")
    frozen = task.package.frozen_inputs
    if (
        frozen is None
        or frozen.feature != feature
        or frozen.task_id != task_id
        or frozen.root != str(project.root)
        or frozen.registration_instance != project.registration_instance
    ):
        raise TaskHandoffError("The accepted package lacks this canonical task binding.")
    try:
        require_admissible_package(store, task.package)
    except PackageError as exc:
        raise TaskHandoffError(f"The accepted package is no longer current: {exc}") from exc
    offset = _checkbox_offset(before, task_id)
    return TaskCompletionHandoff(
        handoff_id=_handoff_id(path, expected_sha256, instance=project.registration_instance),
        run_id=run_id,
        package_id=task.package.package_id,
        package_sha256=task.package.digest,
        task_id=task_id,
        registration_instance=project.registration_instance,
        path=path,
        preimage_sha256=expected_sha256,
        postimage_sha256=_hash(_complete(before, offset)),
        byte_offset=offset,
        result_sha256=task.result_digest,
        evidence_ref=task.evidence_ref,
        review_ref=task.review_ref,
    )


def _check_completion_authority(
    project: _Project,
    store: LocalEventStore,
    accepted: TaskState,
    coordinator: Principal,
    head: int,
    *,
    scheduler: DurableScheduler | None,
    verification: AcceptanceProof | None,
) -> None:
    frozen, lease, review_ref = accepted.package.frozen_inputs, accepted.lease, accepted.review_ref
    assert frozen is not None and lease is not None and review_ref is not None
    try:
        event = _source_event(store, accepted, head)
    except VerificationError as exc:
        raise TaskHandoffError("The task has no durable accepted scheduler event.") from exc
    reviewer = Principal(
        actor_id=event.actor_id,
        tenant_id=project.scope.tenant_id,
        project_id=project.scope.project_id,
    )
    if reviewer in (lease.worker, coordinator):
        raise TaskHandoffError("The durable accepted event requires an independent reviewer.")
    if scheduler is not None and (
        scheduler._scope != project.scope
        or scheduler._store.location != store.location
        or scheduler._coordinator != coordinator
        or not scheduler._roster.has_role(reviewer, AuthorityRole.REVIEWER)
    ):
        raise TaskHandoffError("The reviewed event does not match the current project authority.")
    manifest, _, _ = registered_manifest(project.root)
    needs_verification = (
        manifest.quality is not None
        or frozen.risk == "high"
        or frozen.request.workspace is not None
        or accepted.repair_verification_ref is not None
        or _VERIFICATION_ID.fullmatch(review_ref) is not None
        or event.causation_id is not None
    )
    if needs_verification or verification is not None:
        if scheduler is None or verification is None:
            raise _VerificationRequired(
                "The accepted task requires its exact current verification proof."
            )
        if review_ref != verification.event_id or event.causation_id != verification.event_id:
            raise TaskHandoffError(
                "The accepted task requires its exact current verification proof."
            )
        try:
            require_current_acceptance(scheduler, accepted, reviewer, verification)
        except VerificationError as exc:
            raise TaskHandoffError(str(exc)) from exc


def publish_speckit_task_completion(
    scheduler: DurableScheduler,
    *,
    root: Path,
    authenticated: Principal,
    run_id: str,
    package_id: str,
    expected_sha256: str,
    verification: AcceptanceProof | None = None,
) -> TaskCompletionHandoff:
    """Use accepted evidence to publish one exact edit proposal per file preimage."""
    if authenticated != scheduler._coordinator or not scheduler._roster.has_role(
        authenticated, AuthorityRole.COORDINATOR
    ):
        raise TaskHandoffError("Only the authenticated coordinator can publish a handoff.")
    if not _DIGEST.fullmatch(expected_sha256) or not _DIGEST.fullmatch(run_id):
        raise TaskHandoffError("A run digest and exact task preimage are required.")
    project = _registered_project(root)
    store = scheduler._store
    scope = scheduler._scope
    if project.scope != scope:
        raise TaskHandoffError("The checkout and coordinator project scopes differ.")
    with _lock_project(project.root):
        if _registered_project(project.root) != project:
            raise TaskHandoffError("The project registration changed before publication.")
        for _ in range(4):
            head = store.head_sequence(scope)
            snapshot = _scheduler_snapshot(store, scope, head)
            task = snapshot.tasks.get(package_id)
            if snapshot.coordinator != authenticated or snapshot.limits != scheduler._limits:
                raise TaskHandoffError("The persisted coordinator or its limits changed.")
            handoff = _qualified_handoff(project, store, run_id, task, expected_sha256)
            assert task is not None
            _check_completion_authority(
                project,
                store,
                task,
                authenticated,
                head,
                scheduler=scheduler,
                verification=verification,
            )
            if _hash(_read_tasks(project.root, handoff.path)) != expected_sha256:
                raise TaskHandoffError("The canonical task preimage changed. Review a new handoff.")
            legacy_event = store.get_event(scope, _handoff_id(handoff.path, expected_sha256))
            if legacy_event is not None:
                legacy = _record(legacy_event)
                if legacy.registration_instance == project.registration_instance:
                    if legacy != handoff.model_copy(update={"handoff_id": legacy.handoff_id}):
                        raise TaskHandoffError(
                            "A competing handoff already covers this file preimage."
                        )
                    if legacy_event.actor_id != authenticated.actor_id:
                        raise TaskHandoffError("The recorded handoff has a different coordinator.")
                    if store.head_sequence(scope) != head:
                        continue
                    return legacy
            event = EventInput(
                event_id=handoff.handoff_id,
                actor_id=authenticated.actor_id,
                kind=_KIND,
                correlation_id=run_id,
                causation_id=run_id,
                payload=handoff.model_dump(mode="json"),
            )
            try:
                stored = store.append(scope, event, expected_sequence=head)
                if stored.sequence <= head and store.head_sequence(scope) != head:
                    continue
                return _record(stored)
            except ConcurrentWrite:
                continue
            except IdempotencyConflict:
                raise TaskHandoffError(
                    "A competing handoff already covers this file preimage."
                ) from None
    raise TaskHandoffError(
        "The coordinator journal changed. Inspect the current task before retrying."
    )


def inspect_speckit_task_completion(
    root: Path,
    directory: Path,
    handoff_id: str,
    *,
    scheduler: DurableScheduler | None = None,
    verification: AcceptanceProof | None = None,
) -> dict[str, object]:
    """Observe an owner-local handoff. Readiness is an observation of the exact preimage."""
    if not _HANDOFF_ID.fullmatch(handoff_id):
        raise TaskHandoffError("Select a valid canonical task handoff ID.")
    project = _registered_project(root)
    with _lock_project(project.root):
        if _registered_project(project.root) != project:
            raise TaskHandoffError("The task handoff was not found in this project.")
        return _inspect_current(
            project, directory, handoff_id, scheduler=scheduler, verification=verification
        )


def _inspect_current(
    project: _Project,
    directory: Path,
    handoff_id: str,
    *,
    scheduler: DurableScheduler | None,
    verification: AcceptanceProof | None,
) -> dict[str, object]:
    store = LocalEventStore(directory, create=False)
    event = store.get_event(project.scope, handoff_id)
    if event is None:
        raise TaskHandoffError("The task handoff was not found in this project.")
    handoff = _record(event)
    if handoff.registration_instance != project.registration_instance:
        raise TaskHandoffError("The task handoff was not found in this project.")
    state = "stale"
    observed = _observed_digest(project.root, handoff.path)
    reason = "source-unavailable" if observed is None else "source-changed"
    if observed == handoff.postimage_sha256:
        state = "postimage"
    elif observed == handoff.preimage_sha256:
        reason = "revalidation-failed"
        head = store.head_sequence(project.scope)
        snapshot = _scheduler_snapshot(store, project.scope, head)
        if snapshot.coordinator is not None and snapshot.coordinator.actor_id == event.actor_id:
            try:
                task = snapshot.tasks.get(handoff.package_id)
                current = _qualified_handoff(
                    project,
                    store,
                    handoff.run_id,
                    task,
                    handoff.preimage_sha256,
                )
                assert task is not None
                _check_completion_authority(
                    project,
                    store,
                    task,
                    snapshot.coordinator,
                    head,
                    scheduler=scheduler,
                    verification=verification,
                )
                final_digest = _observed_digest(project.root, handoff.path)
                if final_digest != handoff.preimage_sha256:
                    reason = "source-unavailable" if final_digest is None else "source-changed"
                confirmed = (
                    current.model_copy(update={"handoff_id": handoff.handoff_id}) == handoff
                    and final_digest == handoff.preimage_sha256
                    and store.head_sequence(project.scope) == head
                )
            except _VerificationRequired:
                reason = "verification-required"
            except (ValueError, OSError):
                pass
            else:
                if confirmed:
                    state = "ready"
    if _registered_project(project.root) != project:
        raise TaskHandoffError("The task handoff was not found in this project.")
    result: dict[str, object] = {"handoff": handoff.model_dump(mode="json"), "state": state}
    if state == "stale":
        result["reason"] = reason
    return result
