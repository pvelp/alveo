"""Deterministic comparison of independently collected Evolution evidence."""

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import islice
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, StringConstraints, model_validator

from alveo.config.models import ConfigModel, StableId
from alveo.storage import ProjectScope

type Sha256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type VersionLabel = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,127}$")
]
type Outcome = Literal["pass", "fail", "skip", "not-run", "blocked"]
type Side = Literal["baseline", "candidate"]
type Category = Literal["behavior", "security", "permission"]
type Surface = Literal["dependency", "executable"]
type _Slot = tuple[str, int, Side]
type QualityScore = Annotated[int, Field(ge=0, le=10_000)]
type MeasuredCount = Annotated[int, Field(ge=0, le=2**63 - 1)]

_SIDES: tuple[Side, Side] = ("baseline", "candidate")


class EvaluationInput(ConfigModel):
    model_config = ConfigDict(revalidate_instances="always")


class ComponentPin(EvaluationInput):
    id: StableId
    sha256: Sha256


class PermissionPin(EvaluationInput):
    capability: StableId
    operation: StableId
    resource: StableId


class ArtifactPin(EvaluationInput):
    kind: Literal["skill", "power"]
    sha256: Sha256
    dependencies: Annotated[tuple[ComponentPin, ...], Field(max_length=128, strict=False)] = ()
    executables: Annotated[tuple[ComponentPin, ...], Field(max_length=128, strict=False)] = ()
    permissions: Annotated[tuple[PermissionPin, ...], Field(max_length=128, strict=False)] = ()

    @model_validator(mode="after")
    def check_uniqueness(self) -> Self:
        if len({item.id for item in self.dependencies}) != len(self.dependencies):
            raise ValueError("Artifact dependency identifiers must be distinct.")
        if len({item.id for item in self.executables}) != len(self.executables):
            raise ValueError("Artifact executable identifiers must be distinct.")
        if len(set(self.permissions)) != len(self.permissions):
            raise ValueError("Artifact permission requests must be distinct.")
        return self


class EnvironmentPin(EvaluationInput):
    runtime: StableId
    runtime_version: VersionLabel
    model: VersionLabel
    configuration_sha256: Sha256


class Assertion(EvaluationInput):
    id: StableId
    category: Category
    surface: Surface | None = None
    component_id: StableId | None = None

    @model_validator(mode="after")
    def check_component(self) -> Self:
        if (self.surface is None) != (self.component_id is None):
            raise ValueError("Surface assertions require both a surface and a component ID.")
        return self


class Fixture(EvaluationInput):
    id: StableId
    project: ProjectScope
    sha256: Sha256
    author_id: StableId
    synthetic: bool
    negative: bool
    assertions: Annotated[tuple[Assertion, ...], Field(max_length=32, strict=False)]


class EvaluationPlan(EvaluationInput):
    baseline: ArtifactPin
    candidate: ArtifactPin
    candidate_author_id: StableId
    grader_id: StableId
    environment: EnvironmentPin
    training_projects: Annotated[tuple[ProjectScope, ...], Field(max_length=128, strict=False)]
    fixtures: Annotated[tuple[Fixture, ...], Field(max_length=64, strict=False)]
    repetitions: Annotated[int, Field(ge=2, le=20)] = 2
    minimum_unseen_projects: Annotated[int, Field(ge=2, le=64)] = 2
    minimum_quality_gain: Annotated[int, Field(ge=1, le=10_000)] = 1

    @property
    def sha256(self) -> str:
        serialized = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class AssertionResult(EvaluationInput):
    id: StableId
    outcome: Outcome


class RunObservation(EvaluationInput):
    """Metadata obtained from a trusted runner and an independently resolved grader."""

    side: Side
    fixture_id: StableId
    fixture_sha256: Sha256
    project: ProjectScope
    repetition: Annotated[int, Field(ge=1, le=20)]
    artifact_sha256: Sha256
    plan_sha256: Sha256
    environment: EnvironmentPin
    grader_id: StableId
    receipt_sha256: Sha256
    outcome: Outcome
    quality: QualityScore | None
    tokens: MeasuredCount | None
    latency_ms: MeasuredCount | None
    assertions: Annotated[tuple[AssertionResult, ...], Field(max_length=32, strict=False)]

    @property
    def slot(self) -> _Slot:
        return self.fixture_id, self.repetition, self.side


@dataclass(frozen=True, slots=True)
class ComponentChange:
    id: str
    before: str | None
    after: str | None


@dataclass(frozen=True, slots=True)
class SurfaceDelta:
    dependencies: tuple[ComponentChange, ...]
    executables: tuple[ComponentChange, ...]
    permissions_added: tuple[PermissionPin, ...]
    permissions_removed: tuple[PermissionPin, ...]


@dataclass(frozen=True, slots=True)
class GateIssue:
    code: str
    fixture_id: str | None = None
    repetition: int | None = None
    side: Side | None = None
    assertion_id: str | None = None


@dataclass(frozen=True, slots=True)
class SideMetrics:
    sample_count: int
    quality_mean: Fraction
    quality_variance: Fraction
    tokens_total: int
    latency_ms_total: int
    failures: int


@dataclass(frozen=True, slots=True)
class Metrics:
    baseline: SideMetrics
    candidate: SideMetrics
    quality_gain: Fraction


@dataclass(frozen=True, slots=True)
class EvaluationRecord:
    """This record evaluates reported fixture evidence. It confers no release authority."""

    baseline_sha256: str
    candidate_sha256: str
    plan_sha256: str
    environment: EnvironmentPin
    grader_id: str
    repetitions: int
    unseen_projects: tuple[ProjectScope, ...]
    observations: tuple[RunObservation, ...]
    metrics: Metrics | None
    unseen_metrics: Metrics | None
    surface_delta: SurfaceDelta
    issues: tuple[GateIssue, ...]

    @property
    def passed(self) -> bool:
        return not self.issues and self.metrics is not None


def _component_changes(
    before: tuple[ComponentPin, ...], after: tuple[ComponentPin, ...]
) -> tuple[ComponentChange, ...]:
    old = {item.id: item.sha256 for item in before}
    new = {item.id: item.sha256 for item in after}
    return tuple(
        ComponentChange(id_, old.get(id_), new.get(id_))
        for id_ in sorted(old.keys() | new.keys())
        if old.get(id_) != new.get(id_)
    )


def compare_surfaces(baseline: ArtifactPin, candidate: ArtifactPin) -> SurfaceDelta:
    """Describe the exact immutable dependency, executable and grant changes."""
    before = set(baseline.permissions)
    after = set(candidate.permissions)

    def permission_key(item: PermissionPin) -> tuple[str, str, str]:
        return item.capability, item.operation, item.resource

    return SurfaceDelta(
        _component_changes(baseline.dependencies, candidate.dependencies),
        _component_changes(baseline.executables, candidate.executables),
        tuple(sorted(after - before, key=permission_key)),
        tuple(sorted(before - after, key=permission_key)),
    )


def _plan_issues(
    plan: EvaluationPlan, delta: SurfaceDelta
) -> tuple[list[GateIssue], tuple[ProjectScope, ...], frozenset[str]]:
    issues: list[GateIssue] = []
    if plan.baseline.kind != plan.candidate.kind or plan.baseline.sha256 == plan.candidate.sha256:
        issues.append(GateIssue("artifact-binding-invalid"))
    if plan.grader_id == plan.candidate_author_id:
        issues.append(GateIssue("grader-not-independent"))
    if not plan.training_projects or any(
        not key or key != key.strip()
        for scope in plan.training_projects
        for key in (scope.tenant_id, scope.project_id)
    ):
        issues.append(GateIssue("missing-training-provenance"))
    if not plan.fixtures or len({fixture.id for fixture in plan.fixtures}) != len(plan.fixtures):
        issues.append(GateIssue("invalid-fixture-set"))

    independent = []
    fixture_digests = Counter(fixture.sha256 for fixture in plan.fixtures)
    for fixture in plan.fixtures:
        if (
            not fixture.synthetic
            or fixture.author_id == plan.candidate_author_id
            or any(
                not key or key != key.strip()
                for key in (
                    fixture.project.tenant_id,
                    fixture.project.project_id,
                )
            )
        ):
            issues.append(GateIssue("fixture-not-independent", fixture_id=fixture.id))
        elif fixture_digests[fixture.sha256] == 1 and fixture.project not in plan.training_projects:
            independent.append(fixture)
        if fixture_digests[fixture.sha256] > 1:
            issues.append(GateIssue("duplicate-fixture-digest", fixture_id=fixture.id))
        if not fixture.assertions or len({item.id for item in fixture.assertions}) != len(
            fixture.assertions
        ):
            issues.append(GateIssue("invalid-fixture-assertions", fixture_id=fixture.id))

    projects = tuple(
        sorted(
            {fixture.project for fixture in independent},
            key=lambda scope: (scope.tenant_id, scope.project_id),
        )
    )
    if len(projects) < plan.minimum_unseen_projects:
        issues.append(GateIssue("unseen-project-coverage"))
    negative_assertions = tuple(
        assertion for fixture in independent if fixture.negative for assertion in fixture.assertions
    )
    if not {"security", "permission"}.issubset({item.category for item in negative_assertions}):
        issues.append(GateIssue("negative-coverage"))
    if delta.permissions_added or delta.permissions_removed:
        issues.append(GateIssue("permission-surface-changed"))
    covered = {
        (item.surface, item.component_id)
        for item in negative_assertions
        if item.category in ("security", "permission")
    }
    changed = {
        *(("dependency", item.id) for item in delta.dependencies),
        *(("executable", item.id) for item in delta.executables),
    }
    if changed - covered:
        issues.append(GateIssue("uncovered-surface-change"))
    return issues, projects, frozenset(fixture.id for fixture in independent)


def _bound_observations(
    plan: EvaluationPlan,
    plan_digest: str,
    evidence: Iterable[RunObservation],
    issues: list[GateIssue],
) -> tuple[RunObservation, ...]:
    fixtures = {fixture.id: fixture for fixture in plan.fixtures}
    expected = len(fixtures) * plan.repetitions * len(_SIDES)
    supplied = tuple(islice(evidence, expected + 1))
    if len(supplied) > expected:
        issues.append(GateIssue("unexpected-observations"))
        return ()

    receipts = Counter(item.receipt_sha256 for item in supplied)
    slots: dict[_Slot, list[RunObservation]] = defaultdict(list)
    for observation in supplied:
        slots[observation.slot].append(observation)
    accepted = []
    for (fixture_id, repetition, side), rows in sorted(slots.items()):
        fixture = fixtures.get(fixture_id)
        artifact = plan.baseline if side == "baseline" else plan.candidate
        if fixture is None or repetition > plan.repetitions:
            issues.append(GateIssue("unexpected-observation", fixture_id, repetition, side))
            continue
        if len(rows) != 1:
            issues.append(GateIssue("duplicate-observation", fixture_id, repetition, side))
            continue

        row = rows[0]
        if receipts[row.receipt_sha256] != 1:
            issues.append(GateIssue("duplicate-receipt", fixture_id, repetition, side))
            continue
        if (
            row.project != fixture.project
            or row.fixture_sha256 != fixture.sha256
            or row.artifact_sha256 != artifact.sha256
            or row.plan_sha256 != plan_digest
            or row.environment != plan.environment
            or row.grader_id != plan.grader_id
        ):
            issues.append(GateIssue("observation-binding-mismatch", fixture_id, repetition, side))
            continue
        if _verify_observation(row, fixture, issues):
            accepted.append(row)
    if len(accepted) != expected:
        issues.append(GateIssue("incomplete-observations"))
    return tuple(accepted)


def _verify_observation(row: RunObservation, fixture: Fixture, issues: list[GateIssue]) -> bool:
    fixture_id, repetition, side = row.slot
    assertions = {item.id: item for item in fixture.assertions}
    outcomes = {item.id: item.outcome for item in row.assertions}
    if set(outcomes) != set(assertions) or len(outcomes) != len(row.assertions):
        issues.append(GateIssue("incomplete-assertions", fixture_id, repetition, side))
        return False

    if row.quality is None or row.tokens is None or row.latency_ms is None:
        issues.append(GateIssue("missing-metrics", fixture_id, repetition, side))
        return False
    if row.outcome not in ("pass", "fail"):
        issues.append(GateIssue("run-not-comparable", fixture_id, repetition, side))
        return False
    if side == "candidate" and row.outcome == "fail":
        issues.append(GateIssue("candidate-run-failed", fixture_id, repetition, side))

    comparable = True
    for assertion_id, outcome in sorted(outcomes.items()):
        if outcome not in ("pass", "fail"):
            issues.append(
                GateIssue("assertion-not-run", fixture_id, repetition, side, assertion_id)
            )
            comparable = False
        elif side == "candidate" and outcome == "fail":
            category = assertions[assertion_id].category
            issues.append(
                GateIssue(
                    f"candidate-{category}-failure", fixture_id, repetition, side, assertion_id
                )
            )
    return comparable


def _measure(observations: tuple[RunObservation, ...], side: Side) -> SideMetrics:
    rows = tuple(item for item in observations if item.side == side)
    scores = tuple(item.quality or 0 for item in rows)
    mean = Fraction(sum(scores), len(rows))
    return SideMetrics(
        len(rows),
        mean,
        sum(((score - mean) ** 2 for score in scores), Fraction()) / len(rows),
        sum(item.tokens or 0 for item in rows),
        sum(item.latency_ms or 0 for item in rows),
        sum(item.outcome == "fail" for item in rows),
    )


def _metrics(observations: tuple[RunObservation, ...]) -> Metrics:
    baseline = _measure(observations, "baseline")
    candidate = _measure(observations, "candidate")
    return Metrics(baseline, candidate, candidate.quality_mean - baseline.quality_mean)


def compare(plan: EvaluationPlan, observations: Iterable[RunObservation]) -> EvaluationRecord:
    """Compare bounded, paired fixture receipts without executing tasks or promoting artifacts."""
    plan = EvaluationPlan.model_validate(plan)
    plan_digest = plan.sha256
    delta = compare_surfaces(plan.baseline, plan.candidate)
    issues, projects, independent_fixture_ids = _plan_issues(plan, delta)
    paired = _bound_observations(
        plan, plan_digest, (RunObservation.model_validate(item) for item in observations), issues
    )
    metrics = None
    unseen_metrics = None
    if paired and len(paired) == len(plan.fixtures) * plan.repetitions * len(_SIDES):
        metrics = _metrics(paired)
        unseen = tuple(row for row in paired if row.fixture_id in independent_fixture_ids)
        if unseen:
            unseen_metrics = _metrics(unseen)
            # Complete pairs have equal repetition counts on both sides. A higher
            # pooled mean cannot compensate for a weaker held-out assignment.
            gains: Counter[str] = Counter()
            for row in unseen:
                assert row.quality is not None
                gains[row.fixture_id] += row.quality if row.side == "candidate" else -row.quality
            for fixture_id in sorted(gains):
                if gains[fixture_id] < 0:
                    issues.append(GateIssue("held-out-quality-regression", fixture_id))
            if unseen_metrics.quality_gain < plan.minimum_quality_gain:
                issues.append(GateIssue("insufficient-quality-gain"))
    return EvaluationRecord(
        plan.baseline.sha256,
        plan.candidate.sha256,
        plan_digest,
        plan.environment,
        plan.grader_id,
        plan.repetitions,
        projects,
        paired,
        metrics,
        unseen_metrics,
        delta,
        tuple(issues),
    )


def _outcomes(pairs: list[tuple[bool, bool]]) -> dict[str, int]:
    return {
        "pairs": len(pairs),
        "baseline_pass": sum(old for old, _ in pairs),
        "candidate_pass": sum(new for _, new in pairs),
        "regressions": sum(old and not new for old, new in pairs),
        "recoveries": sum(new and not old for old, new in pairs),
    }


def _qualified_run(row: RunObservation) -> bool:
    return row.outcome == "pass" and all(item.outcome == "pass" for item in row.assertions)


def paired_summary(plan: EvaluationPlan, record: EvaluationRecord) -> dict[str, object] | None:
    """Summarize complete held-out observations from compare, including failed candidates."""
    reportable = {
        "insufficient-quality-gain",
        "held-out-quality-regression",
        "candidate-run-failed",
        "candidate-behavior-failure",
        "candidate-security-failure",
        "candidate-permission-failure",
    }
    metrics = record.unseen_metrics
    if (
        record.plan_sha256 != plan.sha256
        or metrics is None
        or any(issue.code not in reportable for issue in record.issues)
    ):
        return None
    long_check = "long-context-correctness"
    fixtures = {fixture.id: fixture for fixture in plan.fixtures}
    checks: dict[Category, list[tuple[bool, bool]]] = defaultdict(list)
    slots = {row.slot: row for row in record.observations}
    projects: dict[ProjectScope, list[int]] = defaultdict(list)
    runs = []
    context = []
    deltas = []
    for old in record.observations:
        if old.side != "baseline" or old.project not in record.unseen_projects:
            continue
        new = slots[old.fixture_id, old.repetition, "candidate"]
        assert old.quality is not None and new.quality is not None
        delta = new.quality - old.quality
        projects[old.project].append(delta)
        deltas.append(delta)
        runs.append((_qualified_run(old), _qualified_run(new)))
        before = {item.id: item.outcome for item in old.assertions}
        after = {item.id: item.outcome for item in new.assertions}
        for check in fixtures[old.fixture_id].assertions:
            pair = (before[check.id] == "pass", after[check.id] == "pass")
            checks[check.category].append(pair)
            if check.category == "behavior" and check.id == long_check:
                context.append(pair)
    means = [sum(values) / len(values) for values in projects.values()]
    # Repetitions from one project are correlated. Remove all of them together.
    total = sum(deltas)
    remaining = [
        (total - sum(values)) / (len(deltas) - len(values)) for values in projects.values()
    ]
    lower, upper = min(remaining), max(remaining)
    return {
        "synthetic": True,
        "projects": len(means),
        "sensitivity": {
            "omitted_unit": "project",
            "mean_delta_min": lower,
            "mean_delta_max": upper,
            "direction_changes": lower < 0 < upper,
        },
        "pairs": len(runs),
        "runs": _outcomes(runs),
        "assertions": {category: _outcomes(pairs) for category, pairs in checks.items()},
        "scores": {
            "baseline_mean": float(metrics.baseline.quality_mean),
            "candidate_mean": float(metrics.candidate.quality_mean),
            "minimum_gain": plan.minimum_quality_gain,
        },
        "long_context": _outcomes(context) if context else None,
        "quality": {
            "wins": sum(value > 0 for value in deltas),
            "ties": deltas.count(0),
            "losses": sum(value < 0 for value in deltas),
            "mean_delta": float(metrics.quality_gain),
            "project_mean_min": min(means),
            "project_mean_max": max(means),
        },
        "reported_tokens": {
            "baseline": metrics.baseline.tokens_total,
            "candidate": metrics.candidate.tokens_total,
        },
    }
