"""Record bounded repair recommendations for independently reviewed local work."""

import hashlib
import json
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StringConstraints, ValidationError, model_validator

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import BootstrapError, _lock_project, registered_manifest
from alveo.config.models import ConfigModel
from alveo.orchestration.budget import BudgetError
from alveo.orchestration.scheduler import (
    DurableScheduler,
    SchedulerError,
    TaskPhase,
    TaskState,
    _advance,
    _check_clock,
    _check_dependencies,
    _project,
    _Projection,
    _require_task,
)
from alveo.providers.specs._inspection import LocalInspection
from alveo.security.authority import AuthorityRole, authorize_action
from alveo.security.gates import waiver_satisfies_gate
from alveo.security.policy import Action, Disposition, PolicyContext, PolicyScope, Principal
from alveo.security.verification import (
    AcceptanceProof,
    VerificationError,
    _assessment_stream,
    _digest,
    _evidence,
    _observe,
    _policy_gates,
    _read_receipt,
    _repair,
)
from alveo.storage import ConcurrentWrite, EventInput, JsonValue

type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Ref = Annotated[
    str, StringConstraints(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f\x7f]+$")
]
_KIND = "repair.assessed"
_VERIFY = "verification.assessed"
_REPAIR_ACTION = Action(capability="verification", operation="repair")


class ConvergenceError(ValueError):
    """The evidence cannot support a scoped repair recommendation."""


class RepairEvidence(ConfigModel):
    """Evidence from the authenticated independent reviewer for one task revision."""

    task_revision: Annotated[int, Field(gt=0)]
    result_digest: _Digest
    admission_digest: _Digest
    evidence_ref: _Ref
    checkpoint_ref: _Ref
    verdict: Literal["failed", "clarification"]
    confirmed_gaps: Annotated[tuple[_Ref, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def check_references(self) -> Self:
        refs = (self.evidence_ref, self.checkpoint_ref, *self.confirmed_gaps)
        if any(value != value.strip() for value in refs):
            raise ValueError("Repair references must be exact and nonblank.")
        if len(set(self.confirmed_gaps)) != len(self.confirmed_gaps):
            raise ValueError("Confirmed gap references must be distinct.")
        if self.verdict == "failed" and not self.confirmed_gaps:
            raise ValueError("A failed review requires at least one confirmed gap.")
        return self


class RepairReceipt(ConfigModel):
    event_id: _Ref
    package_digest: _Digest
    decision: Literal["propose-repair", "escalate"]
    blocker: _Ref | None
    observed_at: AwareDatetime
    evidence: RepairEvidence


def record_repair(
    scheduler: DurableScheduler,
    package_id: str,
    reviewer: Principal,
    evidence: RepairEvidence,
    *,
    live_admission_digest: str,
    now: datetime,
) -> RepairReceipt:
    """Persist a recommendation or escalation. This call confers no retry authority."""
    _check_clock(now)
    if not scheduler._roster.has_role(reviewer, AuthorityRole.REVIEWER):
        raise ConvergenceError("The authenticated caller is not an independent reviewer.")
    try:
        evidence = RepairEvidence.model_validate_json(evidence.model_dump_json())
    except ValidationError as exc:
        raise ConvergenceError("Repair evidence is invalid.") from exc

    initial = scheduler.inspect(package_id)
    if initial is None:
        raise ConvergenceError("The reviewed task was not found in this project.")
    frozen = initial.package.frozen_inputs
    if frozen is None:
        return _record_repair(scheduler, package_id, reviewer, evidence, live_admission_digest, now)
    try:
        with _lock_project(Path(frozen.root)):
            return _record_repair(
                scheduler, package_id, reviewer, evidence, live_admission_digest, now
            )
    except (BootstrapError, OSError) as exc:
        raise ConvergenceError("The repair project registration is unavailable.") from exc


def _record_repair(
    scheduler: DurableScheduler,
    package_id: str,
    reviewer: Principal,
    evidence: RepairEvidence,
    live_admission_digest: str,
    now: datetime,
) -> RepairReceipt:
    store, scope = scheduler._store, scheduler._scope
    for _ in range(4):
        head = store.head_sequence(scope)
        snapshot = _project(store, scope, head)
        if snapshot.coordinator != scheduler._coordinator or snapshot.limits != scheduler._limits:
            raise ConvergenceError("Current scheduler authority or bounds differ from the journal.")
        task = snapshot.tasks.get(package_id)
        if (
            task is None
            or task.phase is not TaskPhase.REVIEW
            or task.holds_resources
            or task.cleanup is None
            or task.lease is None
            or reviewer == task.lease.worker
            or task.revision != evidence.task_revision
            or task.result_digest != evidence.result_digest
            or now < task.updated_at
        ):
            raise ConvergenceError("Repair requires the exact cleaned-up result and revision.")
        if not evidence.admission_digest == live_admission_digest == task.package.admission_digest:
            raise ConvergenceError(
                "Repair evidence has a different admission or requirements digest."
            )
        try:
            scheduler._check_admission(task, live_admission_digest)
        except SchedulerError as exc:
            raise ConvergenceError(str(exc)) from exc

        key = json.dumps(
            [task.package.digest, reviewer.actor_id, evidence.model_dump(mode="json")],
            sort_keys=True,
            separators=(",", ":"),
        )
        event_id = "repair-" + hashlib.sha256(key.encode()).hexdigest()
        existing = store.get_event(scope, event_id)
        if existing is not None and existing.sequence <= head:
            try:
                receipt = RepairReceipt.model_validate_json(existing.payload_json)
            except ValidationError as exc:
                raise ConvergenceError(
                    "The journal contains an invalid repair assessment."
                ) from exc
            if (
                existing.kind != _KIND
                or existing.actor_id != reviewer.actor_id
                or receipt.event_id != event_id
                or receipt.package_digest != task.package.digest
                or receipt.evidence != evidence
            ):
                raise ConvergenceError("The repair receipt conflicts with the reviewed evidence.")
            return receipt

        blocker: str | None = None
        budget = scheduler._limits.dispatch_budget
        frozen = task.package.frozen_inputs
        quality = registered_manifest(Path(frozen.root))[0].quality if frozen is not None else None
        if evidence.verdict == "clarification":
            blocker = "clarification"
        elif task.generation >= scheduler._limits.max_generations or (
            quality is not None and task.generation > quality.max_repair_attempts
        ):
            blocker = "attempts"
        elif budget is None or budget.deadline is None or budget.max_steps is None:
            blocker = "missing-repair-bounds"
        elif not scheduler._roster.has_role(task.lease.worker, AuthorityRole.EXECUTOR):
            blocker = "executor-unavailable"
        else:
            try:
                scheduler._dispatch_reservation(
                    snapshot, task, task.lease.worker, task.generation + 1, now
                )
            except BudgetError as exc:
                blocker = exc.constraint
        receipt = RepairReceipt(
            event_id=event_id,
            package_digest=task.package.digest,
            decision="escalate" if blocker else "propose-repair",
            blocker=blocker,
            observed_at=now,
            evidence=evidence,
        )
        payload: dict[str, JsonValue] = receipt.model_dump(mode="json")
        try:
            store.append(
                scope,
                EventInput(
                    event_id=event_id,
                    actor_id=reviewer.actor_id,
                    kind=_KIND,
                    correlation_id=task.package.run_id,
                    payload=payload,
                ),
                expected_sequence=head,
            )
        except ConcurrentWrite:
            continue
        return receipt
    raise ConvergenceError("The project journal changed during repair assessment.")


def approve_repair(
    scheduler: DurableScheduler,
    reviewer: Principal,
    approver: Principal,
    proof: AcceptanceProof,
    *,
    approval_policy: PolicyContext,
    now: datetime,
) -> TaskState:
    """Approve a local retry from the latest qualified failed verification.

    The trusted caller resolves the two identities and policies. Approval is
    scoped to the receipt digest and does not issue a worker lease or grant.
    """
    _check_clock(now)
    if not scheduler._roster.has_role(approver, AuthorityRole.HUMAN_APPROVER):
        raise ConvergenceError("An authenticated human approver is required for repair.")
    profile = proof.profile
    package_id = profile.target.package_id
    initial = scheduler.inspect(package_id)
    if initial is None or initial.package.frozen_inputs is None:
        raise ConvergenceError("Verified repair requires a current frozen package.")
    root = Path(initial.package.frozen_inputs.root)
    resource = replace(proof.intent.scope.resource, version=proof.event_id)
    scope = PolicyScope(approver, resource, _REPAIR_ACTION)
    authorization = authorize_action(
        approver,
        scope,
        resource,
        _REPAIR_ACTION,
        AuthorityRole.HUMAN_APPROVER,
        scheduler._roster,
        approval_policy,
    )
    try:
        approval_gates = approval_policy.effect_gates(scope)
    except ValueError as exc:
        raise ConvergenceError(
            "Current policy does not approve this exact repair receipt."
        ) from exc
    if (
        approval_policy.revision != proof.authority.policy.revision
        or authorization.disposition is not Disposition.ALLOW
        or approval_gates
    ):
        raise ConvergenceError("Current policy does not approve this exact repair receipt.")

    def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
        task = _require_task(current, now)
        scheduler._check_admission(task, profile.target.admission_sha256)
        _check_dependencies(task, snapshot)
        gates = _policy_gates(scheduler, reviewer, profile, proof.intent, proof.authority)
        receipt, original = _read_receipt(scheduler, task, proof.event_id, profile, proof.authority)
        latest = scheduler._store.latest_event(
            scheduler._scope, kind=_VERIFY, correlation_id=_assessment_stream(task, profile)
        )
        if latest is None or latest.event_id != proof.event_id:
            raise ConvergenceError("This verification receipt was superseded.")
        if (
            receipt.policy_sha256 != _digest(asdict(proof.authority.policy))
            or receipt.reviewer != reviewer
            or original.lease is None
            or approver in (reviewer, original.lease.worker)
        ):
            raise ConvergenceError("Repair requires current, independent verification authority.")
        if (
            task.phase is TaskPhase.READY
            and task.repair_verification_ref == receipt.event_id
            and task.revision == original.revision + 1
            and task.generation == original.generation
        ):
            return task
        if task != original or task.cancel_requested:
            raise ConvergenceError("The exact reviewed generation is no longer available.")
        if receipt.state != "blocked" or receipt.repair != "review-repair":
            raise ConvergenceError(
                f"Only qualified failed reviews are eligible for repair ({receipt.repair_blocker})."
            )
        evidence = {item.check_id: item for item in receipt.evidence}
        if len(evidence) != len(receipt.evidence) or evidence.keys() != gates.keys():
            raise ConvergenceError("The verification receipt has inconsistent checks.")
        with _directory(None, root.parts[1:]) as folder:
            local = LocalInspection(folder)
            if _observe(local, profile.target.result)[1] is not None:
                raise ConvergenceError("The reviewed result changed after verification.")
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
                        raise ConvergenceError("The repair waiver is no longer current.")
                elif check.method == "sha256" and item != _evidence(local, check, None, "pass"):
                    raise ConvergenceError("A confirmed check changed after verification.")
        repair, blocker = _repair(
            scheduler, snapshot, task, receipt.evidence, None, now, receipt.integration
        )
        if repair != "review-repair":
            raise ConvergenceError(f"Repair is blocked by current limits or evidence ({blocker}).")
        return _advance(
            task,
            now,
            phase=TaskPhase.READY,
            lease=None,
            deadline=None,
            heartbeat_due_at=None,
            reason=None,
            result_digest=None,
            evidence_ref=None,
            cleanup=None,
            review_ref=None,
            dispatch_reservation=None,
            repair_verification_ref=receipt.event_id,
        )

    try:
        with _lock_project(root):
            return scheduler._commit(package_id, approver, transition, causation_id=proof.event_id)
    except (BootstrapError, OSError, SchedulerError, VerificationError) as exc:
        raise ConvergenceError(str(exc)) from exc
