"""Read-only recommendations from a compiled graph and explicitly reviewed observations."""

import hashlib
import heapq
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Annotated, Literal, Self
from unicodedata import normalize

from pydantic import Field, StringConstraints, field_serializer, field_validator, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import _lock_project, registration_status
from alveo.bootstrap.workspace import EmployeeBinding, EmployeeSelection, bind_employee
from alveo.config.loader import _json_mapping, _read_manifest, _reject_json_constant
from alveo.config.models import ConfigModel, LocalRoot, RuntimeId, StableId
from alveo.context.project import project_references
from alveo.domain.canonical import CanonicalManifest, ProviderId
from alveo.domain.roles import DefinitionRef, SchemaV1
from alveo.domain.runtime import CapabilityReport, ProfileBinding
from alveo.orchestration.workflow import (
    BranchStep,
    CapabilityRequest,
    CompiledWorkflow,
    Dependency,
    FanInStep,
    Outcome,
    StepDefinition,
    WorkStep,
)
from alveo.providers.runtimes.profiles import runtime_profiles
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.security.isolation import HostPlatform, RuntimeReceipt, _current

type Trigger = Literal[
    "attach",
    "planning",
    "graph-change",
    "backlog-change",
    "repeated-failure",
    "budget-change",
    "completion",
    "request",
]
type ProposalState = Literal[
    "recommendation", "sequential-only", "unchanged", "manual-request-required"
]
type Metric = Literal["cost_micros", "seconds", "tokens"]
type Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
type Slots = Annotated[int, Field(ge=0, le=64)]
type AttemptCount = Annotated[int, Field(ge=1, le=65535)]
type Identifiers = Annotated[tuple[StableId, ...], Field(max_length=128)]
type Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
_METRICS: tuple[Metric, ...] = ("cost_micros", "seconds", "tokens")
_CANONICAL_LINKS = ("constitution", "architecture", "adrs", "backlog", "instructions")


class AdvisorError(ValueError):
    """The supplied scoped advisor inputs cannot be compared."""


class EstimateRange(ConfigModel):
    lower: Count
    upper: Count

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.lower > self.upper:
            raise ValueError("An estimate lower bound must not exceed its upper bound.")
        return self


class Estimates(ConfigModel):
    """Supplied estimates. Seconds sum worker effort and do not predict elapsed time."""

    cost_micros: EstimateRange | None = None
    seconds: EstimateRange | None = None
    tokens: EstimateRange | None = None


type Complexity = Literal["simple", "standard", "complex"]
type ModelName = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}$")]


class ModelPreferences(ConfigModel):
    simple: ModelName | None = None
    standard: ModelName | None = None
    complex: ModelName | None = None


class VerifiedModel(ConfigModel):
    """One available setting with independently demonstrated work and skill coverage."""

    name: ModelName
    roles: Identifiers = ()
    skills: Annotated[tuple[DefinitionRef, ...], Field(max_length=128)] = ()


@dataclass(frozen=True, slots=True)
class ModelReceipt(RuntimeReceipt):
    """Coordinator-verified model inventory in preference order. Confers no execution grant."""

    models: tuple[VerifiedModel, ...]


@dataclass(frozen=True, slots=True)
class ModelSettings:
    """Trusted runtime observations supplied by the coordinator, never the input file."""

    report: CapabilityReport
    current: ProfileBinding
    preferences: ModelPreferences
    receipt: ModelReceipt | None = None

    def _available(self, runtime: RuntimeId) -> tuple[VerifiedModel, ...]:
        receipt = self.receipt
        if not isinstance(receipt, ModelReceipt) or self.report.provider != runtime:
            return ()
        probe = replace(
            receipt.probe,
            profile_id=self.report.profile_id,
            host=HostPlatform.current(),
            binding=self.current,
        )
        if (
            self.report.observation != self.current
            or not _current(receipt, probe)
            or "model-selection" not in receipt.capabilities
            or not any(
                profile.profile_id == probe.profile_id
                and profile.provider == runtime
                and profile.mode == self.report.mode != "external"
                and profile.candidate_version
                == self.report.candidate_version
                == self.current.version
                for profile in runtime_profiles()
            )
        ):
            return ()
        unsupported = {
            entry.capability for entry in self.report.evidence if entry.status == "unsupported"
        }
        if "model-selection" in unsupported:
            return ()
        return tuple(m for m in receipt.models if f"model:{m.name}" not in unsupported)

    def recommend(
        self,
        runtime: RuntimeId,
        complexity: Complexity | None,
        *,
        role: str | None = None,
        skills: tuple[DefinitionRef, ...] = (),
    ) -> str | None:
        """An explicit setting takes precedence. Never substitute for an unavailable choice."""
        choice = getattr(self.preferences, complexity) if complexity is not None else None
        for model in self._available(runtime):
            if choice is not None:
                if choice == model.name:
                    return model.name
            elif role in model.roles and set(skills).issubset(model.skills):
                return model.name
        return None


class ModelRoute(ConfigModel):
    """Exact setting under review. Dispatch still requires fresh host evidence and approval."""

    name: ModelName
    role: StableId
    runtime: RuntimeId
    skills: tuple[DefinitionRef, ...]
    evidence_sha256: Digest

    def matches(self, report: CapabilityReport, receipt: RuntimeReceipt | None) -> bool:
        if (
            not isinstance(receipt, ModelReceipt)
            or receipt.evidence_sha256 != self.evidence_sha256
            or report.mode != "headless"
            or report.observation is None
            or "--model" not in receipt.flags
        ):
            return False
        settings = ModelSettings(report, report.observation, ModelPreferences(), receipt)
        candidates = [m for m in settings._available(self.runtime) if m.name == self.name]
        return (
            len(candidates) == 1
            and self.role in candidates[0].roles
            and set(self.skills).issubset(candidates[0].skills)
        )


class StepObservation(ConfigModel):
    complexity: Complexity | None = Field(default=None, exclude_if=lambda value: value is None)
    step: StableId
    component: StableId
    owner: StableId
    runtime: RuntimeId | None = None
    parallel_candidate: bool = False
    write_paths: Annotated[tuple[LocalRoot, ...], Field(max_length=32)] | None = None
    contracts: Identifiers = ()
    migrations: Identifiers = ()
    test_dependencies: Identifiers = ()
    skills: Annotated[tuple[DefinitionRef, ...], Field(max_length=32)] = ()
    estimate: Estimates = Field(default_factory=Estimates)

    @field_validator("write_paths")
    @classmethod
    def check_paths(cls, paths: tuple[str, ...] | None) -> tuple[str, ...] | None:
        for path in paths or ():
            if (
                not path.isprintable()
                or path != path.strip()
                or any(
                    part.casefold() in {"", ".", "..", ".git", ".alveo", ".agentfactory"}
                    for part in path.split("/")
                )
            ):
                raise ValueError("Advisor write paths must be explicit project-relative paths.")
        return paths


class AdvisorCapacity(ConfigModel):
    max_parallel_agents: Slots
    max_total_agents: Slots
    active_agents: Slots
    used_agents: Slots | None = None
    remaining_cost_micros: Count | None = None
    remaining_seconds: Count | None = None
    remaining_tokens: Count | None = None
    remaining_calls: Count = Field(default=384, exclude_if=lambda value: value == 384)
    max_iterations: Annotated[int, Field(ge=0, le=6)] = Field(
        default=6, exclude_if=lambda value: value == 6
    )

    @model_validator(mode="after")
    def check_totals(self) -> Self:
        if self.max_parallel_agents > self.max_total_agents or (
            self.used_agents is not None and self.used_agents < self.active_agents
        ):
            raise ValueError("Advisor capacity limits contradict reported agent counts.")
        return self


class AdvisorPolicy(ConfigModel):
    role_models: dict[StableId, ModelName] = Field(
        default_factory=dict, max_length=128, exclude_if=lambda value: not value
    )
    coordination_seconds: Count = Field(default=0, exclude_if=lambda value: value == 0)
    mode: Literal["manual", "recommend", "automatic"] = "recommend"
    allowed_roles: Identifiers = ()
    allowed_components: Identifiers = ()
    allowed_permissions: Annotated[tuple[CapabilityRequest, ...], Field(max_length=128)] = ()
    component_owners: Annotated[dict[StableId, StableId], Field(max_length=128)] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )


class ContractPin(ConfigModel):
    id: StableId
    path: LocalRoot
    sha256: Digest

    @field_validator("path")
    @classmethod
    def require_project_contract_path(cls, value: str) -> str:
        path = local_path(value, "contract")
        if any(part.startswith(".") for part in path.parts):
            raise ValueError("Select an explicit project contract outside hidden directories.")
        return value


class ProjectSelection(ConfigModel):
    root: LocalRoot
    feature: LocalRoot | None = None
    contracts: Annotated[tuple[ContractPin, ...], Field(max_length=32)] = ()

    @field_validator("root")
    @classmethod
    def require_absolute_root(cls, value: str) -> str:
        path = PurePosixPath(value)
        if not path.is_absolute() or value.startswith("//") or ".." in path.parts:
            raise ValueError("Select an explicit absolute project root for the advisor.")
        return value

    @model_validator(mode="after")
    def distinct_contracts(self) -> Self:
        if len({item.id for item in self.contracts}) != len(self.contracts) or len(
            {normalize("NFC", item.path.casefold()) for item in self.contracts}
        ) != len(self.contracts):
            raise ValueError("Contract pins require distinct identities and paths.")
        return self


class ProposalReference(ConfigModel):
    kind: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    path: LocalRoot | None = None
    state: Literal["current", "missing", "unresolved"]
    sha256: Digest | None = None
    source: Literal["manifest", "provider", "fallback"]

    @model_validator(mode="after")
    def check_binding(self) -> Self:
        if (self.state == "current") != (self.sha256 is not None):
            raise ValueError("An exact artifact digest requires a current canonical reference.")
        if self.state != "unresolved" and self.path is None:
            raise ValueError("A resolved canonical reference requires an artifact path.")
        return self


class ProposalContract(ConfigModel):
    pin: ContractPin
    state: Literal["current", "missing", "stale", "unavailable"]
    observed_sha256: Digest | None


class ProposalScope(ConfigModel):
    project_id: StableId
    root: LocalRoot
    provider: ProviderId
    registration_sha256: Digest
    registration_instance: Digest
    feature: LocalRoot | None
    references: tuple[ProposalReference, ...]
    contracts: tuple[ProposalContract, ...] = ()


class AdvisorInputDigests(ConfigModel):
    graph: Digest
    work: Digest
    capacity: Digest
    policy: Digest
    canonical: Digest | None = Field(default=None, exclude_if=lambda value: value is None)


class AdvisorInputs(ConfigModel):
    schema_version: SchemaV1
    trigger: Trigger = "request"
    project: ProjectSelection | None = None
    steps: Annotated[tuple[StepObservation, ...], Field(max_length=128)] = ()
    outcomes: Annotated[dict[StableId, Outcome], Field(max_length=128)] = Field(
        default_factory=dict
    )
    failed_attempts: Annotated[dict[StableId, AttemptCount], Field(max_length=128)] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    active_steps: Identifiers = ()
    capacity: AdvisorCapacity
    policy: AdvisorPolicy
    runtimes: dict[RuntimeId, Literal["available", "unavailable", "unknown"]] = Field(
        default_factory=dict
    )
    available_skills: Annotated[tuple[DefinitionRef, ...], Field(max_length=128)] = ()
    previous: AdvisorInputDigests | None = None

    @model_validator(mode="after")
    def distinct_steps(self) -> Self:
        if len({step.step for step in self.steps}) != len(self.steps):
            raise ValueError("Advisor input has duplicate step observations.")
        if len(set(self.active_steps)) != len(self.active_steps):
            raise ValueError("Advisor input has duplicate active steps.")
        if set(self.active_steps).intersection(self.outcomes):
            raise ValueError("An active step cannot already have a terminal outcome.")
        return self


class ParallelBenefit(ConfigModel):
    steps: tuple[StableId, ...]
    serial_seconds: EstimateRange
    parallel_seconds: EstimateRange
    coordination_seconds: Count
    minimum_overlap_seconds: Count


class WorkerRecommendation(ConfigModel):
    step: StableId
    component: StableId
    owner: StableId
    role: StableId
    runtime: RuntimeId
    write_paths: tuple[LocalRoot, ...]
    dependencies: tuple[StableId, ...]
    permissions: tuple[CapabilityRequest, ...]
    estimate: Estimates
    required_outcomes: tuple[Dependency, ...] = ()
    skills: tuple[DefinitionRef, ...] = ()
    contracts: tuple[StableId, ...] = ()
    migrations: tuple[StableId, ...] = ()
    test_dependencies: tuple[StableId, ...] = ()
    work_kind: Literal["temporary-worker", "assigned-employee"] = "temporary-worker"
    assignment: EmployeeBinding | None = Field(default=None, exclude_if=lambda value: value is None)
    call_limit: Annotated[int, Field(ge=1, le=6)] = 1
    complexity: Complexity | None = Field(default=None, exclude_if=lambda value: value is None)
    model_route: ModelRoute | None = Field(default=None, exclude_if=lambda value: value is None)
    model_selection: Literal["unverified", "verified-setting"] = "unverified"
    recommended_model: ModelName | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    rationale: tuple[str, ...] = Field(
        default_factory=lambda fields: (
            "dependencies-ready",
            "reviewed-project-assignment"
            if fields.get("assignment")
            else "reviewed-independent-scope",
            "capacity-available",
        )
    )


class FailedAttempts(ConfigModel):
    step: StableId
    count: AttemptCount


class TeamProposal(ConfigModel):
    schema_version: SchemaV1 = 1
    trigger: Trigger
    state: ProposalState
    fingerprint: Digest
    inputs: AdvisorInputDigests
    scope: ProposalScope | None = None
    operational_inputs: Literal["operator-reported", "scheduler-and-operator"] = "operator-reported"
    changed_inputs: tuple[str, ...]
    workers: tuple[WorkerRecommendation, ...]
    parallel_benefit: ParallelBenefit | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    restrictions: Mapping[str, tuple[str, ...]]
    reported_failed_attempts: tuple[FailedAttempts, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    sequential_order: tuple[StableId, ...]
    sequential_estimate: Estimates
    sequential_requires_dependency_checks: Literal[True] = True
    recommended_estimate: Estimates
    critical_path: tuple[StableId, ...]
    critical_path_basis: Literal["dependency-count", "duration-upper-bound"]
    requires_approval: Literal[True] = True

    @field_validator("restrictions")
    @classmethod
    def freeze_restrictions(
        cls, value: Mapping[str, tuple[str, ...]]
    ) -> Mapping[str, tuple[str, ...]]:
        return MappingProxyType(dict(value))

    @field_serializer("restrictions")
    def serialize_restrictions(
        self, value: Mapping[str, tuple[str, ...]]
    ) -> dict[str, tuple[str, ...]]:
        return dict(value)


def load_advisor_inputs(path: Path) -> AdvisorInputs:
    """Read one bounded, duplicate-free JSON input from the operator's selected file."""
    try:
        text = _read_manifest(path).decode("utf-8-sig")
        json.loads(text, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant)
        return AdvisorInputs.model_validate_json(text)
    except (OSError, ValueError, RecursionError):
        raise AdvisorError("Cannot read valid bounded workflow advisor inputs.") from None


def _digest(data: object) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def _unordered(value: object) -> object:
    """Normalize collections used as sets in advisor inputs."""
    if isinstance(value, dict):
        return {key: _unordered(item) for key, item in value.items()}
    if isinstance(value, list):
        return sorted((_unordered(item) for item in value), key=_digest)
    return value


def _observe_scope(selection: ProjectSelection) -> ProposalScope:
    initial = registration_status(Path(selection.root))
    if initial.get("status") != "registered":
        raise AdvisorError("Scoped advisor evidence requires an owner-registered project.")
    root = Path(str(initial["root"]))
    with _lock_project(root):
        if registration_status(root) != initial:
            raise AdvisorError("The project registration changed during advisor observation.")
        context = project_references(root, selection.feature)
        contracts = _observe_contracts(root, selection.contracts)
        current = registration_status(root)
        if (
            current != initial
            or context.get("registration_sha256") != current["registration_sha256"]
        ):
            raise AdvisorError("The project registration changed during advisor observation.")
    canonical = CanonicalManifest.model_validate_json(json.dumps(context["canonical_contract"]))
    links = context["links"]
    if not isinstance(links, dict):
        raise AdvisorError("Canonical project references are unavailable.")
    references = {}
    for kind in _CANONICAL_LINKS:
        link = links.get(kind)
        if not isinstance(link, dict):
            raise AdvisorError("A canonical advisor reference is unavailable.")
        references[kind] = ProposalReference.model_validate(
            {
                "kind": kind,
                "path": link.get("path"),
                "state": link.get("state"),
                "sha256": link.get("sha256"),
                "source": link.get("source"),
            }
        )
    return ProposalScope(
        project_id=canonical.scope.project.project,
        root=canonical.scope.root,
        provider=canonical.provider.provider,
        registration_sha256=str(current["registration_sha256"]),
        registration_instance=str(current["registration_instance"]),
        feature=context["feature"] if isinstance(context["feature"], str) else None,
        contracts=contracts,
        references=(
            *references.values(),
            *(
                ProposalReference(
                    kind=item.kind,
                    path=item.path,
                    sha256=item.sha256,
                    state="current",
                    source="provider",
                )
                for item in canonical.artifacts
                if item.kind not in references or references[item.kind].path != item.path
            ),
        ),
    )


def _observe_contracts(root: Path, pins: tuple[ContractPin, ...]) -> tuple[ProposalContract, ...]:
    if not pins:
        return ()
    observed = []
    with _directory(None, root.parts[1:]) as fd:
        local = LocalInspection(fd)
        for pin in sorted(pins, key=lambda item: item.id):
            try:
                data = local.data(local_path(pin.path, "contract"))
            except ValueError:
                observed.append(
                    ProposalContract(pin=pin, state="unavailable", observed_sha256=None)
                )
                continue
            digest = hashlib.sha256(data).hexdigest() if data is not None else None
            observed.append(
                ProposalContract(
                    pin=pin,
                    state="missing"
                    if digest is None
                    else "current"
                    if digest == pin.sha256
                    else "stale",
                    observed_sha256=digest,
                )
            )
    return tuple(observed)


def _inputs_digest(
    graph: CompiledWorkflow, inputs: AdvisorInputs, scope: ProposalScope | None
) -> AdvisorInputDigests:
    work = inputs.model_dump(
        mode="json",
        include={
            "steps",
            "outcomes",
            "failed_attempts",
            "active_steps",
            "runtimes",
            "available_skills",
        },
    )
    return AdvisorInputDigests(
        graph=graph.source_digest,
        work=_digest(_unordered(work)),
        capacity=_digest(inputs.capacity.model_dump(mode="json")),
        policy=_digest(_unordered(inputs.policy.model_dump(mode="json"))),
        canonical=_digest(scope.model_dump(mode="json")) if scope is not None else None,
    )


def _order(dependencies: dict[str, dict[str, Outcome]]) -> tuple[str, ...]:
    sorter = TopologicalSorter(dependencies)
    try:
        sorter.prepare()
    except CycleError:
        raise AdvisorError("Workflow and test dependencies form a cycle.") from None
    ready = list(sorter.get_ready())
    heapq.heapify(ready)
    order = []
    while ready:
        name = heapq.heappop(ready)
        order.append(name)
        sorter.done(name)
        for item in sorter.get_ready():
            heapq.heappush(ready, item)
    return tuple(order)


def _validate_reported_progress(
    steps: dict[str, StepDefinition],
    observed: dict[str, StepObservation],
    dependencies: dict[str, dict[str, Outcome]],
    inputs: AdvisorInputs,
) -> None:
    active = set(inputs.active_steps)
    for name in sorted(active | inputs.outcomes.keys()):
        step = steps[name]
        outcome = inputs.outcomes.get(name)
        if outcome in {"matched", "unmatched"} and not isinstance(step, BranchStep):
            raise AdvisorError(f"Step {name} cannot supply a branch outcome.")
        if name not in active and outcome in {"not-run", "skipped", "blocked"}:
            continue
        if isinstance(step, FanInStep) and step.join == "any":
            extra = observed[name].test_dependencies if name in observed else ()
            ready = any(
                inputs.outcomes.get(edge.step) == edge.outcome for edge in step.depends_on
            ) and all(inputs.outcomes.get(parent) == "success" for parent in extra)
        else:
            ready = all(
                inputs.outcomes.get(parent) == required
                for parent, required in dependencies[name].items()
            )
        if not ready:
            raise AdvisorError(f"Reported progress for step {name} has an unmet prerequisite.")


def _sum_estimates(estimates: list[Estimates]) -> Estimates:
    totals: dict[str, EstimateRange] = {}
    for metric in _METRICS:
        values = [getattr(row, metric) for row in estimates]
        if estimates and all(value is not None for value in values):
            if sum(value.upper for value in values) <= 2**53 - 1:
                totals[metric] = EstimateRange(
                    lower=sum(value.lower for value in values),
                    upper=sum(value.upper for value in values),
                )
    return Estimates.model_validate(totals)


def _paths_overlap(first: str, second: str) -> bool:
    left = PurePosixPath(normalize("NFC", first.casefold()))
    right = PurePosixPath(normalize("NFC", second.casefold()))
    return left.is_relative_to(right) or right.is_relative_to(left)


def _conflict(left: StepObservation, right: StepObservation | None) -> bool:
    if right is None or left.write_paths is None or right.write_paths is None:
        return True
    return (
        any(_paths_overlap(a, b) for a in left.write_paths for b in right.write_paths)
        or bool(set(left.contracts).intersection(right.contracts))
        or bool(set(left.migrations).intersection(right.migrations))
    )


def _candidate_restrictions(
    step: WorkStep,
    item: StepObservation,
    dependencies: dict[str, Outcome],
    inputs: AdvisorInputs,
    scope: ProposalScope | None,
    component_owners: dict[str, set[str]],
    assignment: EmployeeBinding | None,
) -> list[str]:
    reasons = []
    if any(inputs.outcomes.get(name) != outcome for name, outcome in dependencies.items()):
        reasons.append("dependencies-pending")
    if assignment is not None:
        if step.target != assignment.role.id:
            reasons.append("employee-role-mismatch")
        if item.runtime != assignment.runtime:
            reasons.append("employee-runtime-mismatch")
    elif not item.parallel_candidate:
        reasons.append("parallel-scope-not-declared")
    if item.write_paths is None:
        reasons.append("write-scope-unknown")
    if (
        item.component not in inputs.policy.allowed_components
        or step.target not in inputs.policy.allowed_roles
    ):
        reasons.append("owner-policy-scope")
    expected_owner = inputs.policy.component_owners.get(item.component)
    if expected_owner is not None and expected_owner != item.owner:
        reasons.append("component-owner-mismatch")
    elif expected_owner is None and (
        scope is not None or len(component_owners[item.component]) > 1
    ):
        reasons.append("component-owner-unverified")
    if scope is not None:
        protected = (
            *(ref.path for ref in scope.references if ref.path is not None),
            *(contract.pin.path for contract in scope.contracts),
        )
        if any(_paths_overlap(path, ref) for path in item.write_paths or () for ref in protected):
            reasons.append("canonical-write-requires-coordinator")
        observed_contracts = {contract.pin.id: contract.state for contract in scope.contracts}
        for name in item.contracts:
            status = observed_contracts.get(name, "unverified")
            if status != "current":
                reasons.append(f"contract-evidence-{status}")
    if not set(step.permissions).issubset(inputs.policy.allowed_permissions):
        reasons.append("permissions-not-reviewed")
    status = inputs.runtimes.get(item.runtime, "unknown") if item.runtime is not None else "unknown"
    if status != "available":
        reasons.append("runtime-" + status)
    if not set(item.skills).issubset(inputs.available_skills):
        reasons.append("skills-missing")
    return reasons


def _critical_path(
    order: tuple[str, ...],
    dependencies: dict[str, dict[str, Outcome]],
    estimates: dict[str, Estimates],
) -> tuple[tuple[str, ...], dict[str, int], Literal["dependency-count", "duration-upper-bound"]]:
    timed = bool(estimates) and all(row.seconds is not None for row in estimates.values())
    weights = {
        key: (value.seconds.upper if value.seconds is not None else 0) if timed else 1
        for key, value in estimates.items()
    }
    routes: dict[str, tuple[int, tuple[str, ...]]] = {}
    successors: dict[str, list[str]] = {step: [] for step in order}
    for step in order:
        parents = [name for name in dependencies[step] if name in routes]
        parent_weight, route = min(
            (routes[name] for name in parents), key=lambda row: (-row[0], row[1]), default=(0, ())
        )
        routes[step] = (parent_weight + weights.get(step, 0), (*route, step))
        for name in parents:
            successors[name].append(step)
    rank: dict[str, int] = {}
    for step in reversed(order):
        rank[step] = weights.get(step, 0) + max(
            (rank[name] for name in successors[step]), default=0
        )
    longest = min(routes.values(), key=lambda row: (-row[0], -len(row[1]), row[1]), default=(0, ()))
    return longest[1], rank, "duration-upper-bound" if timed else "dependency-count"


def _benefit(workers: tuple[WorkerRecommendation, ...], overhead: int) -> ParallelBenefit | None:
    """Compare only this ready batch, excluding validators and downstream steps."""
    durations = [worker.estimate.seconds for worker in workers if worker.estimate.seconds]
    if len(durations) != len(workers) or len(workers) < 2:
        return None
    serial = _sum_estimates([worker.estimate for worker in workers]).seconds
    if serial is None:
        return None
    longest_low = max(item.lower for item in durations)
    longest_high = max(item.upper for item in durations)
    if longest_high + overhead > 2**53 - 1:
        return None
    return ParallelBenefit(
        steps=tuple(worker.step for worker in workers),
        serial_seconds=serial,
        parallel_seconds=EstimateRange(lower=longest_low + overhead, upper=longest_high + overhead),
        coordination_seconds=overhead,
        minimum_overlap_seconds=max(0, serial.lower - longest_low - overhead),
    )


def propose(
    graph: CompiledWorkflow,
    inputs: AdvisorInputs,
    *,
    employee: EmployeeSelection | None = None,
    model_settings: Mapping[RuntimeId, ModelSettings] | None = None,
) -> TeamProposal:
    """Compare ready scoped candidates and a sequential plan without granting execution."""
    inputs = AdvisorInputs.model_validate_json(inputs.model_dump_json())
    scope = _observe_scope(inputs.project) if inputs.project is not None else None
    steps = {step.id: step for step in graph.steps}
    observed = {item.step: item for item in inputs.steps}
    if not (
        set(observed)
        | set(inputs.outcomes)
        | set(inputs.active_steps)
        | set(inputs.failed_attempts)
    ).issubset(steps):
        raise AdvisorError("Advisor inputs name an unknown workflow step.")
    dependencies = {
        step.id: {dep.step: dep.outcome for dep in step.depends_on} for step in graph.steps
    }
    for name, row in observed.items():
        for dependency in row.test_dependencies:
            if (
                dependency not in steps
                or dependencies[name].get(dependency, "success") != "success"
            ):
                raise AdvisorError("An observed test dependency conflicts with the workflow graph.")
            dependencies[name][dependency] = "success"
    ordered = _order(dependencies)
    _validate_reported_progress(steps, observed, dependencies, inputs)
    order = tuple(name for name in ordered if name not in inputs.outcomes)
    estimates = {
        name: observed[name].estimate if name in observed else Estimates()
        for name in order
        if isinstance(steps[name], WorkStep)
    }
    pending = tuple(steps[name] for name in order)
    alternatives = any(isinstance(step, FanInStep) and step.join == "any" for step in pending)
    definite_route = not alternatives and all(
        outcome == "success" and inputs.outcomes.get(name, "success") == "success"
        for step in order
        for name, outcome in dependencies[step].items()
    )
    route, rank, basis = _critical_path(
        order,
        dependencies,
        estimates if definite_route else {name: Estimates() for name in estimates},
    )
    assignment = None
    if employee is not None:
        agents = [step for step in pending if isinstance(step, WorkStep) and step.type == "agent"]
        if (
            scope is None
            or len(agents) != 1
            or inputs.active_steps
            or inputs.capacity.active_agents
        ):
            raise AdvisorError(
                "Select a registered project with one pending agent step and no active work."
            )
        assignment = bind_employee(
            employee.store,
            employee.workspace,
            employee.employee,
            root=Path(scope.root),
            project_id=scope.project_id,
            registration_instance=scope.registration_instance,
            registration_sha256=scope.registration_sha256,
        )
        item = observed.get(agents[0].id)
        if item is not None:
            observed[item.step] = item.model_copy(
                update={
                    "runtime": item.runtime or assignment.runtime,
                    "skills": tuple(dict.fromkeys((*item.skills, *assignment.skills))),
                }
            )
    digests = _inputs_digest(graph, inputs, scope)
    if assignment is not None:
        digests = digests.model_copy(
            update={"canonical": _digest([digests.canonical, assignment.model_dump(mode="json")])}
        )
    workers, restrictions = _recommend(
        steps, observed, order, rank, dependencies, inputs, scope, assignment
    )
    recommendations = []
    verified = []
    for worker in workers:
        complexity = observed[worker.step].complexity
        settings = (model_settings or {}).get(worker.runtime)
        if inputs.policy.role_models:
            required_model = inputs.policy.role_models.get(worker.role)
            if not required_model or not settings or not isinstance(settings.receipt, ModelReceipt):
                raise AdvisorError("A verified model is required for every selected role.")
            preferred = getattr(settings.preferences, complexity) if complexity else None
            selected = ModelRoute(
                name=required_model,
                role=worker.role,
                runtime=worker.runtime,
                skills=worker.skills,
                evidence_sha256=settings.receipt.evidence_sha256,
            )
            if (
                settings.current != settings.report.observation
                or preferred not in (None, required_model)
                or not selected.matches(settings.report, settings.receipt)
            ):
                raise AdvisorError("The verified model differs from the required role setting.")
            verified.append((worker.step, required_model, selected.evidence_sha256))
            worker = worker.model_copy(
                update={
                    "complexity": complexity,
                    "model_selection": "verified-setting",
                    "model_route": selected,
                    "recommended_model": required_model,
                    "rationale": (*worker.rationale, "model-selection-required"),
                }
            )
        elif complexity is not None or settings is not None:
            model = None
            if settings is not None:
                model = settings.recommend(
                    worker.runtime, complexity, role=worker.role, skills=worker.skills
                )
                if model and settings.receipt:
                    verified.append((worker.step, model, settings.receipt.evidence_sha256))
            reason = "model-selection-verified" if model else "model-selection-unverified"
            worker = worker.model_copy(
                update={
                    "complexity": complexity,
                    "model_selection": "verified-setting" if model else "unverified",
                    "recommended_model": model,
                    "rationale": (*worker.rationale, reason),
                }
            )
        recommendations.append(worker)
    workers = tuple(recommendations)
    if verified:
        digests = digests.model_copy(update={"work": _digest([digests.work, verified])})
    changed = tuple(
        name
        for name in AdvisorInputDigests.model_fields
        if (getattr(digests, name) is not None or inputs.previous is not None)
        and (inputs.previous is None or getattr(digests, name) != getattr(inputs.previous, name))
    )
    benefit = None
    if workers and assignment is None:
        benefit = _benefit(workers, inputs.policy.coordination_seconds)
        if benefit is None or not benefit.minimum_overlap_seconds:
            reason = (
                "parallel-benefit-unknown" if benefit is None else "parallel-benefit-insufficient"
            )
            for worker in workers:
                restrictions[worker.step] = (reason,)
            workers = ()
    state: ProposalState = "recommendation" if workers else "sequential-only"
    if inputs.policy.mode == "manual" and inputs.trigger != "request":
        state = "manual-request-required"
    elif not changed and inputs.trigger != "request":
        state = "unchanged"
    if state != "recommendation":
        workers = ()
    return TeamProposal(
        trigger=inputs.trigger,
        state=state,
        fingerprint=_digest(digests.model_dump(mode="json")),
        inputs=digests,
        scope=scope,
        changed_inputs=changed,
        workers=workers,
        parallel_benefit=benefit if workers else None,
        restrictions=restrictions,
        reported_failed_attempts=tuple(
            FailedAttempts(step=name, count=count)
            for name, count in sorted(inputs.failed_attempts.items())
        ),
        sequential_order=order,
        sequential_estimate=_sum_estimates(list(estimates.values()))
        if definite_route
        else Estimates(),
        recommended_estimate=_sum_estimates([item.estimate for item in workers]),
        critical_path=route,
        critical_path_basis=basis,
    )


def _recommend(
    steps: dict[str, StepDefinition],
    observed: dict[str, StepObservation],
    order: tuple[str, ...],
    rank: dict[str, int],
    dependencies: dict[str, dict[str, Outcome]],
    inputs: AdvisorInputs,
    scope: ProposalScope | None,
    assignment: EmployeeBinding | None,
) -> tuple[tuple[WorkerRecommendation, ...], dict[str, tuple[str, ...]]]:
    capacity = inputs.capacity
    used = capacity.used_agents
    calls = capacity.remaining_calls
    slots = (
        min(capacity.max_parallel_agents - capacity.active_agents, capacity.max_total_agents - used)
        if used is not None
        else 0
    )
    remaining = {metric: getattr(capacity, f"remaining_{metric}") for metric in _METRICS}
    active = [observed.get(name) for name in inputs.active_steps]
    component_owners: dict[str, set[str]] = {}
    for row in observed.values():
        component_owners.setdefault(row.component, set()).add(row.owner)
    known_agents = sum(
        isinstance(steps[name], WorkStep) and steps[name].type == "agent"
        for name in inputs.active_steps
    )
    if known_agents > capacity.active_agents:
        raise AdvisorError("Reported capacity omits an active agent listed in the workflow.")
    if known_agents < capacity.active_agents:
        active.append(None)
    workers: list[WorkerRecommendation] = []
    restrictions: dict[str, tuple[str, ...]] = {}
    for name in sorted(order, key=lambda step: (-rank[step], step)):
        step = steps[name]
        if not isinstance(step, WorkStep) or step.type != "agent" or name in inputs.active_steps:
            continue
        item = observed.get(name)
        if item is None:
            restrictions[name] = ("step-observation-missing",)
            continue
        reasons = _candidate_restrictions(
            step, item, dependencies[name], inputs, scope, component_owners, assignment
        )
        attempts = 1 + step.retry.max_retries
        if attempts > capacity.max_iterations:
            reasons.append("iteration-limit")
        if attempts > calls:
            reasons.append("call-limit")
        bounds = {metric: getattr(item.estimate, metric) for metric in _METRICS}
        for metric, ceiling in remaining.items():
            bound = bounds[metric]
            if ceiling is not None:
                if bound is None:
                    reasons.append("budget-unknown")
                elif bound.upper > ceiling:
                    reasons.append("budget-capacity")
        if any(_conflict(item, other) for other in active):
            reasons.append("shared-write-or-contract")
        if used is None:
            reasons.append("total-agent-use-unknown")
        elif len(workers) >= slots:
            reasons.append("agent-capacity")
        if reasons:
            restrictions[name] = tuple(dict.fromkeys(reasons))
            continue
        assert item.runtime is not None and item.write_paths is not None
        workers.append(
            WorkerRecommendation(
                step=name,
                assignment=assignment,
                work_kind="assigned-employee" if assignment else "temporary-worker",
                call_limit=attempts,
                component=item.component,
                owner=item.owner,
                role=step.target,
                runtime=item.runtime,
                write_paths=item.write_paths,
                dependencies=tuple(sorted(dependencies[name])),
                required_outcomes=tuple(
                    Dependency(step=key, outcome=value)
                    for key, value in sorted(dependencies[name].items())
                ),
                permissions=step.permissions,
                estimate=item.estimate,
                skills=item.skills,
                contracts=item.contracts,
                migrations=item.migrations,
                test_dependencies=item.test_dependencies,
            )
        )
        calls -= attempts
        active.append(item)
        for metric, ceiling in remaining.items():
            if ceiling is not None:
                remaining[metric] = ceiling - bounds[metric].upper
    if assignment is None and len(workers) + capacity.active_agents < 2:
        return (), restrictions
    return tuple(workers), restrictions
