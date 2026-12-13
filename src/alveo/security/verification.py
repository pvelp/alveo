"""Owner-local acceptance evidence from a current package and qualified observations."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import _lock_project, registered_manifest, registration_status
from alveo.config.models import ConfigModel, LocalRoot, StableId
from alveo.domain.roles import SchemaV1
from alveo.orchestration.budget import BudgetError
from alveo.orchestration.integration import (
    IntegrationChecks,
    IntegrationReport,
    WorkerResult,
    assess_integration,
)
from alveo.orchestration.packages import PackageError, require_admissible_package
from alveo.orchestration.scheduler import (
    DurableScheduler,
    SchedulerError,
    TaskPhase,
    TaskState,
    _check_clock,
    _project,
    _Projection,
    _Record,
)
from alveo.providers.specs._inspection import LocalInspection, local_path
from alveo.security.approvals import (
    ApprovalError,
    EffectAuthority,
    EffectIntent,
    _require_current_effect,
)
from alveo.security.authority import AuthorityRole, authorize_action
from alveo.security.gates import GateCheck, _checked_requirements, waiver_satisfies_gate
from alveo.security.policy import (
    Action,
    Disposition,
    GateKind,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
)

_ACCEPT = Action(capability="verification", operation="accept")
_REVIEW = Action(capability="verification", operation="review")
_ACCOUNT = "owner-local"
_KIND = "verification.assessed"
_RECEIPT_ID = re.compile(r"verification-[a-f0-9]{64}")
_RETRIES = 4
type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type Reference = Annotated[str, StringConstraints(min_length=1, max_length=256)]
type Outcome = Literal["pass", "fail", "skip", "not-run", "blocked"]
type EvidenceOrigin = Literal["local-deterministic", "independent-review", "live", "reported"]
type Method = Literal["review", "sha256", "live", "reported"]
_OUTCOME = TypeAdapter(Outcome)


class VerificationError(ValueError):
    """The scoped verification request or receipt cannot be trusted."""


class ArtifactPin(ConfigModel):
    path: LocalRoot
    sha256: Digest

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        path = local_path(value, "verification artifact")
        if any(part.startswith(".") for part in path.parts):
            raise ValueError("Verification artifacts must not come from hidden project paths.")
        return value


class VerificationTarget(ConfigModel):
    package_id: Reference
    package_sha256: Digest
    task_revision: Annotated[int, Field(gt=0)]
    admission_sha256: Digest
    result: ArtifactPin


class CheckProfile(ConfigModel):
    id: StableId
    method: Method
    artifact: ArtifactPin | None = None

    @model_validator(mode="after")
    def check_artifact(self) -> Self:
        if (self.method == "sha256") != (self.artifact is not None):
            raise ValueError("Only a local SHA-256 check requires an artifact pin.")
        return self


class AcceptanceProfile(ConfigModel):
    """Exact scope reviewed in trusted policy. A method never runs supplied code."""

    schema_version: SchemaV1 = 1
    target: VerificationTarget
    checks: Annotated[tuple[CheckProfile, ...], Field(min_length=1, max_length=32)]

    @model_validator(mode="after")
    def check_inventory(self) -> Self:
        if len({item.id for item in self.checks}) != len(self.checks):
            raise ValueError("Verification check IDs must be distinct.")
        if sum(item.method == "review" for item in self.checks) != 1:
            raise ValueError("Acceptance requires one independent review check.")
        return self

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))

    def intent(
        self, release: Principal, scope: ProjectScope, *, policy_revision: str
    ) -> EffectIntent:
        """Construct the exact policy address of verification, without granting an effect."""
        resource = Resource(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            object_id=self.target.package_id,
            version=self.digest,
            audience="internal",
        )
        return EffectIntent(
            scope=PolicyScope(release, resource, _ACCEPT),
            effect_key=f"verification-intent-{self.digest}",
            target_account=_ACCOUNT,
            payload_digest=self.target.result.sha256,
            preview_digest=self.digest,
            context_revision=self.target.admission_sha256,
            policy_revision=policy_revision,
        )


class EvidenceClaim(ConfigModel):
    """Source-bound metadata supplied by an operator, including unqualified live claims."""

    check_id: StableId
    profile_sha256: Digest
    origin: Literal["live", "reported"]
    outcome: Outcome
    artifact: ArtifactPin


class CheckEvidence(ConfigModel):
    check_id: StableId
    origin: EvidenceOrigin
    outcome: Outcome
    qualified: bool = False
    expected_sha256: Digest | None = None
    observed_sha256: Digest | None = None
    blocker: Reference | None = None
    waiver_event_id: Reference | None = None


class VerificationReceipt(ConfigModel):
    schema_version: SchemaV1 = 1
    event_id: Reference
    scope: ProjectScope
    reviewer: Principal
    registration_instance: Digest
    profile_sha256: Digest
    package_sha256: Digest
    task_revision: int
    result_sha256: Digest
    source_event_id: Reference
    source_event_sha256: Digest
    policy_revision_sha256: Digest
    policy_sha256: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    assessment_stream: Reference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    previous_assessment: Reference | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    result_observed_sha256: Digest | None
    result_blocker: Reference | None
    evidence: tuple[CheckEvidence, ...]
    state: Literal["eligible", "blocked"]
    repair: Literal["not-needed", "review-repair", "escalate"]
    repair_blocker: Reference | None
    integration: IntegrationReport | None = Field(default=None, exclude_if=lambda v: v is None)
    publication_authorized: Literal[False] = False


@dataclass(frozen=True, slots=True, kw_only=True)
class AcceptanceProof:
    """Inputs from the trusted caller for consuming one durable verification receipt."""

    event_id: str
    profile: AcceptanceProfile
    intent: EffectIntent
    authority: EffectAuthority


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def _receipt_id(payload: dict[str, object]) -> str:
    return f"verification-{_digest(payload)}"


def _assessment_stream(task: TaskState, profile: AcceptanceProfile) -> str:
    return f"verification-profile-{_digest([task.package.run_id, profile.digest])}"


def _decode_receipt(row: StoredEvent) -> VerificationReceipt:
    try:
        receipt = VerificationReceipt.model_validate_json(row.payload_json)
    except ValidationError:
        raise VerificationError("The stored verification receipt is invalid.") from None
    if (
        row.kind != _KIND
        or receipt.scope != row.scope
        or receipt.event_id != row.event_id
        or receipt.reviewer.actor_id != row.actor_id
        or row.causation_id != receipt.source_event_id
        or (
            receipt.assessment_stream is not None
            and receipt.assessment_stream != row.correlation_id
        )
        or _receipt_id(receipt.model_dump(mode="json", exclude={"event_id"})) != row.event_id
    ):
        raise VerificationError(
            "The stored verification receipt conflicts with its exact bindings."
        )
    return receipt


def _policy_gates(
    scheduler: DurableScheduler,
    reviewer: Principal,
    profile: AcceptanceProfile,
    intent: EffectIntent,
    authority: EffectAuthority,
) -> dict[str, GateCheck]:
    if not scheduler._roster.has_role(reviewer, AuthorityRole.REVIEWER):
        raise VerificationError("An authenticated project reviewer is required.")
    if (
        scheduler._roster != authority.roster
        or authority.execution_role is not AuthorityRole.RELEASE
    ):
        raise VerificationError(
            "The verification request requires current, separate release authority."
        )
    expected = profile.intent(
        intent.scope.principal, scheduler._scope, policy_revision=authority.policy.revision
    )
    if intent != expected:
        raise VerificationError("The reviewed profile differs from the exact policy intent.")
    review = authorize_action(
        reviewer,
        PolicyScope(reviewer, intent.scope.resource, _REVIEW),
        authority.resource,
        _REVIEW,
        AuthorityRole.REVIEWER,
        authority.roster,
        authority.policy,
    )
    if review.disposition is not Disposition.ALLOW:
        raise VerificationError("Current policy does not authorize this exact reviewer.")
    try:
        _require_current_effect(intent, intent.scope.principal, authority)
        gates = {
            gate.requirement.gate_id: gate for gate in _checked_requirements(intent, authority)
        }
    except ApprovalError as exc:
        raise VerificationError(str(exc)) from exc
    if gates.keys() != {item.id for item in profile.checks}:
        raise VerificationError("The profile omits or changes an owner-policy gate.")
    for item in profile.checks:
        kind = gates[item.id].requirement.kind
        if kind not in {
            GateKind.HARD_SECURITY_CONTROL,
            GateKind.INDEPENDENT_REVIEW,
            GateKind.OPTIONAL_CHECK,
        } or (kind is GateKind.INDEPENDENT_REVIEW) != (item.method == "review"):
            raise VerificationError("The local verifier cannot satisfy this policy gate profile.")
    return gates


def _current_task(
    scheduler: DurableScheduler,
    snapshot: _Projection,
    target: VerificationTarget,
    reviewer: Principal,
    now: datetime,
) -> TaskState:
    if snapshot.coordinator != scheduler._coordinator or snapshot.limits != scheduler._limits:
        raise VerificationError("The persisted coordinator or its limits changed.")
    task = snapshot.tasks.get(target.package_id)
    if (
        task is None
        or task.phase is not TaskPhase.REVIEW
        or task.holds_resources
        or task.cleanup is None
        or task.lease is None
        or task.lease.worker == reviewer
        or task.evidence_ref is None
        or task.revision != target.task_revision
        or now < task.updated_at
        or task.package.digest != target.package_sha256
        or task.package.admission_digest != target.admission_sha256
        or task.result_digest != target.result.sha256
    ):
        raise VerificationError(
            "Verification requires the exact cleaned-up result and independent reviewer."
        )
    try:
        require_admissible_package(scheduler._store, task.package)
    except PackageError as exc:
        raise VerificationError(f"The verification package is stale or unavailable: {exc}") from exc
    return task


def _source_state(row: StoredEvent) -> TaskState:
    if row.kind != "scheduler.task-state" or row.correlation_id != "scheduler-v1":
        raise VerificationError("The verification source is outside the scheduler history.")
    try:
        return _Record.model_validate_json(row.payload_json).state
    except ValidationError:
        raise VerificationError("The durable verification source is invalid.") from None


def _source_event(store: LocalEventStore, task: TaskState, head: int) -> StoredEvent:
    cursor = 0
    while page := store.read_events(
        task.package.scope, after_sequence=cursor, correlation_id="scheduler-v1"
    ):
        for item in page:
            if item.sequence > head:
                raise VerificationError("The reviewed task lacks a durable source event.")
            if _source_state(item) == task:
                return item
        cursor = page[-1].sequence
    raise VerificationError("The reviewed task lacks a durable source event.")


def _source_digest(row: StoredEvent) -> str:
    return _digest([row.event_id, row.sequence, row.actor_id, row.payload_json])


def _observe(local: LocalInspection, artifact: ArtifactPin) -> tuple[str | None, str | None]:
    try:
        content = local.data(local_path(artifact.path, "verification artifact"))
    except ValueError:
        return None, "artifact-unavailable"
    if content is None:
        return None, "artifact-missing"
    digest = hashlib.sha256(content).hexdigest()
    return digest, None if digest == artifact.sha256 else "artifact-digest-mismatch"


def _evidence(
    local: LocalInspection,
    check: CheckProfile,
    claim: EvidenceClaim | None,
    review_outcome: Outcome,
) -> CheckEvidence:
    if check.method == "review":
        return CheckEvidence(
            check_id=check.id,
            origin="independent-review",
            outcome=review_outcome,
            qualified=review_outcome == "pass",
            blocker=None if review_outcome == "pass" else "independent-review-incomplete",
        )
    if check.method == "sha256":
        assert check.artifact is not None
        observed, blocker = _observe(local, check.artifact)
        outcome: Outcome = (
            "pass" if blocker is None else "fail" if observed is not None else "blocked"
        )
        return CheckEvidence(
            check_id=check.id,
            origin="local-deterministic",
            outcome=outcome,
            qualified=blocker is None,
            expected_sha256=check.artifact.sha256,
            observed_sha256=observed,
            blocker=blocker,
        )
    if claim is None:
        return CheckEvidence(
            check_id=check.id, origin=check.method, outcome="not-run", blocker="evidence-missing"
        )
    observed, blocker = _observe(local, claim.artifact)
    return CheckEvidence(
        check_id=check.id,
        origin=claim.origin,
        outcome=claim.outcome,
        expected_sha256=claim.artifact.sha256,
        observed_sha256=observed,
        blocker=blocker or ("live-unqualified" if claim.origin == "live" else "report-unverified"),
    )


def _repair(
    scheduler: DurableScheduler,
    snapshot: _Projection,
    task: TaskState,
    evidence: tuple[CheckEvidence, ...],
    result_blocker: str | None,
    now: datetime,
    integration: IntegrationReport | None = None,
) -> tuple[Literal["not-needed", "review-repair", "escalate"], str | None]:
    unresolved = tuple(
        item for item in evidence if not item.qualified and item.waiver_event_id is None
    )
    if result_blocker:
        return "escalate", result_blocker
    if integration is not None and integration.status == "blocked":
        return "escalate", "integration-blocked"
    if not unresolved and (integration is None or integration.status == "passed"):
        return "not-needed", None
    if any(item.origin != "local-deterministic" or item.outcome != "fail" for item in unresolved):
        return "escalate", "qualified-evidence-required"
    if task.generation >= scheduler._limits.max_generations:
        return "escalate", "attempts"
    frozen = task.package.frozen_inputs
    assert frozen is not None
    manifest, _, _ = registered_manifest(Path(frozen.root))
    if manifest.quality is not None and task.generation > manifest.quality.max_repair_attempts:
        return "escalate", "attempts"
    budget = scheduler._limits.dispatch_budget
    if budget is None or budget.deadline is None or budget.max_steps is None:
        return "escalate", "missing-repair-bounds"
    assert task.lease is not None
    if not scheduler._roster.has_role(task.lease.worker, AuthorityRole.EXECUTOR):
        return "escalate", "executor-unavailable"
    try:
        scheduler._dispatch_reservation(snapshot, task, task.lease.worker, task.generation + 1, now)
    except BudgetError as exc:
        return "escalate", exc.constraint
    except SchedulerError:
        return "escalate", "scheduler-budget-unavailable"
    return "review-repair", None


def verify_acceptance(
    scheduler: DurableScheduler,
    reviewer: Principal,
    profile: AcceptanceProfile,
    *,
    intent: EffectIntent,
    authority: EffectAuthority,
    integrated: tuple[WorkerResult, IntegrationChecks] | None = None,
    claims: tuple[EvidenceClaim, ...] = (),
    review_outcome: Outcome = "not-run",
    expected_previous: str | None = None,
    now: datetime,
) -> VerificationReceipt:
    """Assess exact evidence against the previous decision observed by the reviewer."""
    _check_clock(now)
    if expected_previous is not None and _RECEIPT_ID.fullmatch(expected_previous) is None:
        raise VerificationError("Select an exact previous verification assessment.")
    if len(claims) > 32:
        raise VerificationError("The submitted evidence exceeds the verification limit.")
    try:
        review_outcome = _OUTCOME.validate_python(review_outcome, strict=True)
        profile = AcceptanceProfile.model_validate_json(profile.model_dump_json())
        checked_claims = tuple(
            EvidenceClaim.model_validate_json(item.model_dump_json()) for item in claims
        )
    except ValidationError:
        raise VerificationError("The verification profile or evidence is invalid.") from None
    gates = _policy_gates(scheduler, reviewer, profile, intent, authority)
    by_check = {item.check_id: item for item in checked_claims}
    if (
        len(claims) > len(profile.checks)
        or len(by_check) != len(claims)
        or any(
            item.profile_sha256 != profile.digest
            or not any(
                check.id == item.check_id and check.method == item.origin
                for check in profile.checks
            )
            for item in checked_claims
        )
    ):
        raise VerificationError("The submitted evidence is outside the reviewed check profile.")
    task = scheduler.inspect(profile.target.package_id)
    if task is None or task.package.frozen_inputs is None:
        raise VerificationError("Verification requires a frozen work package.")
    root = Path(task.package.frozen_inputs.root)
    store, scope = scheduler._store, scheduler._scope
    with _lock_project(root):
        for _ in range(_RETRIES):
            head = store.head_sequence(scope)
            snapshot = _project(store, scope, head)
            task = _current_task(scheduler, snapshot, profile.target, reviewer, now)
            source = _source_event(store, task, head)
            stream = _assessment_stream(task, profile)
            latest = store.latest_event(scope, kind=_KIND, correlation_id=stream)
            if latest is not None and latest.sequence > head:
                continue
            if latest is None and expected_previous is not None:
                raise VerificationError(
                    "The previous verification assessment changed. Review it again."
                )
            frozen = task.package.frozen_inputs
            assert frozen is not None
            if frozen.root != str(root):
                raise VerificationError("The selected checkout changed before verification.")
            evidence = []
            with _directory(None, root.parts[1:]) as fd:
                local = LocalInspection(fd)
                result_observed, result_blocker = _observe(local, profile.target.result)
                for check in sorted(profile.checks, key=lambda item: item.id):
                    row = _evidence(local, check, by_check.get(check.id), review_outcome)
                    gate = gates[check.id]
                    if (
                        not row.qualified
                        and row.outcome in {"skip", "not-run", "blocked"}
                        and gate.waiver is not None
                        and waiver_satisfies_gate(
                            store, gate.waiver, gate.requirement, authority=authority
                        )
                    ):
                        row = row.model_copy(update={"waiver_event_id": gate.waiver.event.event_id})
                    evidence.append(row)
            if (frozen.request.workspace is not None) != (integrated is not None):
                raise VerificationError("Workspace results require exact integrated checks.")
            report = None
            if integrated is not None:
                try:
                    report = assess_integration(task, store.location[0], *integrated)
                    require_admissible_package(store, task.package)
                    with _directory(None, root.parts[1:]) as fd:
                        latest_inputs = LocalInspection(fd)
                        if _observe(latest_inputs, profile.target.result) != (
                            result_observed,
                            result_blocker,
                        ):
                            raise VerificationError("The reviewed integration result changed.")
                        for item in evidence:
                            check = next(c for c in profile.checks if c.id == item.check_id)
                            if check.method != "review" and _evidence(
                                latest_inputs, check, by_check.get(check.id), review_outcome
                            ) != item.model_copy(update={"waiver_event_id": None}):
                                raise VerificationError(
                                    "The reviewed integration evidence changed."
                                )
                except (ValueError, OSError) as exc:
                    raise VerificationError("Invalid or stale integration result.") from exc
            repair, repair_blocker = _repair(
                scheduler, snapshot, task, tuple(evidence), result_blocker, now, report
            )
            payload: dict[str, object] = {
                "schema_version": 1,
                "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
                "reviewer": {
                    "actor_id": reviewer.actor_id,
                    "tenant_id": reviewer.tenant_id,
                    "project_id": reviewer.project_id,
                },
                "registration_instance": frozen.registration_instance,
                "profile_sha256": profile.digest,
                "package_sha256": task.package.digest,
                "task_revision": task.revision,
                "result_sha256": profile.target.result.sha256,
                "source_event_id": source.event_id,
                "source_event_sha256": _source_digest(source),
                "policy_revision_sha256": _digest(authority.policy.revision),
                "policy_sha256": _digest(asdict(authority.policy)),
                "assessment_stream": stream,
                "result_observed_sha256": result_observed,
                "result_blocker": result_blocker,
                "evidence": [item.model_dump(mode="json") for item in evidence],
                "state": "eligible" if repair == "not-needed" else "blocked",
                "repair": repair,
                "repair_blocker": repair_blocker,
                **({"integration": report.model_dump(mode="json")} if report else {}),
                "publication_authorized": False,
            }
            if latest is not None:
                prior = _decode_receipt(latest)
                if (
                    prior.source_event_id != source.event_id
                    or prior.profile_sha256 != profile.digest
                    or prior.registration_instance != frozen.registration_instance
                ):
                    raise VerificationError("The verification history changed its exact scope.")
                if (
                    prior.previous_assessment == expected_previous
                    and prior.model_dump(mode="json", exclude={"event_id", "previous_assessment"})
                    == payload
                ):
                    if store.head_sequence(scope) != head:
                        continue
                    return prior
                if prior.event_id != expected_previous:
                    raise VerificationError(
                        "The previous verification assessment changed. Review it again."
                    )
                payload["previous_assessment"] = prior.event_id
            event_id = _receipt_id(payload)
            receipt = VerificationReceipt.model_validate_json(
                json.dumps({**payload, "event_id": event_id})
            )
            try:
                store.append(
                    scope,
                    EventInput(
                        event_id=event_id,
                        actor_id=reviewer.actor_id,
                        kind=_KIND,
                        correlation_id=stream,
                        causation_id=source.event_id,
                        payload=receipt.model_dump(mode="json"),
                    ),
                    expected_sequence=head,
                )
            except (ConcurrentWrite, IdempotencyConflict):
                continue
            return receipt
    raise VerificationError("The project journal changed during verification. Retry.")


def read_verification(
    scheduler: DurableScheduler,
    reviewer: Principal,
    event_id: str,
    profile: AcceptanceProfile,
    *,
    intent: EffectIntent,
    authority: EffectAuthority,
) -> VerificationReceipt:
    """Read scoped historical evidence under current policy, independently of release."""
    _policy_gates(scheduler, reviewer, profile, intent, authority)
    task = scheduler.inspect(profile.target.package_id)
    if task is None or task.package.frozen_inputs is None:
        raise VerificationError("The verification receipt is unavailable in this project.")
    frozen = task.package.frozen_inputs
    root = Path(frozen.root)
    with _lock_project(root):
        if registration_status(root).get("registration_instance") != frozen.registration_instance:
            raise VerificationError("The verification receipt is unavailable in this registration.")
        receipt, _ = _read_receipt(scheduler, task, event_id, profile, authority)
        return receipt


def _read_receipt(
    scheduler: DurableScheduler,
    task: TaskState,
    event_id: str,
    profile: AcceptanceProfile,
    authority: EffectAuthority,
) -> tuple[VerificationReceipt, TaskState]:
    frozen = task.package.frozen_inputs
    if _RECEIPT_ID.fullmatch(event_id) is None or frozen is None:
        raise VerificationError("Select an exact verification receipt for a frozen package.")
    row = scheduler._store.get_event(scheduler._scope, event_id)
    if row is None or row.kind != _KIND:
        raise VerificationError("The verification receipt was not found in this project.")
    receipt = _decode_receipt(row)
    if (
        receipt.registration_instance != frozen.registration_instance
        or receipt.profile_sha256 != profile.digest
        or receipt.package_sha256 != task.package.digest
        or receipt.task_revision != profile.target.task_revision
        or receipt.result_sha256 != profile.target.result.sha256
        or receipt.policy_revision_sha256 != _digest(authority.policy.revision)
        or row.correlation_id not in {task.package.run_id, _assessment_stream(task, profile)}
    ):
        raise VerificationError(
            "The stored verification receipt conflicts with its exact bindings."
        )
    source = scheduler._store.get_event(scheduler._scope, receipt.source_event_id)
    if (
        source is None
        or source.sequence >= row.sequence
        or _source_digest(source) != receipt.source_event_sha256
    ):
        raise VerificationError("The stored verification receipt lacks its bound source event.")
    original = _source_state(source)
    if (
        original.package != task.package
        or original.phase is not TaskPhase.REVIEW
        or original.holds_resources
        or original.cleanup is None
        or original.lease is None
        or original.lease.worker == receipt.reviewer
        or original.revision != receipt.task_revision
        or original.result_digest != receipt.result_sha256
    ):
        raise VerificationError(
            "The stored verification receipt has stale or conflicting source evidence."
        )
    return receipt, original


def require_current_acceptance(
    scheduler: DurableScheduler, task: TaskState, reviewer: Principal, proof: AcceptanceProof
) -> None:
    """Revalidate the selected receipt inside the scheduler's registered checkout lock."""
    frozen = task.package.frozen_inputs
    profile = proof.profile
    if frozen is None or profile.target.package_id != task.package.package_id:
        raise VerificationError("The verification receipt is outside the frozen package.")
    gates = _policy_gates(scheduler, reviewer, profile, proof.intent, proof.authority)
    receipt, original = _read_receipt(scheduler, task, proof.event_id, profile, proof.authority)
    if receipt.policy_sha256 != _digest(asdict(proof.authority.policy)):
        raise VerificationError("The verification receipt needs a new review under current policy.")
    if frozen.request.workspace is not None and (
        receipt.integration is None or receipt.integration.status != "passed"
    ):
        raise VerificationError("An independent integrated workspace review is required.")
    if receipt.reviewer != reviewer or receipt.state != "eligible":
        raise VerificationError("Acceptance requires an eligible receipt from this reviewer.")
    latest = scheduler._store.latest_event(
        scheduler._scope, kind=_KIND, correlation_id=_assessment_stream(task, profile)
    )
    if latest is None or latest.event_id != receipt.event_id:
        raise VerificationError("This verification receipt was superseded by a newer assessment.")
    if task.phase is TaskPhase.REVIEW and task != original:
        raise VerificationError("The scheduler result changed after verification.")
    if task.phase is TaskPhase.ACCEPTED and task.revision != original.revision + 1:
        raise VerificationError("The accepted task no longer matches this exact verification.")
    evidence = {item.check_id: item for item in receipt.evidence}
    if len(evidence) != len(receipt.evidence) or evidence.keys() != gates.keys():
        raise VerificationError("The verification receipt has inconsistent checks.")
    with _directory(None, Path(frozen.root).parts[1:]) as fd:
        local = LocalInspection(fd)
        if _observe(local, profile.target.result)[1] is not None:
            raise VerificationError("The integration result changed after verification.")
        for check in profile.checks:
            item, gate = evidence[check.id], gates[check.id]
            if item.waiver_event_id is not None:
                waiver = gate.waiver
                if (
                    waiver is None
                    or waiver.event.event_id != item.waiver_event_id
                    or not waiver_satisfies_gate(
                        scheduler._store, waiver, gate.requirement, authority=proof.authority
                    )
                ):
                    raise VerificationError("The optional check waiver is no longer current.")
            elif (
                not item.qualified
                or item.outcome != "pass"
                or item.origin
                != ("independent-review" if check.method == "review" else "local-deterministic")
                or check.method not in {"review", "sha256"}
            ):
                raise VerificationError("A required check lacks qualified evidence.")
            elif check.artifact is not None and _observe(local, check.artifact)[1] is not None:
                raise VerificationError("A required check artifact changed after verification.")
