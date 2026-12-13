"""Durable task-state and lease fencing for a trusted local coordinator."""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Self
from uuid import uuid4

from pydantic import AwareDatetime, Field, StringConstraints, ValidationError, model_validator

from alveo.bootstrap.project import BootstrapError, _lock_project, registered_manifest
from alveo.config.models import ConfigModel
from alveo.orchestration.budget import (
    BudgetAccounting,
    BudgetDemand,
    BudgetError,
    BudgetLedger,
    BudgetLimits,
    BudgetReservation,
    BudgetUsage,
    DispatchBounds,
)
from alveo.orchestration.packages import (
    FrozenPackageInputs,
    PackageError,
    PackageFreshness,
    check_work_package,
    require_admissible_package,
    workspace_conflict,
)
from alveo.security.authority import AuthorityRole, AuthorityRoster
from alveo.security.policy import Principal
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    JsonValue,
    LocalEventStore,
    ProjectScope,
)

if TYPE_CHECKING:
    from alveo.security.verification import AcceptanceProof

_STREAM = "scheduler-v1"
_KIND = "scheduler.task-state"
_RETRIES = 4
type _Identifier = Annotated[str, StringConstraints(min_length=1, pattern=r"^\S(?:.*\S)?$")]
type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Positive = Annotated[int, Field(gt=0)]


class SchedulerError(ValueError):
    """The task or lease transition cannot be recorded safely."""


class TaskPhase(StrEnum):
    PLANNED = "planned"
    READY = "ready"
    LEASED = "leased"
    RUNNING = "running"
    REVIEW = "review"
    BLOCKED = "blocked"
    FAILED = "failed"
    ACCEPTED = "accepted"
    CANCELLED = "cancelled"


class WorkPackage(ConfigModel):
    scope: ProjectScope
    package_id: _Identifier
    run_id: _Identifier
    input_digest: _Digest
    admission_digest: _Digest
    resources: tuple[_Identifier, ...]
    budget_units: _Positive
    dependency_ids: tuple[_Identifier, ...] = ()
    dispatch_bounds: DispatchBounds | None = None
    frozen_inputs: FrozenPackageInputs | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _distinct_requirements(self) -> Self:
        if len(set(self.resources)) != len(self.resources):
            raise ValueError("Resource requirements must be distinct.")
        if (
            len(set(self.dependency_ids)) != len(self.dependency_ids)
            or self.package_id in self.dependency_ids
        ):
            raise ValueError("Dependency IDs must be distinct and refer to other packages.")
        if self.frozen_inputs is None:
            if self.package_id.startswith("frozen-package-"):
                raise ValueError("A frozen package requires a verified input snapshot.")
        else:
            frozen = self.frozen_inputs
            request = frozen.request
            digest = frozen.digest
            if (
                self.package_id != frozen.package_id(self.run_id)
                or self.input_digest != digest
                or self.admission_digest != digest
                or self.resources != request.resources
                or self.dependency_ids != request.dependency_ids
                or self.budget_units != request.budget_units
                or self.dispatch_bounds != request.dispatch_bounds
            ):
                raise ValueError("The package does not match its frozen input snapshot.")
        return self

    @property
    def digest(self) -> str:
        # Absent per-attempt bounds retain the digest of already journaled v1 packages.
        fields = self.model_dump(mode="json")
        if self.dispatch_bounds is None:
            del fields["dispatch_bounds"]
        encoded = json.dumps(fields, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode()).hexdigest()


class SchedulerLimits(ConfigModel):
    max_leases: _Positive
    max_reserved_units: _Positive
    heartbeat_seconds: Annotated[int, Field(gt=0, le=86_400)]
    max_lease_seconds: Annotated[int, Field(gt=0, le=86_400)]
    max_generations: _Positive = 1
    dispatch_budget: BudgetLimits | None = None


class LeaseToken(ConfigModel):
    scope: ProjectScope
    package_id: _Identifier
    package_digest: _Digest
    worker: Principal
    generation: _Positive


class CleanupEvidence(ConfigModel):
    """Trusted references to verified termination and settled effect outcomes."""

    termination_ref: _Identifier
    reconciliation_ref: _Identifier


class TaskState(ConfigModel):
    package: WorkPackage
    phase: TaskPhase
    revision: _Positive
    updated_at: AwareDatetime
    generation: Annotated[int, Field(ge=0)] = 0
    lease: LeaseToken | None = None
    deadline: AwareDatetime | None = None
    heartbeat_due_at: AwareDatetime | None = None
    holds_resources: bool = False
    cancel_requested: bool = False
    reason: str | None = None
    result_digest: _Digest | None = None
    evidence_ref: _Identifier | None = None
    cleanup: CleanupEvidence | None = None
    review_ref: _Identifier | None = None
    repair_verification_ref: _Identifier | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    stale_admission_digest: _Digest | None = None
    dispatch_reservation: BudgetReservation | None = None
    legacy_admission: bool = Field(default=False, exclude_if=lambda value: not value)

    def to_dict(self) -> dict[str, JsonValue]:
        payload: dict[str, JsonValue] = self.model_dump(mode="json")
        return {**payload, "package_digest": self.package.digest}


type TaskEventKind = Literal[
    "task.created",
    "task.ready",
    "task.started",
    "task.before_complete",
    "task.accepted",
    "agent.failed",
]
_TASK_EVENTS: dict[TaskPhase, TaskEventKind] = {
    TaskPhase.PLANNED: "task.created",
    TaskPhase.READY: "task.ready",
    TaskPhase.RUNNING: "task.started",
    TaskPhase.REVIEW: "task.before_complete",
    TaskPhase.ACCEPTED: "task.accepted",
}


def _task_transition(previous: TaskState | None, current: TaskState) -> TaskEventKind | None:
    if previous is not None and previous.phase == current.phase:
        return None
    if current.phase == TaskPhase.BLOCKED and current.reason == "failure-pending":
        return "agent.failed"
    return _TASK_EVENTS.get(current.phase)


class _Record(ConfigModel):
    schema_version: Literal[1] = 1
    coordinator: Principal
    limits: SchedulerLimits
    state: TaskState
    transition: TaskEventKind | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def check_transition(self) -> Self:
        if self.transition is not None and _task_transition(None, self.state) != self.transition:
            raise ValueError("The lifecycle transition differs from the recorded scheduler state.")
        return self


class _Projection:
    def __init__(self) -> None:
        self.coordinator: Principal | None = None
        self.limits: SchedulerLimits | None = None
        self.tasks: dict[str, TaskState] = {}
        self.ready_order: dict[str, int] = {}
        self.reservations: dict[str, BudgetReservation] = {}
        self.repair_generations: dict[str, int] = {}

    def apply(self, record: _Record, scope: ProjectScope, sequence: int) -> None:
        state = record.state
        package = state.package
        if package.scope != scope or self.limits not in (None, record.limits):
            raise SchedulerError("The journal contains conflicting scheduler scope or limits.")
        if (record.coordinator.tenant_id, record.coordinator.project_id) != (
            scope.tenant_id,
            scope.project_id,
        ) or self.coordinator not in (None, record.coordinator):
            raise SchedulerError("The journal contains a conflicting coordinator identity.")
        self.coordinator = record.coordinator
        self.limits = record.limits
        previous = self.tasks.get(package.package_id)
        if previous is None:
            if state.revision != 1 or state.phase is not TaskPhase.PLANNED:
                raise SchedulerError("The task journal is missing its initial plan.")
        elif (
            state.revision != previous.revision + 1
            or state.package != previous.package
            or state.legacy_admission != previous.legacy_admission
        ):
            raise SchedulerError("The task journal contains a nonconsecutive or changed package.")
        prior_repair = previous.repair_verification_ref if previous is not None else None
        if state.repair_verification_ref != prior_repair:
            if (
                previous is None
                or previous.phase is not TaskPhase.REVIEW
                or state.phase is not TaskPhase.READY
                or state.generation != previous.generation
                or state.repair_verification_ref is None
            ):
                raise SchedulerError("The repair admission does not match its reviewed generation.")
            self.repair_generations[package.package_id] = state.generation + 1
        if state.phase is TaskPhase.READY and (
            previous is None or previous.phase is not TaskPhase.READY
        ):
            self.ready_order[package.package_id] = sequence
        if state.dispatch_reservation is not None:
            reservation = state.dispatch_reservation
            self.reservations[reservation.demand.reservation_id] = reservation
        self.tasks[package.package_id] = state

    def ledger(self, limits: BudgetLimits) -> BudgetLedger:
        return BudgetLedger(limits=limits, reservations=tuple(self.reservations.values()))

    def require_repair_generation(self, task: TaskState, generation: int) -> None:
        if (
            task.repair_verification_ref is not None
            and self.repair_generations.get(task.package.package_id) != generation
        ):
            raise SchedulerError("This generation requires a new exact repair approval.")


def _project(store: LocalEventStore, scope: ProjectScope, head: int) -> _Projection:
    projection = _Projection()
    cursor = 0
    while cursor < head:
        rows = store.read_events(scope, after_sequence=cursor, correlation_id=_STREAM)
        if not rows:
            break
        for row in rows:
            if row.sequence > head:
                return projection
            if row.kind != _KIND:
                raise SchedulerError("The scheduler journal contains an unknown event.")
            try:
                record = _Record.model_validate_json(row.payload_json)
            except ValidationError as exc:
                raise SchedulerError(
                    "The scheduler journal contains an unsupported record."
                ) from exc
            projection.apply(record, scope, row.sequence)
        cursor = rows[-1].sequence
    return projection


def project_task(store: LocalEventStore, scope: ProjectScope, package_id: str) -> TaskState | None:
    """Read state through one committed head for a caller with authorized scope."""
    return _project(store, scope, store.head_sequence(scope)).tasks.get(package_id)


class DurableScheduler:
    """Record scoped lease transitions. Qualified dispatch is a separate boundary."""

    def __init__(
        self,
        store: LocalEventStore,
        coordinator: Principal,
        roster: AuthorityRoster,
        limits: SchedulerLimits,
        *,
        allow_legacy_admission: bool = False,
    ) -> None:
        self._store = store
        self._roster = roster
        self._limits = limits
        self._allow_legacy_admission = allow_legacy_admission is True
        self._coordinator = coordinator
        self._scope = ProjectScope(
            tenant_id=coordinator.tenant_id, project_id=coordinator.project_id
        )
        self._require_role(coordinator, AuthorityRole.COORDINATOR)

    def inspect(self, package_id: str) -> TaskState | None:
        return project_task(self._store, self._scope, package_id)

    def _context_inputs(
        self, token: LeaseToken, authenticated: Principal, clock: Callable[[], datetime]
    ) -> FrozenPackageInputs:
        """Check the live execution lease around potentially long artifact verification."""
        self._check_worker(token, authenticated)

        def running() -> TaskState:
            snapshot = _project(self._store, self._scope, self._store.head_sequence(self._scope))
            if snapshot.coordinator != self._coordinator or snapshot.limits != self._limits:
                raise SchedulerError("The committed coordinator or scheduler limits changed.")
            return _require_lease(
                snapshot, snapshot.tasks.get(token.package_id), token, clock(), TaskPhase.RUNNING
            )

        task = running()
        if task.package.frozen_inputs is None:
            raise SchedulerError("Worker context requires an exact frozen package.")
        self._require_current_package(task.package, legacy_admission=False)
        running()
        return task.package.frozen_inputs

    def budget_accounting(self) -> BudgetAccounting:
        """Read project-wide dispatch usage under the persisted coordinator policy."""
        snapshot = _project(self._store, self._scope, self._store.head_sequence(self._scope))
        if self._limits.dispatch_budget is None or snapshot.limits not in (None, self._limits):
            raise SchedulerError("No matching dispatch budget policy is available.")
        if snapshot.coordinator not in (None, self._coordinator):
            raise SchedulerError("The caller differs from the committed coordinator.")
        return snapshot.ledger(self._limits.dispatch_budget).accounting()

    def plan(self, package: WorkPackage, *, now: datetime) -> TaskState:
        if package.scope != self._scope:
            raise SchedulerError("The work package is outside the coordinator's project scope.")
        package = WorkPackage.model_validate_json(package.model_dump_json())
        if package.dispatch_bounds is not None and self._limits.dispatch_budget is None:
            raise SchedulerError("Per-attempt dispatch bounds require a scheduler budget policy.")
        _check_clock(now)

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            if current is None:
                legacy = self._allow_legacy_admission and package.frozen_inputs is None
                self._require_current_package(package, legacy_admission=legacy)
                return TaskState(
                    package=package,
                    phase=TaskPhase.PLANNED,
                    revision=1,
                    updated_at=now,
                    legacy_admission=legacy,
                )
            if current.package != package:
                raise SchedulerError("The existing work package is immutable.")
            if package.frozen_inputs is not None:
                self._require_current_package(package, legacy_admission=False)
            return current

        return self._commit(package.package_id, self._coordinator, transition)

    def admit(
        self,
        package_id: str,
        *,
        reviewed_digest: str,
        live_admission_digest: str,
        now: datetime,
    ) -> TaskState:
        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            if task.phase not in (TaskPhase.PLANNED, TaskPhase.BLOCKED, TaskPhase.FAILED):
                raise SchedulerError("This task is outside an admissible phase.")
            if task.repair_verification_ref is not None:
                raise SchedulerError("This task requires a new exact repair approval.")
            if task.holds_resources or task.cancel_requested:
                raise SchedulerError("This task needs confirmed cleanup or cancellation.")
            if reviewed_digest != task.package.digest:
                raise SchedulerError("The reviewed work package digest does not match.")
            self._check_admission(task, live_admission_digest)
            _check_dependencies(task, snapshot)
            if task.generation >= self._limits.max_generations:
                raise SchedulerError("The work package exhausted its lease generations.")
            if task.package.budget_units > self._limits.max_reserved_units:
                raise SchedulerError("The work package exceeds schedule capacity.")
            return _advance(
                task,
                now,
                phase=TaskPhase.READY,
                lease=None,
                deadline=None,
                heartbeat_due_at=None,
                cleanup=None,
                reason=None,
                result_digest=None,
                evidence_ref=None,
                review_ref=None,
                stale_admission_digest=None,
                dispatch_reservation=None,
            )

        return self._commit(package_id, self._coordinator, transition)

    def checkpoint_stale_ready(
        self,
        package_id: str,
        *,
        authenticated: Principal,
        expected_revision: int,
        reviewed_digest: str,
        observed_digest: str,
        evidence_ref: str,
        now: datetime,
    ) -> TaskState:
        """Block a ready package after the coordinator independently re-resolves its inputs.

        A worker's failed acquisition or busy resource supplies no such observation. A
        changed package needs a new reviewed plan; an unchanged package can re-enter
        the queue if trusted admission inputs return to its original digest.
        """
        if authenticated != self._coordinator:
            raise SchedulerError("Only the bound coordinator can checkpoint admission drift.")

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            if (
                task.package.digest != reviewed_digest
                or observed_digest == task.package.admission_digest
            ):
                raise SchedulerError(
                    "The recheck does not identify this package and a changed admission."
                )
            if (
                task.phase is TaskPhase.BLOCKED
                and task.reason == "stale-admission"
                and task.revision == expected_revision + 1
                and task.stale_admission_digest == observed_digest
                and task.evidence_ref == evidence_ref
            ):
                return task
            if task.phase is not TaskPhase.READY or task.revision != expected_revision:
                raise SchedulerError(
                    "The ready revision changed before the stale-admission checkpoint."
                )
            return _advance(
                task,
                now,
                phase=TaskPhase.BLOCKED,
                reason="stale-admission",
                stale_admission_digest=observed_digest,
                evidence_ref=evidence_ref,
            )

        return self._commit(package_id, authenticated, transition)

    def revalidate_ready(
        self, package_id: str, *, authenticated: Principal, now: datetime
    ) -> TaskState:
        """Observe one package and checkpoint drift without altering unrelated work."""
        if authenticated != self._coordinator:
            raise SchedulerError("Only the bound coordinator can revalidate a package.")
        task = _require_task(self.inspect(package_id), now)
        observation = check_work_package(task.package, self._store.location[0])
        if observation.status == "legacy":
            raise SchedulerError(observation.reason)
        if observation.status == "current":
            from alveo.orchestration.runs import RunPlanningError, require_package_run

            try:
                require_package_run(self._store, task.package)
            except RunPlanningError as exc:
                observation = PackageFreshness("blocked", reason=str(exc))
            else:
                return task
        observed_digest = observation.current_digest or observation.observation_sha256
        evidence_ref = f"package-observation-{observation.observation_sha256}"
        if (
            task.phase is TaskPhase.BLOCKED
            and task.reason == "stale-admission"
            and task.stale_admission_digest == observed_digest
            and task.evidence_ref == evidence_ref
        ):
            return task
        return self.checkpoint_stale_ready(
            package_id,
            authenticated=authenticated,
            expected_revision=task.revision,
            reviewed_digest=task.package.digest,
            observed_digest=observed_digest,
            evidence_ref=evidence_ref,
            now=now,
        )

    def acquire(
        self,
        package_id: str,
        worker: Principal,
        *,
        expected_revision: int,
        live_admission_digest: str,
        deadline: datetime,
        now: datetime,
        preflight: Callable[[], None] | None = None,
        causation_id: str | None = None,
    ) -> LeaseToken:
        self._require_role(worker, AuthorityRole.EXECUTOR)
        _check_clock(now)
        _check_clock(deadline)
        if not now < deadline or deadline - now > timedelta(seconds=self._limits.max_lease_seconds):
            raise SchedulerError("The lease deadline is outside policy limits.")

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            if task.phase is not TaskPhase.READY or task.revision != expected_revision:
                raise SchedulerError("The ready task revision changed before lease acquisition.")
            if preflight is not None:
                preflight()
            self._check_admission(task, live_admission_digest)
            generation = task.generation + 1
            snapshot.require_repair_generation(task, generation)
            if task.repair_verification_ref is not None:
                budget = self._limits.dispatch_budget
                if budget is None or budget.deadline is None or deadline > budget.deadline:
                    raise SchedulerError(
                        "The repaired lease must end by the project budget deadline."
                    )
            frozen = task.package.frozen_inputs
            if frozen is not None and deadline - now > timedelta(
                seconds=frozen.request.timeout_seconds
            ):
                raise SchedulerError("The lease deadline exceeds the reviewed package timeout.")
            _check_dependencies(task, snapshot)
            if task.generation >= self._limits.max_generations:
                raise SchedulerError("The work package exhausted its lease generations.")
            self._check_capacity(snapshot, task, worker, now)
            token = LeaseToken(
                scope=self._scope,
                package_id=package_id,
                package_digest=task.package.digest,
                worker=worker,
                generation=generation,
            )
            return _advance(
                task,
                now,
                phase=TaskPhase.LEASED,
                generation=generation,
                lease=token,
                deadline=deadline,
                holds_resources=True,
            )

        state = self._commit(package_id, self._coordinator, transition, causation_id=causation_id)
        assert state.lease is not None
        return state.lease

    def record_start(
        self,
        token: LeaseToken,
        *,
        authenticated: Principal,
        live_admission_digest: str,
        now: datetime,
    ) -> TaskState:
        """Commit start admission before any dispatch by a separately qualified adapter."""
        self._check_worker(token, authenticated)

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_lease(snapshot, current, token, now, TaskPhase.LEASED)
            self._check_admission(task, live_admission_digest)
            _check_dependencies(task, snapshot)
            reservation = self._dispatch_reservation(
                snapshot, task, authenticated, token.generation, now
            )
            return _advance(
                task,
                now,
                deadline=_effective_lease_deadline(task, self._limits.dispatch_budget),
                dispatch_reservation=reservation,
                phase=TaskPhase.RUNNING,
                heartbeat_due_at=self._heartbeat(task, now),
            )

        # Order the final admission check and durable start against registry commits.
        frozen = _require_task(self.inspect(token.package_id), now).package.frozen_inputs
        if frozen is None:
            return self._commit(token.package_id, authenticated, transition)
        try:
            with _lock_project(Path(frozen.root)):
                return self._commit(token.package_id, authenticated, transition)
        except (BootstrapError, OSError) as exc:
            raise SchedulerError("The reviewed project registration is unavailable.") from exc

    def heartbeat(self, token: LeaseToken, *, authenticated: Principal, now: datetime) -> TaskState:
        self._check_worker(token, authenticated)

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_lease(snapshot, current, token, now, TaskPhase.RUNNING)
            return _advance(task, now, heartbeat_due_at=self._heartbeat(task, now))

        return self._commit(token.package_id, authenticated, transition)

    def submit_result(
        self,
        token: LeaseToken,
        *,
        authenticated: Principal,
        result_digest: str,
        evidence_ref: str,
        now: datetime,
    ) -> TaskState:
        self._check_worker(token, authenticated)

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_lease(snapshot, current, token, now, TaskPhase.RUNNING)
            return _advance(
                task,
                now,
                phase=TaskPhase.REVIEW,
                result_digest=result_digest,
                evidence_ref=evidence_ref,
            )

        return self._commit(token.package_id, authenticated, transition)

    def report_failure(
        self,
        token: LeaseToken,
        *,
        authenticated: Principal,
        evidence_ref: str,
        now: datetime,
    ) -> TaskState:
        self._check_worker(token, authenticated)

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_lease(snapshot, current, token, now, TaskPhase.RUNNING)
            return _advance(
                task,
                now,
                phase=TaskPhase.BLOCKED,
                reason="failure-pending",
                evidence_ref=evidence_ref,
            )

        return self._commit(token.package_id, authenticated, transition)

    def request_cancel(self, package_id: str, *, now: datetime) -> TaskState:
        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            if task.cancel_requested:
                return task
            if task.phase in (TaskPhase.ACCEPTED, TaskPhase.FAILED, TaskPhase.CANCELLED):
                raise SchedulerError("A terminal task cannot be cancelled.")
            if task.holds_resources and task.phase is not TaskPhase.LEASED:
                return _advance(
                    task,
                    now,
                    phase=TaskPhase.BLOCKED,
                    cancel_requested=True,
                    reason="cancel-pending",
                )
            return _advance(
                task,
                now,
                phase=TaskPhase.CANCELLED,
                cancel_requested=True,
                holds_resources=False,
                reason=None,
            )

        return self._commit(package_id, self._coordinator, transition)

    def expire(self, package_id: str, *, now: datetime) -> TaskState:
        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            if task.phase not in (TaskPhase.LEASED, TaskPhase.RUNNING) or not _expired(
                task, now, self._limits.dispatch_budget
            ):
                raise SchedulerError("The task does not have an expired active lease.")
            if (
                task.phase is TaskPhase.LEASED
                and task.generation < self._limits.max_generations
                and task.repair_verification_ref is None
            ):
                return _advance(
                    task,
                    now,
                    phase=TaskPhase.READY,
                    lease=None,
                    deadline=None,
                    holds_resources=False,
                )
            return _advance(
                task,
                now,
                phase=TaskPhase.BLOCKED,
                reason="lease-expired",
                holds_resources=task.phase is TaskPhase.RUNNING,
            )

        return self._commit(package_id, self._coordinator, transition)

    def confirm_cleanup(
        self,
        token: LeaseToken,
        *,
        evidence: CleanupEvidence,
        usage: BudgetUsage | None = None,
        now: datetime,
    ) -> TaskState:
        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            if task.lease != token:
                raise SchedulerError(
                    "Cleanup evidence does not match the recorded lease generation."
                )
            reservation = task.dispatch_reservation
            if usage is not None and reservation is None:
                raise SchedulerError("No dispatch reservation exists for this usage receipt.")
            receipt = usage or BudgetUsage()
            if not task.holds_resources:
                if task.cleanup == evidence and (
                    reservation is None or reservation.usage == receipt
                ):
                    return task
                raise SchedulerError("Cleanup or usage differs from the recorded settlement.")
            if task.phase not in (TaskPhase.REVIEW, TaskPhase.BLOCKED):
                raise SchedulerError("Cleanup evidence requires a review or blocked lease.")
            # Effect dispatch depends on the lease projection, so defer importing its journal.
            from alveo.orchestration.effects import EffectJournal

            if EffectJournal(self._store).has_unresolved_claim(token):
                raise SchedulerError("A confirmed cleanup cannot release an unresolved effect.")
            if reservation is not None:
                limits = self._limits.dispatch_budget
                if limits is None:
                    raise SchedulerError("The dispatch budget policy changed.")
                settled = snapshot.ledger(limits).settle(
                    reservation.demand.reservation_id, receipt, now=now
                )
                reservation = next(
                    item for item in settled.reservations if item.demand == reservation.demand
                )
            phase: TaskPhase = task.phase
            if task.cancel_requested:
                phase = TaskPhase.CANCELLED
            elif task.reason == "failure-pending":
                phase = TaskPhase.FAILED
            return _advance(
                task,
                now,
                phase=phase,
                holds_resources=False,
                cleanup=evidence,
                dispatch_reservation=reservation,
            )

        return self._commit(token.package_id, self._coordinator, transition)

    def accept(
        self,
        package_id: str,
        *,
        reviewer: Principal,
        result_digest: str,
        review_ref: str,
        live_admission_digest: str,
        now: datetime,
        verification: "AcceptanceProof | None" = None,
    ) -> TaskState:
        self._require_role(reviewer, AuthorityRole.REVIEWER)

        def transition(snapshot: _Projection, current: TaskState | None) -> TaskState:
            task = _require_task(current, now)
            self._check_admission(task, live_admission_digest)
            snapshot.require_repair_generation(task, task.generation)
            if task.repair_verification_ref is not None and verification is None:
                raise SchedulerError("This repaired task requires a current verification receipt.")
            replay = (
                verification is not None
                and task.phase is TaskPhase.ACCEPTED
                and task.review_ref == review_ref
            )
            if (
                (task.phase is not TaskPhase.REVIEW and not replay)
                or task.holds_resources
                or task.cleanup is None
                or task.result_digest != result_digest
                or task.lease is None
                or task.lease.worker == reviewer
            ):
                raise SchedulerError(
                    "Acceptance requires exact results, independent review and cleanup."
                )
            if verification is not None:
                from alveo.security.verification import (
                    VerificationError,
                    require_current_acceptance,
                )

                try:
                    require_current_acceptance(self, task, reviewer, verification)
                except VerificationError as exc:
                    raise SchedulerError(str(exc)) from exc
            if replay:
                return task
            return _advance(task, now, phase=TaskPhase.ACCEPTED, review_ref=review_ref)

        if verification is not None and review_ref != verification.event_id:
            raise SchedulerError("The review reference must be the exact verification receipt.")
        is_verification_ref = re.fullmatch(r"verification-[a-f0-9]{64}", review_ref) is not None
        initial = self.inspect(package_id)
        if initial is None:
            raise SchedulerError("The task was not found in this project.")
        frozen = initial.package.frozen_inputs
        if frozen is None:
            if verification is not None or is_verification_ref:
                raise SchedulerError("The verification receipt requires a frozen work package.")
            return self._commit(package_id, reviewer, transition)
        root = Path(frozen.root)
        try:
            with _lock_project(root):
                manifest, _, _ = registered_manifest(root)
                if verification is None and (
                    manifest.quality is not None
                    or frozen.risk == "high"
                    or is_verification_ref
                    or frozen.request.workspace is not None
                ):
                    raise SchedulerError("This task requires a current verification receipt.")
                return self._commit(
                    package_id,
                    reviewer,
                    transition,
                    causation_id=verification.event_id if verification is not None else None,
                )
        except (BootstrapError, OSError) as exc:
            raise SchedulerError("The reviewed project registration is unavailable.") from exc

    def _require_current_package(self, package: WorkPackage, *, legacy_admission: bool) -> None:
        try:
            require_admissible_package(
                self._store,
                package,
                legacy_authorized=self._allow_legacy_admission and legacy_admission,
            )
        except PackageError as exc:
            raise SchedulerError(str(exc)) from exc

    def _check_admission(self, task: TaskState, live_admission_digest: str) -> None:
        if task.package.admission_digest != live_admission_digest:
            raise SchedulerError("Current admission inputs differ from the reviewed package.")
        self._require_current_package(task.package, legacy_admission=task.legacy_admission)

    def _heartbeat(self, task: TaskState, now: datetime) -> datetime:
        deadline = _effective_lease_deadline(task, self._limits.dispatch_budget)
        assert deadline is not None
        return min(deadline, now + timedelta(seconds=self._limits.heartbeat_seconds))

    def _require_role(self, principal: Principal, role: AuthorityRole) -> None:
        if not self._roster.has_role(principal, role):
            raise SchedulerError("The authenticated identity does not hold the required role.")

    def _check_worker(self, token: LeaseToken, authenticated: Principal) -> None:
        if token.worker != authenticated or token.scope != self._scope:
            raise SchedulerError("The authenticated identity or scope does not match the lease.")
        self._require_role(authenticated, AuthorityRole.EXECUTOR)

    def _dispatch_reservation(
        self,
        snapshot: _Projection,
        task: TaskState,
        worker: Principal,
        generation: int,
        now: datetime,
    ) -> BudgetReservation | None:
        limits = self._limits.dispatch_budget
        if limits is None:
            return None
        bounds = task.package.dispatch_bounds or DispatchBounds()
        demand = BudgetDemand(
            **bounds.model_dump(),
            reservation_id=f"{task.package.digest}:{generation}",
            agent_id=hashlib.sha256(worker.actor_id.encode()).hexdigest(),
        )
        ledger = snapshot.ledger(limits)
        if len(ledger.reservations) >= 4096:
            raise SchedulerError("Dispatch reservation history reached the project limit.")
        return ledger.reserve(demand, now=now).reservations[-1]

    def _check_capacity(
        self, snapshot: _Projection, task: TaskState, worker: Principal, now: datetime
    ) -> None:
        held = [item for item in snapshot.tasks.values() if item.holds_resources]
        resources = {resource for item in held for resource in item.package.resources}
        remaining = self._limits.max_reserved_units - sum(
            item.package.budget_units for item in held
        )

        def fits(item: TaskState) -> bool:
            return (
                not resources.intersection(item.package.resources)
                and not any(
                    workspace_conflict(item.package.frozen_inputs, other.package.frozen_inputs)
                    for other in held
                )
                and item.package.budget_units <= remaining
            )

        if (
            len(held) >= self._limits.max_leases
            or not fits(task)
            or any(item.lease is not None and item.lease.worker == worker for item in held)
        ):
            raise SchedulerError("The worker, resource, or schedule capacity is reserved.")
        # This pure preview avoids pinning a lease that cannot currently dispatch.
        # The real reservation is committed atomically at record_start.
        self._dispatch_reservation(snapshot, task, worker, task.generation + 1, now)
        order = snapshot.ready_order[task.package.package_id]
        for item in snapshot.tasks.values():
            if (
                item.phase is not TaskPhase.READY
                or snapshot.ready_order[item.package.package_id] >= order
                or not fits(item)
            ):
                continue
            try:
                self._dispatch_reservation(snapshot, item, worker, item.generation + 1, now)
            except BudgetError:
                continue
            raise SchedulerError("An earlier eligible task is ready.")

    def _commit(
        self,
        package_id: str,
        actor: Principal,
        transition: Callable[[_Projection, TaskState | None], TaskState],
        *,
        causation_id: str | None = None,
    ) -> TaskState:
        for _ in range(_RETRIES):
            head = self._store.head_sequence(self._scope)
            snapshot = _project(self._store, self._scope, head)
            if snapshot.coordinator not in (None, self._coordinator):
                raise SchedulerError("The caller differs from the committed coordinator.")
            if snapshot.limits not in (None, self._limits):
                raise SchedulerError("Scheduler limits differ from the committed project limits.")
            current = snapshot.tasks.get(package_id)
            updated = transition(snapshot, current)
            if updated is current:
                return updated
            record = _Record(
                coordinator=self._coordinator,
                limits=self._limits,
                state=updated,
                transition=_task_transition(current, updated),
            )
            payload: dict[str, JsonValue] = record.model_dump(mode="json")
            try:
                _Record.model_validate_json(json.dumps(payload))
            except ValidationError as exc:
                raise SchedulerError("The resulting scheduler state is invalid.") from exc
            try:
                self._store.append(
                    self._scope,
                    EventInput(
                        event_id=f"scheduler-{uuid4().hex}",
                        actor_id=actor.actor_id,
                        kind=_KIND,
                        correlation_id=_STREAM,
                        causation_id=causation_id,
                        payload=payload,
                    ),
                    expected_sequence=head,
                )
                return updated
            except ConcurrentWrite:
                continue
        raise SchedulerError("The project journal changed during scheduler admission.")


def _check_clock(now: datetime) -> None:
    if now.tzinfo is None or now.utcoffset() is None:
        raise SchedulerError("Scheduler clock values require a timezone.")


def _require_task(current: TaskState | None, now: datetime) -> TaskState:
    if current is None:
        raise SchedulerError("The task was not found in this project.")
    _check_clock(now)
    if now < current.updated_at:
        raise SchedulerError("The scheduler clock predates the last recorded task transition.")
    return current


def _check_dependencies(task: TaskState, snapshot: _Projection) -> None:
    if any(
        (dependency := snapshot.tasks.get(dep_id)) is None
        or dependency.phase is not TaskPhase.ACCEPTED
        for dep_id in task.package.dependency_ids
    ):
        raise SchedulerError("A dependency is missing or has not been accepted.")


def _effective_lease_deadline(task: TaskState, budget: BudgetLimits | None) -> datetime | None:
    if task.repair_verification_ref is None or task.deadline is None:
        return task.deadline
    if budget is None or budget.deadline is None:
        return None
    return min(task.deadline, budget.deadline)


def _expired(task: TaskState, now: datetime, budget: BudgetLimits | None) -> bool:
    deadline = _effective_lease_deadline(task, budget)
    return (
        deadline is None
        or now >= deadline
        or (task.heartbeat_due_at is not None and now >= task.heartbeat_due_at)
    )


def _require_lease(
    snapshot: _Projection,
    current: TaskState | None,
    token: LeaseToken,
    now: datetime,
    phase: TaskPhase,
) -> TaskState:
    task = _require_task(current, now)
    if task.lease != token or not task.holds_resources or task.phase is not phase:
        raise SchedulerError("The lease generation or task phase is no longer active.")
    snapshot.require_repair_generation(task, token.generation)
    assert snapshot.limits is not None
    if _expired(task, now, snapshot.limits.dispatch_budget):
        raise SchedulerError("The lease deadline has expired.")
    return task


def _advance(task: TaskState, now: datetime, **changes: object) -> TaskState:
    return task.model_copy(update={"revision": task.revision + 1, "updated_at": now, **changes})
