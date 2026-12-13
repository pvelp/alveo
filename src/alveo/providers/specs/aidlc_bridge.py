"""Bind AI-DLC stages to Spec Kit and reconcile read-only native evidence."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alveo.bootstrap.discovery import _directory, _read, _safe_relative
from alveo.bootstrap.project import registered_manifest, registration_status
from alveo.context.feature import FeatureBinding, _digest, bind_speckit_task
from alveo.domain.canonical import ArtifactRef
from alveo.orchestration.lifecycle import StageRoute, resolve_lifecycle
from alveo.orchestration.routing import WorkflowProfile
from alveo.orchestration.runs import _project
from alveo.security.authority import AuthorityRole, AuthorityRoster
from alveo.security.policy import Principal

_STAGE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,127}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_NATIVE_STATE_VERSION = "8"
_NATIVE_PHASE = re.compile(
    r"### (?:INITIALIZATION|IDEATION|INCEPTION|CONSTRUCTION|OPERATION) PHASE"
)
_NATIVE_UNIT = re.compile(r"Per unit: (?:\[unit-name\]|[a-z0-9][a-z0-9-]{0,127})")
_NATIVE_STAGE_ROW = re.compile(
    r"- \[(?P<state>.)\] (?P<stage>[a-z0-9][a-z0-9-]{0,127})"
    r"\s*—\s*(?P<action>EXECUTE|SKIP)(?: \((?P<reason>[^()]+)\))?\s*"
)
_NATIVE_STATES = {
    " ": "pending",
    "-": "active",
    "?": "awaiting-approval",
    "R": "revising",
    "x": "completed",
    "S": "skipped",
}


@dataclass(frozen=True, slots=True)
class AidlcSpecBinding:
    project: str
    registration: str
    feature: FeatureBinding
    task: str
    task_source: ArtifactRef
    upstream_revision: str
    depth: WorkflowProfile
    stages: tuple[StageRoute, ...]

    def _record(self) -> dict[str, object]:
        routes = []
        for stage in self.stages:
            tasks = [self.task] if self.task_source in stage.canonical_refs else []
            routes.append({**stage.to_dict(), "task_ids": tasks})
        return {
            "schema_version": 1,
            "project": self.project,
            "registration": self.registration,
            "feature": self.feature.feature,
            "feature_binding": self.feature.to_dict(),
            "task": {"id": self.task, "source": self.task_source.to_dict()},
            "canonical_provider": "spec-kit",
            "checkpoint_owner": "alveo",
            "upstream_revision": self.upstream_revision,
            "depth": self.depth,
            "stages": routes,
            "execution_available": False,
        }

    @property
    def digest(self) -> str:
        return _digest(self._record())

    def to_dict(self) -> dict[str, object]:
        record = self._record()
        return {**record, "binding_sha256": _digest(record)}


def bind_speckit_lifecycle(
    root: Path, feature: str, task: str, *, depth: WorkflowProfile = "standard"
) -> AidlcSpecBinding:
    """Create a preview using the registered provider and the same snapshot as run planning."""
    manifest, provider, registration = registered_manifest(root)
    if provider != "spec-kit" or manifest.workflow.default != "ai-dlc":
        raise ValueError("An owner-registered Spec Kit project using AI-DLC is required.")
    feature_binding, snapshot = bind_speckit_task(root, feature, task)
    if snapshot.context.missing_artifacts:
        raise ValueError("AI-DLC binding requires a complete Spec Kit feature.")
    lifecycle = resolve_lifecycle(
        manifest.project.kind,
        canonical_provider="spec-kit",
        configured="ai-dlc",
        context=snapshot.context,
        depth=depth,
    )
    task_source = next(ref for ref in snapshot.context.artifacts if ref.kind == "tasks")
    current = registration_status(root)
    if (
        lifecycle.upstream_revision is None
        or current.get("registration_sha256") != registration
        or not isinstance(instance := current.get("registration_instance"), str)
    ):
        raise ValueError("The AI-DLC project binding changed during inspection.")
    return AidlcSpecBinding(
        manifest.project.id,
        instance,
        feature_binding,
        snapshot.task.id,
        task_source,
        lifecycle.upstream_revision,
        depth,
        lifecycle.stages,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeStageEvidence:
    """Normalized references from an imported native stage, including its original status."""

    stage: str
    status: str
    skip_reason: str | None = None
    artifacts: tuple[ArtifactRef, ...] = ()
    check_sha256: str | None = None
    approval_sha256: str | None = None

    def __post_init__(self) -> None:
        if not _STAGE_ID.fullmatch(self.stage):
            raise ValueError("Invalid native AI-DLC stage identifier.")
        if any(
            digest is not None and not _SHA256.fullmatch(digest)
            for digest in (self.check_sha256, self.approval_sha256)
        ):
            raise ValueError("Invalid native AI-DLC stage evidence digest.")


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeHandoff:
    upstream_revision: str
    binding_sha256: str
    source_sha256: str
    owner: Literal["aidlc-native"]
    writable: bool
    stages: tuple[NativeStageEvidence, ...]
    unit: str | None = None


@dataclass(frozen=True, slots=True)
class HandoffPreview:
    issues: tuple[str, ...]
    authorizes_handoff: Literal[False] = False


def _stage_issues(
    expected: StageRoute, imported: NativeStageEvidence, verified: NativeStageEvidence | None
) -> list[str]:
    problems = []
    if imported.status not in {"completed", "skipped"}:
        problems.append("unsupported-status")
    elif (imported.status == "skipped") != (expected.skip_reason is not None):
        problems.append("status-mapping")
    if imported.skip_reason != expected.skip_reason:
        problems.append("skip-reason")
    if set(expected.canonical_refs) != set(imported.artifacts) or len(
        expected.canonical_refs
    ) != len(imported.artifacts):
        problems.append("canonical-refs")
    if verified is None or (
        verified.status != imported.status
        or verified.skip_reason != imported.skip_reason
        or set(verified.artifacts) != set(imported.artifacts)
        or len(verified.artifacts) != len(imported.artifacts)
        or verified.check_sha256 != imported.check_sha256
        or verified.approval_sha256 != imported.approval_sha256
    ):
        problems.append("unverified-stage")
    if expected.skip_reason is None and (
        imported.check_sha256 is None
        or verified is None
        or verified.check_sha256 != imported.check_sha256
    ):
        problems.append("unverified-check")
    if expected.approval_required and (
        imported.approval_sha256 is None
        or verified is None
        or verified.approval_sha256 != imported.approval_sha256
    ):
        problems.append("unverified-approval")
    return problems


def preview_handoff(
    binding: AidlcSpecBinding, exported: NativeHandoff, *, verified: NativeHandoff | None
) -> HandoffPreview:
    """Compare normalized native refs with current refs and independently verified receipts.

    The trusted caller supplies the verification result for the exact native export. A
    parity preview never records approvals or changes the checkpoint or artifact owner.
    """
    issues = []
    try:
        current = bind_speckit_lifecycle(
            binding.feature.cwd, binding.feature.feature, binding.task, depth=binding.depth
        )
    except (OSError, ValueError):
        issues.append("binding-unavailable")
    else:
        if current.digest != binding.digest:
            issues.append("stale-binding")
    if exported.writable or (verified is not None and verified.writable):
        issues.append("overlapping-writable-owner")
    if exported.owner != "aidlc-native" or (
        verified is not None and verified.owner != exported.owner
    ):
        issues.append("native-owner")
    if exported.upstream_revision != binding.upstream_revision:
        issues.append("upstream-revision")
    if exported.binding_sha256 != binding.digest and "stale-binding" not in issues:
        issues.append("stale-binding")
    if (
        verified is None
        or verified.source_sha256 != exported.source_sha256
        or not _SHA256.fullmatch(exported.source_sha256)
        or verified.binding_sha256 != binding.digest
        or verified.upstream_revision != binding.upstream_revision
        or verified.unit != exported.unit
    ):
        issues.append("unverified-source")
        verified = None

    required = {stage.id: stage for stage in binding.stages if stage.phase != "evolution"}
    imported = {stage.stage: stage for stage in exported.stages}
    reviewed = {stage.stage: stage for stage in verified.stages} if verified is not None else {}
    if len(imported) != len(exported.stages) or (
        verified is not None and len(reviewed) != len(verified.stages)
    ):
        issues.append("duplicate-stage")
    issues.extend(
        f"unmapped-stage:{stage}"
        for stage in sorted((imported.keys() | reviewed.keys()) - required.keys())
    )
    for key, stage in required.items():
        if key not in imported:
            issues.append(f"missing-stage:{key}")
            continue
        issues.extend(
            f"{issue}:{key}" for issue in _stage_issues(stage, imported[key], reviewed.get(key))
        )
    return HandoffPreview(tuple(issues))


def _native_section(text: str, heading: str) -> str:
    matches = list(re.finditer(rf"^## {heading}\r?\n(.*?)(?=^## |\Z)", text, re.M | re.S))
    if len(matches) != 1:
        raise ValueError("The native state has missing or repeated required sections.")
    return matches[0].group(1)


@dataclass(frozen=True, slots=True)
class _NativeRow:
    stage: str
    status: str
    phase: str
    action: str
    unit: str | None
    reason: str | None


@dataclass(frozen=True, slots=True)
class _NativeState:
    source: ArtifactRef
    status: str
    rows: tuple[_NativeRow, ...]
    units: tuple[str, ...]

    @property
    def writable(self) -> bool:
        return self.status == "Running"


def _read_native_state(root: Path, relative: str) -> _NativeState:
    path = _safe_relative(relative)
    if path.as_posix() != relative or path.name != "aidlc-state.md":
        raise ValueError("Select an exact project-relative aidlc-state.md file.")
    try:
        with _directory(None, root.parts[1:]) as root_fd:
            data = _read(root_fd, path, 1024 * 1024)
        text = data.decode("utf-8-sig")
    except (OSError, ValueError) as exc:
        raise ValueError("Unable to read the selected native state file safely.") from exc
    information = _native_section(text, "Project Information")
    versions = re.findall(r"^- \*\*State Version\*\*: ([0-9]+)\s*$", information, re.M)
    if versions != [_NATIVE_STATE_VERSION]:
        raise ValueError("The selected native AI-DLC state version is unsupported.")

    current = _native_section(text, "Current Status")
    statuses = re.findall(r"^- \*\*Status\*\*: (\w+)\s*$", current, re.M)
    if len(statuses) != 1 or statuses[0] not in {"Running", "Completed", "Archived"}:
        raise ValueError("The selected native workflow status is unsupported.")
    rows = []
    phase = ""
    units: list[str] = []
    current_unit = None
    seen: set[tuple[str | None, str]] = set()
    for line in _native_section(text, "Stage Progress").splitlines():
        if not line.strip() or (line.startswith("<!--") and line.endswith("-->")):
            continue
        if _NATIVE_PHASE.fullmatch(line):
            phase = line.split()[1].lower()
            current_unit = None
            continue
        if _NATIVE_UNIT.fullmatch(line):
            current_unit = line.removeprefix("Per unit: ")
            if current_unit in units:
                raise ValueError("The selected native state repeats a unit.")
            units.append(current_unit)
            continue
        row = _NATIVE_STAGE_ROW.fullmatch(line)
        if row is None or (row["action"] == "EXECUTE" and row["reason"]):
            raise ValueError("The selected native stage progress uses an unsupported format.")
        stage_status = _NATIVE_STATES.get(row["state"], "unsupported")
        key = (current_unit, row["stage"])
        if key in seen:
            raise ValueError("The selected native state repeats a stage.")
        seen.add(key)
        rows.append(
            _NativeRow(
                row["stage"],
                stage_status,
                phase,
                row["action"].lower(),
                current_unit,
                row["reason"],
            )
        )
    source = ArtifactRef("native-state", relative, hashlib.sha256(data).hexdigest())
    return _NativeState(source, statuses[0], tuple(rows), tuple(units))


def inspect_native_state(binding: AidlcSpecBinding, relative: str) -> dict[str, object]:
    """Read the status projection of the pinned AI-DLC state format without importing it."""
    state = _read_native_state(binding.feature.cwd, relative)
    global_rows = [row for row in state.rows if row.unit is None]
    stages = tuple(NativeStageEvidence(stage=row.stage, status=row.status) for row in global_rows)
    units: dict[str, dict[str, str]] = {unit: {} for unit in state.units}
    for row in state.rows:
        if row.unit is not None:
            units[row.unit][row.stage] = row.status
    exported = NativeHandoff(
        upstream_revision=binding.upstream_revision,
        binding_sha256=binding.digest,
        source_sha256=state.source.sha256,
        owner="aidlc-native",
        writable=state.writable,
        stages=stages,
    )
    report = preview_handoff(binding, exported, verified=None)
    return {
        "state": state.source.to_dict(),
        "stages": {stage.stage: stage.status for stage in stages},
        "planned_actions": {row.stage: row.action for row in global_rows},
        "unit_progress": list(units.values()),
        "unit_ids": state.units,
        "issues": (*report.issues, "unmapped-unit-progress") if units else report.issues,
        "authorizes_handoff": report.authorizes_handoff,
    }


def validate_native_workspace(
    binding: AidlcSpecBinding,
    relative: str,
    exported: NativeHandoff,
    *,
    verified: NativeHandoff | None,
    reviewer: Principal,
    roster: AuthorityRoster,
    receipts: tuple[ArtifactRef, ...],
) -> HandoffPreview:
    """Compare one unit's export with the actual workspace and trusted reviewer inputs.

    The coordinator supplies a separately authenticated reviewer, that reviewer's
    verified mapping and project-relative receipt pins. This read cannot issue grants.
    """
    state = _read_native_state(binding.feature.cwd, relative)
    scope = _project(binding.feature.cwd).scope
    issues = []
    if (roster.tenant_id, roster.project_id) != (
        scope.tenant_id,
        scope.project_id,
    ) or not roster.has_role(reviewer, AuthorityRole.REVIEWER):
        issues.append("independent-review-required")
        verified = None
    if state.source.sha256 != exported.source_sha256:
        issues.append("stale-native-state")
    if state.writable:
        issues.append("overlapping-writable-owner")
    if (
        not exported.unit
        or not _STAGE_ID.fullmatch(exported.unit)
        or state.units != (exported.unit,)
    ):
        issues.append("unmapped-unit-progress")
    stages = {s.id: s for s in binding.stages if s.phase != "evolution"}
    mapped = {s.stage: s for s in exported.stages}
    if tuple(row.stage for row in state.rows) != tuple(stages) or tuple(mapped) != tuple(stages):
        issues.append("native-stage-order")
    for row in state.rows:
        expected = stages.get(row.stage)
        if expected is None:
            issues.append(f"unmapped-stage:{row.stage}")
            continue
        if row.phase != expected.phase:
            issues.append(f"native-phase:{row.stage}")
        if row.unit != (exported.unit if expected.phase == "construction" else None):
            issues.append(f"native-unit:{row.stage}")
        if row.stage not in mapped or row.status != mapped[row.stage].status:
            issues.append(f"native-status:{row.stage}")
        if row.action != ("skip" if expected.skip_reason else "execute"):
            issues.append(f"native-action:{row.stage}")
        if row.reason and row.reason != expected.skip_reason:
            issues.append(f"native-skip-reason:{row.stage}")

    claims = [
        (kind, digest, stage.stage)
        for stage in exported.stages
        for kind, digest in (("approval", stage.approval_sha256), ("check", stage.check_sha256))
        if digest is not None
    ]
    if len({digest for _, digest, _ in claims}) != len(claims):
        issues.append("reused-receipt")
    required = {(kind, digest): stage_id for kind, digest, stage_id in claims}
    pins = {(ref.kind, ref.sha256): ref for ref in receipts}
    if len(receipts) != len(pins) or pins.keys() != required.keys():
        issues.append("receipt-inventory")
    with _directory(None, binding.feature.cwd.parts[1:]) as fd:
        for (kind, digest), stage_id in required.items():
            ref = pins.get((kind, digest))
            if ref is not None:
                try:
                    data = _read(fd, _safe_relative(ref.path), 1024 * 1024)
                except (OSError, ValueError):
                    pass
                else:
                    if data.strip() and hashlib.sha256(data).hexdigest() == digest:
                        continue
            issues.append(f"stale-receipt:{stage_id}:{kind}")
    issues.extend(preview_handoff(binding, exported, verified=verified).issues)
    return HandoffPreview(tuple(dict.fromkeys(issues)))
