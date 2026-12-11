"""Owner-local, immutable recovery packets for a scoped run checkpoint."""

import hashlib
import hmac
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Annotated, Literal, cast
from uuid import uuid4

from pydantic import Field, StringConstraints, ValidationError, field_validator

from alveo.bootstrap.discovery import _directory, _read
from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel, LocalRoot
from alveo.domain.roles import SchemaV1
from alveo.orchestration.runs import _cancel_id, _digest, _journal_id, _Project, _project
from alveo.orchestration.scheduler import TaskPhase, _Projection, _Record
from alveo.providers.specs._inspection import local_path
from alveo.security.audit import AuditError, verify_effect_audit
from alveo.storage import (
    _EVENT_COLUMNS,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
    _EventRow,
    _require_fixed_sqlite,
    _require_schema,
    _schema_header,
    _stored_event,
    owner_storage_location,
)
from alveo.storage._atomic import rename_no_replace

_DATABASE = "snapshot.sqlite3"
_MANIFEST = "manifest.json"
_ARTIFACTS = "artifacts"
_DATABASE_LIMIT = 64 * 1024 * 1024
_ARTIFACT_LIMIT = 1024 * 1024
_GENERATION_LIMIT = 16 * 1024 * 1024
_MANIFEST_LIMIT = 256 * 1024
_EVENT_LIMIT = 25_000
_ARTIFACT_COUNT = 128
type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class RecoveryError(ValueError):
    """The selected checkpoint cannot be verified or safely published."""


class ArtifactGeneration(ConfigModel):
    path: LocalRoot
    sha256: Digest
    size: Annotated[int, Field(ge=0, le=_ARTIFACT_LIMIT)]

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        local_path(value, "recovery artifact")
        return value


class RecoveredTask(ConfigModel):
    package_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    package_sha256: Digest
    generation: Annotated[int, Field(ge=0)]
    revision: Annotated[int, Field(gt=0)]
    phase: TaskPhase
    holds_resources: bool
    open_budget_reservation: bool


class RecoveryCheckpoint(ConfigModel):
    run_id: Digest
    journal_sha256: Digest
    owner: Literal["alveo"] = "alveo"
    run_state: Literal["planned", "cancelled"]
    head_sequence: Annotated[int, Field(gt=0)]
    tasks: tuple[RecoveredTask, ...]
    effect_transitions_in_project: Annotated[int, Field(ge=0)]


class RecoveryManifest(ConfigModel):
    schema_version: SchemaV1 = 1
    scope: ProjectScope
    registration_sha256: Digest
    registration_instance: Digest
    snapshot_sha256: Digest
    artifacts: Annotated[
        tuple[ArtifactGeneration, ...], Field(min_length=1, max_length=_ARTIFACT_COUNT)
    ]
    checkpoint: RecoveryCheckpoint

    @property
    def digest(self) -> str:
        return _sha(_manifest_bytes(self))


class RestoreReport(ConfigModel):
    manifest_sha256: Digest
    checkpoint: RecoveryCheckpoint
    changed_artifacts: tuple[LocalRoot, ...]
    blockers: tuple[str, ...]
    admission_available: Literal[False] = False


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest_bytes(manifest: RecoveryManifest) -> bytes:
    return json.dumps(
        manifest.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()


def _sync_directory(path: Path) -> None:
    with _directory(None, path.parts[1:]) as folder:
        os.fsync(folder)


def _write(path: Path, data: bytes) -> None:
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def _publish(destination: Path) -> Iterator[Path]:
    """Publish a complete new packet without replacing any preexisting pathname."""
    if not destination.name or destination.name in {".", ".."} or ".." in destination.parts:
        raise RecoveryError("Select an explicit new private recovery destination.")
    parent, identity = owner_storage_location(destination.parent)
    with _directory(None, parent.parts[1:]) as parent_fd:
        details = os.fstat(parent_fd)
        if (details.st_dev, details.st_ino) != identity:
            raise RecoveryError("The recovery destination changed.")
        try:
            os.stat(destination.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise RecoveryError("The recovery destination already exists.")
        with TemporaryDirectory(prefix=".recovery-", dir=parent) as temporary:
            stage = Path(temporary)
            original = stage.lstat()
            yield stage
            active = os.stat(stage.name, dir_fd=parent_fd, follow_symlinks=False)
            if (
                not os.path.samestat(original, active)
                or owner_storage_location(parent)[1] != identity
            ):
                raise RecoveryError("The recovery directory changed before publication.")
            _sync_directory(stage)
            rename_no_replace(parent_fd, stage.name, parent_fd, destination.name)
            os.fsync(parent_fd)


def _read_row(row: StoredEvent, *, kind: str) -> dict[str, object]:
    if row.kind != kind or row.schema_version != 1:
        raise RecoveryError("The snapshot has an invalid checkpoint event.")
    try:
        record = json.loads(row.payload_json)
    except (ValueError, RecursionError):
        raise RecoveryError("The snapshot has an invalid checkpoint event.") from None
    if not isinstance(record, dict):
        raise RecoveryError("The snapshot has an invalid checkpoint event.")
    return record


def _snapshot_state(
    path: Path, project: _Project, run_id: str, source_journal: str
) -> tuple[RecoveryCheckpoint, dict[str, str]]:
    """Project the exact selected run through a single read-only SQLite snapshot."""
    _require_fixed_sqlite()
    keys = (project.scope.tenant_id, project.scope.project_id)
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as database:
            database.execute("PRAGMA trusted_schema = OFF")
            _require_schema(_schema_header(database))
            if database.execute(
                "SELECT name, type FROM sqlite_schema WHERE type != 'index'"
            ).fetchall() != [("execution_event", "table")]:
                raise RecoveryError("The snapshot includes data outside the event-store schema.")
            if database.execute("PRAGMA integrity_check(1)").fetchone() != ("ok",):
                raise RecoveryError("SQLite snapshot integrity verification failed.")
            rows = database.execute(
                "SELECT tenant_id, project_id, count(*), max(sequence) FROM execution_event "
                "GROUP BY tenant_id, project_id LIMIT 2"
            ).fetchall()
            if len(rows) != 1 or tuple(rows[0][:2]) != keys:
                raise RecoveryError("Recovery requires a snapshot with one single project scope.")
            count, head = rows[0][2:]
            if not 1 <= count <= _EVENT_LIMIT or head != count:
                raise RecoveryError("The scoped event history is incomplete or exceeds the limit.")
            runs = database.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event WHERE tenant_id=? AND project_id=? "
                "AND correlation_id=? AND kind='run.planned' LIMIT 2",
                (*keys, run_id),
            ).fetchall()
            if len(runs) != 1 or runs[0][0] != run_id or runs[0][1] > head:
                raise RecoveryError("The snapshot lacks one exact scoped run checkpoint.")
            planned = _stored_event(project.scope, cast(_EventRow, runs[0]))
            plan = _read_row(planned, kind="run.planned")
            lifecycle, feature = plan.get("lifecycle_binding"), plan.get("feature_binding")
            if (
                not isinstance(lifecycle, dict)
                or lifecycle.get("checkpoint_owner") != "alveo"
                or lifecycle.get("revision") != 1
            ):
                raise RecoveryError("The snapshot has no qualified single ALVEO checkpoint owner.")
            if (
                _digest(plan) != run_id
                or type(plan.get("schema_version")) is not int
                or plan.get("schema_version") != 1
                or plan.get("journal_id") != source_journal
                or plan.get("project_scope") != project.scope.project_id
                or plan.get("registration_sha256") != project.registration_digest
                or plan.get("provider") != "spec-kit"
                or not isinstance(feature, dict)
                or feature.get("cwd") != str(project.root)
                or feature.get("registration_instance") != project.registration_instance
            ):
                raise RecoveryError(
                    "The run checkpoint belongs to a different registration or journal."
                )
            # A SQLite backup copies the entire scope. Reject durable traces
            # of previous registration instances even when the target is current.
            for row in database.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event WHERE tenant_id=? AND project_id=? "
                "AND kind='run.planned' AND event_id != ?",
                (*keys, run_id),
            ):
                event = _stored_event(project.scope, cast(_EventRow, row))
                other = _read_row(event, kind="run.planned")
                binding = other.get("feature_binding")
                if (
                    not isinstance(binding, dict)
                    or binding.get("registration_instance") != project.registration_instance
                    or binding.get("cwd") != str(project.root)
                    or other.get("registration_sha256") != project.registration_digest
                    or other.get("project_scope") != project.scope.project_id
                    or other.get("journal_id") != source_journal
                    or _digest(other) != event.event_id
                    or event.correlation_id != event.event_id
                ):
                    raise RecoveryError(
                        "A run in the snapshot is from another project registration "
                        "or lacks an exact registration binding."
                    )
            cancelled_row = database.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event "
                "WHERE tenant_id=? AND project_id=? AND event_id=?",
                (*keys, _cancel_id(run_id)),
            ).fetchone()
            cancellation = (
                _stored_event(project.scope, cast(_EventRow, cancelled_row))
                if cancelled_row is not None
                else None
            )
            if cancellation is not None and (
                _read_row(cancellation, kind="run.cancelled") != {"run_id": run_id}
                or cancellation.correlation_id != run_id
                or cancellation.causation_id != run_id
                or cancellation.sequence <= planned.sequence
            ):
                raise RecoveryError("The snapshot has an invalid run cancellation.")
            projection = _Projection()
            for row in database.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event WHERE tenant_id=? AND project_id=? "
                "AND correlation_id='scheduler-v1' ORDER BY sequence",
                keys,
            ):
                event = _stored_event(project.scope, cast(_EventRow, row))
                if event.kind != "scheduler.task-state" or event.schema_version != 1:
                    raise RecoveryError("The snapshot has an invalid scheduler event.")
                record = _Record.model_validate_json(event.payload_json)
                frozen = record.state.package.frozen_inputs
                if (
                    frozen is not None
                    and frozen.registration_instance != project.registration_instance
                ):
                    raise RecoveryError(
                        "A work package in the snapshot is from another project registration."
                    )
                projection.apply(record, project.scope, event.sequence)
            effects = database.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event WHERE tenant_id=? AND project_id=? "
                "AND kind IN ('effect.dispatch-claimed', 'effect.dispatch-unknown', "
                "'effect.not-applied', 'effect.consumed')",
                keys,
            )
            effect_count = 0
            for row in effects:
                verify_effect_audit(_stored_event(project.scope, cast(_EventRow, row)))
                effect_count += 1
    except (AuditError, sqlite3.Error, ValidationError) as exc:
        raise RecoveryError("The SQLite recovery snapshot cannot be validated.") from exc

    references: dict[str, str] = {}
    artifacts = plan.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise RecoveryError("The run checkpoint lacks its canonical artifact generation.")
    for ref in artifacts:
        if not isinstance(ref, dict):
            raise RecoveryError("The run has an invalid artifact generation.")
        _add_reference(references, ref.get("path"), ref.get("sha256"))
    tasks = []
    for state in sorted(projection.tasks.values(), key=lambda item: item.package.package_id):
        package = state.package
        if package.run_id != run_id:
            continue
        frozen = package.frozen_inputs
        bound_context = plan.get("package_context")
        if (
            frozen is None
            or frozen.root != str(project.root)
            or frozen.registration_instance != project.registration_instance
            or frozen.registration_sha256 != project.registration_digest
            or frozen.journal_id != source_journal
            or frozen.feature != plan.get("feature")
            or frozen.task_id != plan.get("task_id")
            or bound_context
            != {
                "task_sha256": frozen.task_sha256,
                "lifecycle_sha256": frozen.lifecycle_sha256,
            }
            or frozen.checkout_id != feature.get("checkout_id")
            or frozen.revision_state != feature.get("revision_state")
            or frozen.base_revision != feature.get("base_revision")
        ):
            raise RecoveryError("A package lacks the exact frozen run checkpoint binding.")
        for ref in frozen.refs:
            _add_reference(references, ref.path, ref.sha256)
        tasks.append(
            RecoveredTask(
                package_id=package.package_id,
                package_sha256=package.digest,
                generation=state.generation,
                revision=state.revision,
                phase=state.phase,
                holds_resources=state.holds_resources,
                open_budget_reservation=(
                    state.dispatch_reservation is not None
                    and state.dispatch_reservation.usage is None
                ),
            )
        )
    return RecoveryCheckpoint(
        run_id=run_id,
        journal_sha256=source_journal,
        head_sequence=head,
        run_state="cancelled" if cancellation is not None else "planned",
        tasks=tuple(tasks),
        effect_transitions_in_project=effect_count,
    ), references


def _add_reference(references: dict[str, str], path: object, digest: object) -> None:
    if (
        not isinstance(path, str)
        or not isinstance(digest, str)
        or len(digest) != 64
        or any(char not in "0123456789abcdef" for char in digest)
    ):
        raise RecoveryError("The run has an invalid artifact generation.")
    local_path(path, "recovery artifact")
    if references.setdefault(path, digest) != digest or len(references) > _ARTIFACT_COUNT:
        raise RecoveryError("The run requires conflicting or excessive artifact generations.")


def _freeze_artifacts(
    root: Path, stage: Path, references: dict[str, str]
) -> tuple[ArtifactGeneration, ...]:
    output = stage / _ARTIFACTS
    output.mkdir(mode=0o700)
    artifacts = []
    retained: set[str] = set()
    remaining = _GENERATION_LIMIT
    with _directory(None, root.parts[1:]) as project:
        for path, digest in sorted(references.items()):
            try:
                content = _read(
                    project, local_path(path, "artifact"), min(remaining, _ARTIFACT_LIMIT)
                )
            except (OSError, ValueError):
                raise RecoveryError(
                    "The reviewed artifact generation cannot be read safely."
                ) from None
            if _sha(content) != digest:
                raise RecoveryError("The reviewed artifact generation has changed.")
            remaining -= len(content)
            if digest not in retained:
                _write(output / digest, content)
                retained.add(digest)
            artifacts.append(ArtifactGeneration(path=path, sha256=digest, size=len(content)))
    _sync_directory(output)
    return tuple(artifacts)


def backup_run(root: Path, directory: Path, run_id: str, destination: Path) -> RecoveryManifest:
    """Capture the private project journal and exact bytes referenced by one run.

    The SQLite image includes other rows in the same project scope. Run plans
    and frozen work packages must agree with the current registration.
    """
    project = _project(root)
    store = LocalEventStore(directory, create=False)
    filename = f".recovery-{uuid4().hex}.sqlite3"
    with _lock_project(project.root), _publish(destination) as stage:
        if _project(project.root) != project:
            raise RecoveryError("The project registration changed before backup.")
        source = store.backup(filename)
        original = source.lstat()
        try:
            with _directory(None, source.parent.parts[1:]) as source_dir:
                snapshot = _read(source_dir, PurePosixPath(filename), _DATABASE_LIMIT)
        finally:
            try:
                current = source.lstat()
            except FileNotFoundError:
                pass
            else:
                if os.path.samestat(original, current):
                    source.unlink(missing_ok=True)
        _write(stage / _DATABASE, snapshot)
        checkpoint, references = _snapshot_state(
            stage / _DATABASE, project, run_id, _journal_id(store.location)
        )
        artifacts = _freeze_artifacts(project.root, stage, references)
        manifest = RecoveryManifest(
            scope=project.scope,
            registration_sha256=project.registration_digest,
            registration_instance=project.registration_instance,
            snapshot_sha256=_sha(snapshot),
            artifacts=artifacts,
            checkpoint=checkpoint,
        )
        encoded = _manifest_bytes(manifest)
        if len(encoded) > _MANIFEST_LIMIT:
            raise RecoveryError("The recovery manifest exceeds the size limit.")
        _write(stage / _MANIFEST, encoded)
        if _project(project.root) != project:
            raise RecoveryError("The project registration changed during backup.")
    return manifest


def _read_packet(
    backup: Path, stage: Path, project: _Project, reviewed_digest: str
) -> RecoveryManifest:
    source, identity = owner_storage_location(backup)
    with _directory(None, source.parts[1:]) as folder:
        stat = os.fstat(folder)
        if (stat.st_dev, stat.st_ino) != identity:
            raise RecoveryError("The owner recovery packet changed.")
        raw_manifest = _read(folder, PurePosixPath(_MANIFEST), _MANIFEST_LIMIT)
        if not reviewed_digest.isascii() or not hmac.compare_digest(
            _sha(raw_manifest), reviewed_digest
        ):
            raise RecoveryError("The recovery manifest differs from the reviewed digest.")
        try:
            manifest = RecoveryManifest.model_validate_json(raw_manifest)
        except ValidationError:
            raise RecoveryError("The recovery manifest is invalid.") from None
        if raw_manifest != _manifest_bytes(manifest):
            raise RecoveryError("The recovery manifest is not canonical.")
        if (
            manifest.scope != project.scope
            or manifest.registration_sha256 != project.registration_digest
            or manifest.registration_instance != project.registration_instance
        ):
            raise RecoveryError("The recovery packet belongs to a different project registration.")
        snapshot = _read(folder, PurePosixPath(_DATABASE), _DATABASE_LIMIT)
        if _sha(snapshot) != manifest.snapshot_sha256:
            raise RecoveryError("The recovery snapshot differs from its reviewed digest.")
        _write(stage / _DATABASE, snapshot)
        checkpoint, references = _snapshot_state(
            stage / _DATABASE,
            project,
            manifest.checkpoint.run_id,
            manifest.checkpoint.journal_sha256,
        )
        expected = tuple((path, digest) for path, digest in sorted(references.items()))
        if (
            manifest.checkpoint != checkpoint
            or tuple((ref.path, ref.sha256) for ref in manifest.artifacts) != expected
        ):
            raise RecoveryError(
                "The backup manifest does not describe the verified checkpoint and generation."
            )
        if sum(item.size for item in manifest.artifacts) > _GENERATION_LIMIT:
            raise RecoveryError("The backup artifact generation exceeds its limit.")
        output = stage / _ARTIFACTS
        output.mkdir(mode=0o700)
        copied: dict[str, int] = {}
        for ref in manifest.artifacts:
            if ref.sha256 not in copied:
                data = _read(folder, PurePosixPath(_ARTIFACTS) / ref.sha256, _ARTIFACT_LIMIT)
                if _sha(data) != ref.sha256:
                    raise RecoveryError("A backup artifact differs from its reviewed digest.")
                _write(output / ref.sha256, data)
                copied[ref.sha256] = len(data)
            if copied[ref.sha256] != ref.size:
                raise RecoveryError("A backup artifact differs from its reviewed size.")
        _sync_directory(output)
        _write(stage / _MANIFEST, raw_manifest)
    return manifest


def _current_drift(root: Path, artifacts: tuple[ArtifactGeneration, ...]) -> tuple[str, ...]:
    changed = []
    with _directory(None, root.parts[1:]) as folder:
        for ref in artifacts:
            try:
                data = _read(folder, local_path(ref.path, "artifact"), _ARTIFACT_LIMIT)
            except (OSError, ValueError):
                changed.append(ref.path)
            else:
                if _sha(data) != ref.sha256:
                    changed.append(ref.path)
    return tuple(changed)


def restore_run(
    root: Path, backup: Path, destination: Path, *, reviewed_digest: str
) -> RestoreReport:
    """Reconstruct a verified archive. No restored journal is armed for new work."""
    project = _project(root)
    with _lock_project(project.root), _publish(destination) as stage:
        if _project(project.root) != project:
            raise RecoveryError("The project registration changed before restore.")
        manifest = _read_packet(backup, stage, project, reviewed_digest)
        changed = _current_drift(project.root, manifest.artifacts)
        blockers = [
            "restored-journal-unbound",
            "live-grants-revalidation-required",
            "receiver-reconciliation-required",
            "exclusive-live-checkpoint-owner-unverified",
            "live-budget-revalidation-required",
        ]
        if changed:
            blockers.append("current-artifact-generation-changed")
        if any(task.holds_resources for task in manifest.checkpoint.tasks):
            blockers.append("held-lease-at-snapshot")
        if any(task.open_budget_reservation for task in manifest.checkpoint.tasks):
            blockers.append("open-budget-at-snapshot")
        result = RestoreReport(
            manifest_sha256=manifest.digest,
            checkpoint=manifest.checkpoint,
            changed_artifacts=changed,
            blockers=tuple(blockers),
        )
        if _project(project.root) != project:
            raise RecoveryError("The project registration changed during restore.")
    return result
