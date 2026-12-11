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
from alveo.config.models import ConfigModel, _check_version
from alveo.orchestration.budget import DispatchBounds
from alveo.orchestration.routing import RiskLevel
from alveo.providers.specs._inspection import LocalInspection, local_path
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

    policy_lock: _Path
    skill_lock: _Path
    contracts: Annotated[tuple[_Path, ...], Field(max_length=32)] = ()
    criteria: Annotated[tuple[_Path, ...], Field(min_length=1, max_length=16)]
    resources: Annotated[tuple[_Name, ...], Field(max_length=64)]
    dependency_ids: Annotated[tuple[_Name, ...], Field(max_length=64)] = ()
    budget_units: Annotated[int, Field(gt=0)]
    timeout_seconds: Annotated[int, Field(gt=0, le=86_400)]
    dispatch_bounds: DispatchBounds

    @model_validator(mode="after")
    def check_paths(self) -> Self:
        paths = (self.policy_lock, self.skill_lock, *self.contracts, *self.criteria)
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
    refs: tuple[InputRef, ...]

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
    request = PackageRequest.model_validate_json(request.model_dump_json())
    feature = run.feature_binding
    sources = (
        ("policy", request.policy_lock),
        ("skills", request.skill_lock),
        *(("contract", path) for path in sorted(request.contracts)),
        *(("criteria", path) for path in sorted(request.criteria)),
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
    return FrozenPackageInputs(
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
