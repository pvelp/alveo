"""Prepare and durably record planned runs for canonical Spec Kit tasks."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from alveo.bootstrap.project import registration_status
from alveo.context.feature import FeatureBinding, bind_speckit_task
from alveo.orchestration.lifecycle import LifecycleId, ProjectKind, resolve_lifecycle
from alveo.orchestration.packages import PackageRequest, freeze_inputs
from alveo.orchestration.routing import ExecutionMode, RiskLevel, RouteRequest, route_work
from alveo.orchestration.scheduler import WorkPackage
from alveo.storage import (
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StorageLocation,
    StoredEvent,
    owner_storage_location,
)

if TYPE_CHECKING:
    from alveo.providers.specs.speckit import ArtifactRef

_DIGEST = re.compile(r"[a-f0-9]{64}")


class RunPlanningError(ValueError):
    """The task or its reviewed inputs cannot be used for a planned run."""


def _digest(data: object) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class _Project:
    root: Path
    id: str
    lifecycle: LifecycleId
    kind: ProjectKind
    team_mode: ExecutionMode
    requires_independent_review: bool
    registration_digest: str
    registration_instance: str

    @property
    def scope(self) -> ProjectScope:
        return ProjectScope(tenant_id="local", project_id=_digest([str(self.root), self.id]))


def _project(root: Path) -> _Project:
    registration = registration_status(root)
    if registration["status"] != "registered" or registration["provider"] != "spec-kit":
        raise RunPlanningError("Run planning requires a registered Spec Kit project.")
    return _Project(
        Path(str(registration["root"])),
        str(registration["project_id"]),
        cast(LifecycleId, registration["lifecycle"]),
        cast(ProjectKind, registration["project_kind"]),
        cast(ExecutionMode, registration["team_mode"]),
        registration["requires_independent_review"] is True,
        str(registration["registration_sha256"]),
        str(registration["registration_instance"]),
    )


@dataclass(frozen=True, slots=True)
class RunPlan:
    project: _Project
    journal: StorageLocation
    feature: str
    task_id: str
    story_id: str | None
    artifacts: tuple[ArtifactRef, ...]
    lifecycle_binding: dict[str, JsonValue]
    feature_binding: FeatureBinding
    risk: RiskLevel
    task_sha256: str
    package_lifecycle_sha256: str

    def payload(self) -> dict[str, JsonValue]:
        references: list[JsonValue] = [
            {"kind": ref.kind, "path": ref.path, "sha256": ref.sha256} for ref in self.artifacts
        ]
        return {
            "schema_version": 1,
            "project_id": self.project.id,
            "project_scope": self.project.scope.project_id,
            "journal_id": _journal_id(self.journal),
            "registration_sha256": self.project.registration_digest,
            "provider": "spec-kit",
            "lifecycle": self.project.lifecycle,
            "lifecycle_binding": self.lifecycle_binding.copy(),
            "feature_binding": {
                **self.feature_binding.to_dict(),
                "registration_instance": self.project.registration_instance,
            },
            "feature": self.feature,
            "task_id": self.task_id,
            "story_id": self.story_id,
            "package_context": {
                "task_sha256": self.task_sha256,
                "lifecycle_sha256": self.package_lifecycle_sha256,
            },
            "artifacts": references,
        }

    @property
    def digest(self) -> str:
        return _digest(self.payload())

    def to_dict(self) -> dict[str, JsonValue]:
        return {**self.payload(), "digest": self.digest, "state": "planned"}


def _journal_id(location: StorageLocation) -> str:
    path, (device, inode) = location
    return _digest([str(path), device, inode])


def plan_run(
    root: Path, feature: str, task_id: str, directory: Path, *, risk: RiskLevel = "standard"
) -> RunPlan:
    return _prepare_run(root, feature, task_id, directory, risk=risk)


def plan_work_package(
    root: Path,
    feature: str,
    task_id: str,
    directory: Path,
    request: PackageRequest,
    *,
    risk: RiskLevel = "standard",
) -> WorkPackage:
    """Prepare a task-scoped package and reviewed input digest for the local scheduler."""
    plan = _prepare_run(root, feature, task_id, directory, risk=risk)
    frozen = freeze_inputs(plan, request)
    return WorkPackage(
        scope=plan.project.scope,
        package_id=frozen.package_id(plan.digest),
        run_id=plan.digest,
        input_digest=frozen.digest,
        admission_digest=frozen.digest,
        resources=request.resources,
        dependency_ids=request.dependency_ids,
        budget_units=request.budget_units,
        dispatch_bounds=request.dispatch_bounds,
        frozen_inputs=frozen,
    )


def _prepare_run(
    root: Path, feature: str, task_id: str, directory: Path, *, risk: RiskLevel
) -> RunPlan:
    project = _project(root)
    feature_binding, snapshot = bind_speckit_task(project.root, feature, task_id)
    context = snapshot.context
    if context.feature is None or context.missing_artifacts:
        missing = ", ".join(context.missing_artifacts)
        raise RunPlanningError(f"Run planning requires a complete Spec Kit feature: {missing}")
    if snapshot.task.completed:
        raise RunPlanningError(f"Spec Kit task {snapshot.task.id} is already complete.")
    if _project(root) != project:
        raise RunPlanningError("Project registration changed during run planning.")
    route = route_work(
        RouteRequest(
            mode=project.team_mode,
            work="planned-work",
            risk=risk,
            requires_independent_review=project.requires_independent_review,
        )
    )
    lifecycle = resolve_lifecycle(
        project.kind,
        canonical_provider="spec-kit",
        configured=project.lifecycle,
        context=context,
        depth=route.profile,
    )
    lifecycle_binding: dict[str, JsonValue] = {
        "revision": 1,
        "checkpoint_owner": lifecycle.checkpoint_owner,
        "depth": lifecycle.depth,
        "risk": risk,
        "gates": [gate.value for gate in route.gates],
        "upstream_commit": lifecycle.upstream_revision,
        "route_sha256": _digest([stage.to_dict() for stage in lifecycle.stages]),
    }
    package_lifecycle_sha256 = _digest(
        {
            **lifecycle_binding,
            "route_sha256": _digest(
                [replace(stage, canonical_refs=()).to_dict() for stage in lifecycle.stages]
            ),
        }
    )
    return RunPlan(
        project,
        owner_storage_location(directory),
        context.feature,
        snapshot.task.id,
        snapshot.task.story_id,
        context.artifacts,
        lifecycle_binding,
        feature_binding,
        risk,
        _digest(asdict(snapshot.task)),
        package_lifecycle_sha256,
    )


def _cancel_id(run_id: str) -> str:
    return _digest(["run.cancelled", run_id])


def _receipt(store: LocalEventStore, event: StoredEvent) -> dict[str, JsonValue]:
    payload = json.loads(event.payload_json)
    if (
        event.kind != "run.planned"
        or event.correlation_id != event.event_id
        or not isinstance(payload, dict)
        or payload.get("journal_id") != _journal_id(store.location)
        or payload.get("project_scope") != event.scope.project_id
        or event.scope.tenant_id != "local"
        or event.event_id != _digest(payload)
    ):
        raise RunPlanningError("The stored run plan is invalid.")
    result: dict[str, JsonValue] = {
        **payload,
        "digest": event.event_id,
        "run_id": event.event_id,
        "state": "planned",
        "sequence": event.sequence,
        "created_at": event.created_at,
    }
    cancelled = store.get_event(event.scope, _cancel_id(event.event_id))
    if cancelled is not None:
        if (
            cancelled.kind != "run.cancelled"
            or cancelled.correlation_id != event.event_id
            or cancelled.causation_id != event.event_id
            or cancelled.sequence <= event.sequence
            or json.loads(cancelled.payload_json) != {"run_id": event.event_id}
        ):
            raise RunPlanningError("The stored run cancellation is invalid.")
        result.update(
            state="cancelled",
            cancelled_at=cancelled.created_at,
            cancellation_sequence=cancelled.sequence,
        )
    return result


def require_package_run(store: LocalEventStore, package: WorkPackage) -> None:
    """Verify exact live durable run linkage without re-reading canonical artifacts."""
    frozen = package.frozen_inputs
    if frozen is None or not _DIGEST.fullmatch(package.run_id):
        raise RunPlanningError("The work package lacks a verified durable run identity.")
    event = store.get_event(package.scope, package.run_id)
    if event is None:
        raise RunPlanningError("The work package has no matching durable run.")
    run = _receipt(store, event)
    if run["state"] == "cancelled":
        raise RunPlanningError("The work package's durable run was cancelled.")
    feature = run.get("feature_binding")
    lifecycle = run.get("lifecycle_binding")
    if (
        run.get("provider") != "spec-kit"
        or run.get("feature") != frozen.feature
        or run.get("task_id") != frozen.task_id
        or run.get("registration_sha256") != frozen.registration_sha256
        or run.get("journal_id") != frozen.journal_id
        or run.get("package_context")
        != {
            "task_sha256": frozen.task_sha256,
            "lifecycle_sha256": frozen.lifecycle_sha256,
        }
        or not isinstance(feature, dict)
        or feature.get("cwd") != frozen.root
        or feature.get("checkout_id") != frozen.checkout_id
        or feature.get("registration_instance") != frozen.registration_instance
        or feature.get("revision_state") != frozen.revision_state
        or feature.get("base_revision") != frozen.base_revision
        or _digest(
            [
                feature.get("provider_version"),
                feature.get("integration"),
                feature.get("provider_metadata_sha256"),
            ]
        )
        != frozen.provider_sha256
        or not isinstance(lifecycle, dict)
        or lifecycle.get("risk") != frozen.risk
    ):
        raise RunPlanningError("The durable run binding differs from the frozen package.")
    artifacts = run.get("artifacts")
    if not isinstance(artifacts, list) or any(not isinstance(ref, dict) for ref in artifacts):
        raise RunPlanningError("The durable run has invalid package artifact bindings.")
    recorded = [
        (ref.get("kind"), ref.get("path"), ref.get("sha256"))
        for ref in artifacts
        if isinstance(ref, dict) and ref.get("kind") != "tasks"
    ]
    refs = [
        (ref.role, ref.path, ref.sha256)
        for ref in frozen.refs
        if ref.role not in {"policy", "skills", "contract", "criteria"}
    ]
    if recorded != refs:
        raise RunPlanningError("The durable run artifacts differ from the frozen package.")


def enqueue_run(
    root: Path,
    feature: str,
    task_id: str,
    directory: Path,
    reviewed_digest: str,
    *,
    risk: RiskLevel = "standard",
    actor_id: str = "local-cli",
    expected_location: StorageLocation | None = None,
) -> dict[str, JsonValue]:
    plan = plan_run(root, feature, task_id, directory, risk=risk)
    if expected_location is not None and plan.journal != expected_location:
        raise RunPlanningError("The authorized run journal was replaced.")
    if not _DIGEST.fullmatch(reviewed_digest) or not hmac.compare_digest(
        reviewed_digest, plan.digest
    ):
        raise RunPlanningError("Approval does not match the current run plan.")
    store = LocalEventStore(directory, expected_location=plan.journal)
    return _receipt(
        store,
        _append_run_event(
            store,
            plan.project.scope,
            EventInput(
                event_id=plan.digest,
                actor_id=actor_id,
                kind="run.planned",
                correlation_id=plan.digest,
                payload=plan.payload(),
            ),
        ),
    )


def _append_run_event(
    store: LocalEventStore, scope: ProjectScope, event: EventInput
) -> StoredEvent:
    try:
        return store.append(scope, event)
    except IdempotencyConflict:
        stored = store.get_event(scope, event.event_id)
        if (
            stored is None
            or stored.kind != event.kind
            or stored.correlation_id != event.correlation_id
            or stored.causation_id != event.causation_id
            or _digest(json.loads(stored.payload_json)) != _digest(event.payload)
        ):
            raise
        # An authorized retry keeps the original actor and receipt.
        return stored


def _existing_plan(
    root: Path, directory: Path, run_id: str, *, location: StorageLocation | None = None
) -> tuple[LocalEventStore, StoredEvent]:
    if not _DIGEST.fullmatch(run_id):
        raise RunPlanningError("Run ID must be a SHA-256 digest.")
    project = _project(root)
    store = LocalEventStore(directory, create=False, expected_location=location)
    event = store.get_event(project.scope, run_id)
    if event is None:
        raise RunPlanningError("Run plan was not found in this project.")
    return store, event


def show_run(
    root: Path, directory: Path, run_id: str, *, location: StorageLocation | None = None
) -> dict[str, JsonValue]:
    return _receipt(*_existing_plan(root, directory, run_id, location=location))


def cancel_run(
    root: Path,
    directory: Path,
    run_id: str,
    *,
    actor_id: str = "local-cli",
    location: StorageLocation | None = None,
) -> dict[str, JsonValue]:
    """Cancel a planned run without applying any canonical or runtime effect."""
    store, planned = _existing_plan(root, directory, run_id, location=location)
    receipt = _receipt(store, planned)
    if receipt["state"] == "cancelled":
        return receipt
    _append_run_event(
        store,
        planned.scope,
        EventInput(
            event_id=_cancel_id(run_id),
            actor_id=actor_id,
            kind="run.cancelled",
            correlation_id=run_id,
            causation_id=run_id,
            payload={"run_id": run_id},
        ),
    )
    return _receipt(store, planned)


def read_run_events(
    root: Path,
    directory: Path,
    run_id: str,
    *,
    after_sequence: int = 0,
    limit: int = 100,
    location: StorageLocation | None = None,
) -> tuple[StoredEvent, ...]:
    """Read a bounded batch of known run transitions from the authorized journal."""
    store, planned = _existing_plan(root, directory, run_id, location=location)
    _receipt(store, planned)
    return store.read_events(
        planned.scope, after_sequence=after_sequence, limit=limit, correlation_id=run_id
    )


def check_run(root: Path, directory: Path, run_id: str) -> dict[str, JsonValue]:
    """Revalidate a stored plan against current canonical inputs."""
    store, event = _existing_plan(root, directory, run_id)
    stored = _receipt(store, event)
    if stored["state"] == "cancelled":
        return {"run_id": run_id, "freshness": "blocked", "reason": "The run was cancelled."}
    feature, task_id = stored.get("feature"), stored.get("task_id")
    if not isinstance(feature, str) or not isinstance(task_id, str):
        raise RunPlanningError("The stored run plan is invalid.")
    binding = stored.get("lifecycle_binding")
    risk = binding.get("risk") if isinstance(binding, dict) else "standard"
    if risk not in ("low", "standard", "high"):
        raise RunPlanningError("The stored run plan has an invalid risk classification.")
    try:
        current_payload = plan_run(
            root, feature, task_id, directory, risk=cast(RiskLevel, risk)
        ).payload()
    except (OSError, ValueError) as exc:
        return {"run_id": run_id, "freshness": "blocked", "reason": str(exc)}
    if _receipt(store, event)["state"] == "cancelled":
        return {"run_id": run_id, "freshness": "blocked", "reason": "The run was cancelled."}
    missing_bindings = tuple(
        name
        for name in ("lifecycle_binding", "feature_binding", "package_context")
        if name not in stored
    )
    current = _digest(current_payload)
    freshness = "current" if current == run_id else "stale"
    if missing_bindings:
        for name in missing_bindings:
            current_payload.pop(name)
        if _digest(current_payload) == run_id:
            freshness = "requires-review"
    result: dict[str, JsonValue] = {
        "run_id": run_id,
        "freshness": freshness,
        "current_digest": current,
    }
    if missing_bindings:
        result["legacy_plan"] = True
    return result
