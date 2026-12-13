"""Freeze and re-observe input bindings for one trusted local work package."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import BeforeValidator, Field, StringConstraints, ValidationError, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import registered_manifest
from alveo.config.models import ConfigModel, _check_version
from alveo.context.registry import bind_registry
from alveo.orchestration.budget import BudgetLedger, BudgetLimits, DispatchBounds
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.scoped_sdd import select
from alveo.orchestration.workspace_scope import RepositoryPin, WorkspaceSpec, observe
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.registry.lifecycle import RegistryRunBinding
from alveo.storage import LocalEventStore, StorageError

if TYPE_CHECKING:
    from alveo.orchestration.runs import RunPlan
    from alveo.orchestration.scheduler import WorkPackage

type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Name = Annotated[str, StringConstraints(min_length=1, max_length=256)]
type _Path = Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class PackageError(ValueError):
    """The reviewed package inputs cannot be bound or verified."""


class PackageRequest(ConfigModel):
    """Explicit local sources and resource bounds selected for a canonical task."""

    workspace: WorkspaceSpec | None = Field(default=None, exclude_if=lambda v: v is None)
    policy_lock: _Path
    skill_lock: _Path
    contracts: Annotated[tuple[_Path, ...], Field(max_length=32)] = ()
    criteria: Annotated[tuple[_Path, ...], Field(min_length=1, max_length=16)]
    obligations: tuple[_Path, ...] = Field(default=(), max_length=32, exclude_if=lambda v: not v)
    unresolved: tuple[_Path, ...] = Field(default=(), max_length=32, exclude_if=lambda v: not v)
    resources: Annotated[tuple[_Name, ...], Field(max_length=64)]
    dependency_ids: Annotated[tuple[_Name, ...], Field(max_length=64)] = ()
    budget_units: Annotated[int, Field(gt=0)]
    timeout_seconds: Annotated[int, Field(gt=0, le=86_400)]
    dispatch_bounds: DispatchBounds

    @model_validator(mode="after")
    def check_paths(self) -> Self:
        paths = (
            self.policy_lock,
            self.skill_lock,
            *self.contracts,
            *self.criteria,
            *self.obligations,
            *self.unresolved,
        )
        if len(set(paths)) != len(paths):
            raise ValueError("Work package input paths must be distinct.")
        for path in paths:
            local_path(path, "work package input")
        return self


class InputRef(ConfigModel):
    role: _Name
    path: _Path
    sha256: _Digest


class FrozenPackageInputs(ConfigModel):
    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)] = 1
    root: _Path
    feature: _Path
    task_id: _Name
    task_sha256: _Digest
    risk: RiskLevel
    registration_sha256: _Digest
    registration_instance: _Name
    checkout_id: _Digest
    revision_state: Literal["git", "unborn", "unversioned"]
    base_revision: str | None
    provider_sha256: _Digest
    lifecycle_sha256: _Digest
    journal_id: _Digest
    request: PackageRequest
    grouped_tasks_sha256: _Digest | None = Field(default=None, exclude_if=lambda v: v is None)
    repositories: tuple[RepositoryPin, ...] = Field(default=(), exclude_if=lambda v: not v)
    refs: tuple[InputRef, ...]
    registry: RegistryRunBinding | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))

    def package_id(self, run_id: str) -> str:
        return f"frozen-package-{_digest([run_id, self.digest])}"


@dataclass(frozen=True, slots=True)
class PackageFreshness:
    status: Literal["current", "stale", "blocked", "legacy"]
    changed: tuple[str, ...] = ()
    current_digest: str | None = None
    reason: str = ""

    @property
    def observation_sha256(self) -> str:
        return _digest(asdict(self))


def _digest(data: object) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def freeze_inputs(run: RunPlan, request: PackageRequest) -> FrozenPackageInputs:
    manifest, _, digest = registered_manifest(run.project.root)
    if digest != run.project.registration_digest:
        raise PackageError("Project registration changed during package preparation.")
    request = PackageRequest.model_validate_json(request.model_dump_json())
    if manifest.dispatch_budget is not None:
        limits = BudgetLimits.model_validate(manifest.dispatch_budget.model_dump())
        attempt = BudgetLedger(limits=limits)
        attempt.check_bounds(request.dispatch_bounds, attempt.accounting())
    feature = run.feature_binding
    sources = (
        ("policy", request.policy_lock),
        ("skills", request.skill_lock),
        *(("contract", path) for path in sorted(request.contracts)),
        *(("criteria", path) for path in sorted(request.criteria)),
        *(("obligation", path) for path in sorted(request.obligations)),
        *(("unresolved", path) for path in sorted(request.unresolved)),
    )
    refs = [
        InputRef(role=ref.kind, path=ref.path, sha256=ref.sha256)
        for ref in run.artifacts
        if ref.kind != "tasks"
    ]
    with _directory(None, feature.cwd.parts[1:]) as fd:
        details = os.fstat(fd)
        if (details.st_dev, details.st_ino) != feature.checkout.identity:
            raise PackageError("The selected checkout changed while freezing the package.")
        local = LocalInspection(fd)
        for role, name in sources:
            try:
                content = local.data(local_path(name, "work package input"))
            except ValueError as exc:
                raise PackageError(f"Cannot safely read {role} input {name}.") from exc
            if content is None:
                raise PackageError(f"The required {role} input is missing: {name}.")
            refs.append(InputRef(role=role, path=name, sha256=hashlib.sha256(content).hexdigest()))
    repositories: tuple[RepositoryPin, ...] = ()
    grouped = None
    if request.workspace:
        assignment = request.workspace.implementation
        if assignment is not None:
            view = select(feature.cwd, run.feature, run.task_id, assignment)
            if view.tasks_sha256 != next(
                ref.sha256 for ref in run.artifacts if ref.kind == "tasks"
            ):
                raise PackageError("The task selection changed during review.")
            if assignment.mode != "task":
                grouped = view.tasks_sha256
        repositories, _ = observe(
            feature.cwd,
            request.workspace,
            run.journal[0],
            (run.feature, *(ref.path for ref in refs)),
        )
    return FrozenPackageInputs(
        grouped_tasks_sha256=grouped,
        repositories=repositories,
        root=str(feature.cwd),
        feature=run.feature,
        task_id=run.task_id,
        task_sha256=run.task_sha256,
        risk=run.risk,
        registration_sha256=run.project.registration_digest,
        registration_instance=run.project.registration_instance,
        checkout_id=_digest([str(feature.cwd), feature.checkout.identity]),
        revision_state=feature.checkout.revision_state,
        base_revision=feature.checkout.base_revision,
        provider_sha256=_digest(
            [feature.provider_version, feature.integration, feature.checkout.metadata_sha256]
        ),
        lifecycle_sha256=run.package_lifecycle_sha256,
        journal_id=_digest([str(run.journal[0]), *run.journal[1]]),
        request=request,
        refs=tuple(refs),
        registry=bind_registry(feature.cwd, run.project.registration_instance, run.journal),
    )


def check_work_package(package: WorkPackage, directory: Path) -> PackageFreshness:
    """Compare frozen data against fresh canonical and trusted local reads."""
    from alveo.orchestration.runs import _prepare_run

    try:
        package = type(package).model_validate_json(package.model_dump_json())
    except ValidationError:
        return PackageFreshness(
            "blocked", reason="The package metadata does not match its binding."
        )
    before = package.frozen_inputs
    if before is None:
        return PackageFreshness("legacy", reason="The package has no verified input snapshot.")
    try:
        run = _prepare_run(
            Path(before.root), before.feature, before.task_id, directory, risk=before.risk
        )
        after = freeze_inputs(run, before.request)
    except (OSError, ValueError) as exc:
        return PackageFreshness("blocked", reason=str(exc))
    if run.project.scope != package.scope or after.journal_id != before.journal_id:
        return PackageFreshness("blocked", reason="The package project or journal changed.")
    if after.digest == before.digest:
        return PackageFreshness("current", current_digest=after.digest)
    changed = [
        label
        for label, recorded, live in (
            ("task", before.task_sha256, after.task_sha256),
            ("repositories", before.repositories, after.repositories),
            ("scope", before.grouped_tasks_sha256, after.grouped_tasks_sha256),
            ("registry", before.registry, after.registry),
            (
                "registration",
                (before.registration_sha256, before.registration_instance),
                (after.registration_sha256, after.registration_instance),
            ),
            (
                "checkout",
                (before.checkout_id, before.base_revision, before.revision_state),
                (after.checkout_id, after.base_revision, after.revision_state),
            ),
            ("provider", before.provider_sha256, after.provider_sha256),
            ("lifecycle", before.lifecycle_sha256, after.lifecycle_sha256),
        )
        if recorded != live
    ]
    recorded_refs = {(ref.role, ref.path): ref.sha256 for ref in before.refs}
    live_refs = {(ref.role, ref.path): ref.sha256 for ref in after.refs}
    changed.extend(
        f"{role}:{path}"
        for role, path in sorted(recorded_refs.keys() | live_refs.keys())
        if recorded_refs.get((role, path)) != live_refs.get((role, path))
    )
    return PackageFreshness("stale", tuple(changed), after.digest)


def require_admissible_package(
    store: LocalEventStore, package: WorkPackage, *, legacy_authorized: bool = False
) -> None:
    """Require live run provenance and canonical inputs at a package authority boundary."""
    from alveo.orchestration.runs import RunPlanningError, require_package_run

    if package.frozen_inputs is None:
        if legacy_authorized and not package.package_id.startswith("frozen-package-"):
            return
        raise PackageError("An unsealed legacy package has no verified frozen input snapshot.")
    try:
        require_package_run(store, package)
    except (RunPlanningError, OSError, StorageError) as exc:
        raise PackageError(str(exc)) from exc
    observed = check_work_package(package, store.location[0])
    if observed.status != "current":
        detail = observed.reason or ", ".join(observed.changed)
        raise PackageError(f"Work package inputs are {observed.status}: {detail}")


def workspace_conflict(left: FrozenPackageInputs | None, right: FrozenPackageInputs | None) -> bool:
    """Compare the reviewed claims inside a single scheduler snapshot."""
    from alveo.orchestration.workspace_scope import _inside, _key

    if left is None or right is None:
        other_package = left or right
        return other_package is not None and other_package.request.workspace is not None
    a, b = left.request.workspace, right.request.workspace
    if a is None and b is None:
        return False
    if _key(left.feature) == _key(right.feature):
        x = a.implementation if a else None
        y = b.implementation if b else None
        if (x and x.mode == "feature") or (y and y.mode == "feature"):
            return True
        if set(x.tasks if x else (left.task_id,)).intersection(y.tasks if y else (right.task_id,)):
            return True
    first = a.files() if a else {}
    second = b.files() if b else {}
    for inputs, files in ((left, first), (right, second)):
        for ref in inputs.refs:
            files.setdefault(_key(ref.path), False)
    return any(
        (write or other_write) and (_inside(path, other) or _inside(other, path))
        for path, write in first.items()
        for other, other_write in second.items()
    )
