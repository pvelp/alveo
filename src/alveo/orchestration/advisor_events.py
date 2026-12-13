"""Read-only coordinator reaction to committed scheduling and canonical input changes."""

import os
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import Field

from alveo.bootstrap.workspace import EmployeeSelection
from alveo.config.models import ConfigModel, RuntimeId, StableId
from alveo.domain.roles import SchemaV1
from alveo.orchestration.advisor import (
    AdvisorCapacity,
    AdvisorError,
    AdvisorInputDigests,
    AdvisorInputs,
    Count,
    Digest,
    ModelSettings,
    TeamProposal,
    Trigger,
    _benefit,
    _digest,
    _sum_estimates,
    propose,
)
from alveo.orchestration.budget import BudgetDemand, BudgetError
from alveo.orchestration.packages import (
    PackageError,
    require_admissible_package,
    workspace_conflict,
)
from alveo.orchestration.runs import _journal_id, _project
from alveo.orchestration.scheduler import (
    _KIND,
    _STREAM,
    SchedulerError,
    TaskPhase,
    _check_dependencies,
    _Projection,
    _Record,
    _task_transition,
)
from alveo.orchestration.workflow import CompiledWorkflow, Outcome
from alveo.security.policy import Principal
from alveo.storage import _DATABASE_NAME, LocalEventStore, ProjectScope, owner_storage_location


class AdvisorCheckpoint(ConfigModel):
    """A comparison hint for the next observation. This never approves a proposal."""

    schema_version: SchemaV1 = 1
    source: Digest
    head: Count
    inputs: AdvisorInputDigests
    completed: tuple[StableId, ...] = Field(max_length=128)
    failures: dict[StableId, Count] = Field(max_length=128)


class AdvisorUpdate(ConfigModel):
    checkpoint: AdvisorCheckpoint
    triggers: tuple[Trigger, ...]
    capacity: AdvisorCapacity
    proposal: TeamProposal | None


def _snapshot(
    events: LocalEventStore | None, scope: ProjectScope, head: int, bindings: Mapping[str, str]
) -> tuple[_Projection, dict[str, int], frozenset[Principal]]:
    snapshot = _Projection()
    failures: Counter[str] = Counter()
    workers: set[Principal] = set()
    if events is None:
        return snapshot, {}, frozenset()
    reverse = {value: name for name, value in bindings.items()}
    cursor = 0
    while cursor < head:
        rows = events.read_events(scope, after_sequence=cursor, correlation_id=_STREAM)
        if not rows:
            break
        for row in rows:
            if row.sequence > head or row.kind != _KIND or row.schema_version != 1:
                raise AdvisorError("Invalid or changing scheduler event stream.")
            record = _Record.model_validate_json(row.payload_json)
            package = record.state.package.package_id
            transition = _task_transition(snapshot.tasks.get(package), record.state)
            if record.transition is not None and record.transition != transition:
                raise AdvisorError("Invalid scheduler event transition.")
            snapshot.apply(record, scope, row.sequence)
            if record.state.lease is not None:
                workers.add(record.state.lease.worker)
            if transition == "agent.failed" and package in reverse:
                failures[reverse[package]] += 1
        cursor = rows[-1].sequence
    return snapshot, dict(failures), frozenset(workers)


def leased_workers(store: LocalEventStore, scope: ProjectScope, head: int) -> frozenset[Principal]:
    """Count every worker granted a lease, including superseded attempts."""
    return _snapshot(store, scope, head, {})[2]


def _capacity(
    base: AdvisorCapacity, snapshot: _Projection, now: datetime, historical_workers: int
) -> AdvisorCapacity:
    limits = snapshot.limits
    if limits is None:
        return base
    held = [task for task in snapshot.tasks.values() if task.holds_resources]
    active = max(base.active_agents, len(held))
    calls = base.remaining_calls
    total = base.max_total_agents
    parallel = min(base.max_parallel_agents, limits.max_leases)
    used = max(base.used_agents, historical_workers) if base.used_agents is not None else None
    if sum(t.package.budget_units for t in held) >= limits.max_reserved_units:
        calls = 0
    updates: dict[str, object] = {}
    budget = limits.dispatch_budget
    if budget is not None:
        ledger = snapshot.ledger(budget)
        accounting = ledger.accounting()
        if accounting.overruns or (budget.deadline is not None and now >= budget.deadline):
            calls = 0
        if budget.max_steps is not None:
            calls = min(calls, max(0, budget.max_steps - accounting.steps))
        if budget.rate is not None:
            taken = sum(
                (now - r.admitted_at) // timedelta(seconds=1) < budget.rate.window_seconds
                for r in ledger.reservations
            )
            calls = min(calls, max(0, budget.rate.max_dispatches - taken))
        if budget.max_concurrent_agents is not None:
            parallel = min(parallel, budget.max_concurrent_agents)
        if budget.max_total_agents is not None:
            total = min(total, budget.max_total_agents)
        if used is not None:
            used = max(used, accounting.total_agents)
        for name, ceiling, debit, scale in (
            ("remaining_tokens", budget.max_tokens, accounting.tokens.charged, 1),
            ("remaining_cost_micros", budget.max_cost_micros, accounting.cost_micros.charged, 1),
            ("remaining_seconds", budget.max_time_ms, accounting.time_ms.charged, 1000),
        ):
            if ceiling is None:
                continue
            if debit is None:
                calls = 0
                continue
            remaining = max(0, ceiling - debit) // scale
            current = getattr(base, name)
            updates[name] = min(remaining, current) if current is not None else remaining
    updates.update(
        max_parallel_agents=min(parallel, total),
        max_total_agents=total,
        remaining_calls=calls,
        active_agents=active,
        used_agents=max(used, active) if used is not None else None,
    )
    return AdvisorCapacity.model_validate({**base.model_dump(), **updates})


def _check_batch(
    proposal: TeamProposal,
    snapshot: _Projection,
    bindings: Mapping[str, str],
    overhead: int,
    now: datetime,
) -> TeamProposal:
    """Dry-run the proposed packages against real claims without reserving any resources."""
    limits = snapshot.limits
    if not limits or not proposal.workers:
        return proposal
    held = [t.package for t in snapshot.tasks.values() if t.holds_resources]
    ledger = snapshot.ledger(limits.dispatch_budget) if limits.dispatch_budget else None
    workers = []
    reasons = dict(proposal.restrictions)
    for worker in proposal.workers:
        if worker.step not in bindings:
            workers.append(worker)
            continue
        task = snapshot.tasks[bindings[worker.step]]
        package = task.package
        try:
            _check_dependencies(task, snapshot)
        except SchedulerError:
            reasons[worker.step] = ("scheduler-dependency",)
            continue
        if task.generation + worker.call_limit > limits.max_generations:
            reasons[worker.step] = ("scheduler-generations",)
            continue
        if any(
            set(package.resources).intersection(other.resources)
            or workspace_conflict(package.frozen_inputs, other.frozen_inputs)
            for other in held
        ):
            reasons[worker.step] = ("scheduler-shared-resource",)
            continue
        if (
            sum(item.budget_units for item in held) + package.budget_units
            > limits.max_reserved_units
        ):
            reasons[worker.step] = ("scheduler-units",)
            continue
        if ledger is not None and package.dispatch_bounds is not None:
            candidate = ledger
            try:
                for attempt in range(worker.call_limit):
                    demand = BudgetDemand(
                        **package.dispatch_bounds.model_dump(),
                        reservation_id=f"{package.digest}:{task.generation + attempt + 1}",
                    )
                    candidate = candidate.reserve(demand, now=now)
            except BudgetError as exc:
                reasons[worker.step] = (f"scheduler-{exc.constraint}",)
                continue
            ledger = candidate
        held.append(package)
        workers.append(worker)
    if len(workers) == len(proposal.workers):
        return proposal
    benefit = _benefit(tuple(workers), overhead)
    if benefit is None or not benefit.minimum_overlap_seconds:
        for worker in workers:
            reasons[worker.step] = ("parallel-benefit-insufficient",)
        workers = []
        benefit = None
    return TeamProposal.model_validate(
        {
            **proposal.model_dump(),
            "workers": tuple(workers),
            "restrictions": reasons,
            "state": "recommendation" if workers else "sequential-only",
            "recommended_estimate": _sum_estimates([w.estimate for w in workers]),
            "parallel_benefit": benefit,
        }
    )


def _changes(
    current: AdvisorCheckpoint, previous: AdvisorCheckpoint | None, request: bool
) -> tuple[Trigger, ...]:
    triggers: list[Trigger] = ["request"] if request else []
    if not previous or previous.source != current.source:
        return (*triggers, "attach", "planning")
    if previous.head > current.head:
        raise AdvisorError("The journal head is older than the advisor checkpoint.")
    if any(v >= 2 and v > previous.failures.get(k, 0) for k, v in current.failures.items()):
        triggers.append("repeated-failure")
    if set(current.completed) - set(previous.completed):
        triggers.append("completion")
    if previous.inputs.graph != current.inputs.graph:
        triggers.append("graph-change")
    if previous.inputs.canonical != current.inputs.canonical:
        triggers.append("backlog-change")
    if previous.inputs.capacity != current.inputs.capacity:
        triggers.append("budget-change")
    if not triggers and current.inputs != previous.inputs:
        triggers.append("planning")
    return tuple(triggers)


def observe_advisor(
    graph: CompiledWorkflow,
    inputs: AdvisorInputs,
    store: Path,
    *,
    bindings: Mapping[str, str],
    previous: AdvisorCheckpoint | None = None,
    employee: EmployeeSelection | None = None,
    request: bool = False,
    model_settings: Mapping[RuntimeId, ModelSettings] | None = None,
) -> AdvisorUpdate:
    """Refresh after notifications or on poll. Coalesce journal changes into current advice."""
    if inputs.project is None:
        raise AdvisorError("Select an owner-registered project for automatic recommendations.")
    bindings = dict(bindings)
    if len(set(bindings.values())) != len(bindings) or not bindings.keys() <= {
        s.id for s in graph.steps
    }:
        raise AdvisorError("Bind each observed scheduler package to one known workflow step.")
    if bindings.keys() & (
        inputs.outcomes.keys() | inputs.failed_attempts.keys() | set(inputs.active_steps)
    ):
        raise AdvisorError("The scheduler owns progress for bound steps.")
    project = _project(Path(inputs.project.root), provider=None)
    location = owner_storage_location(store)
    events = (
        LocalEventStore(location[0], create=False, expected_location=location)
        if os.path.lexists(location[0] / _DATABASE_NAME)
        else None
    )
    head = events.head_sequence(project.scope) if events else 0
    snapshot, failures, workers = _snapshot(events, project.scope, head, bindings)
    outcomes: dict[str, Outcome] = dict(inputs.outcomes)
    active = list(inputs.active_steps)
    stale = set()
    states = {}
    for name, key in bindings.items():
        task = snapshot.tasks.get(key)
        frozen = task.package.frozen_inputs if task else None
        if (
            task is None
            or events is None
            or frozen is None
            or frozen.root != str(project.root)
            or frozen.registration_instance != project.registration_instance
            or frozen.feature != inputs.project.feature
        ):
            raise AdvisorError("The bound package must belong to this registered feature.")
        states[name] = (key, task.phase, task.generation)
        if task.phase == TaskPhase.CANCELLED:
            outcomes[name] = "not-run"
        else:
            try:
                require_admissible_package(events, task.package)
            except PackageError:
                stale.add(name)
                outcomes[name] = "blocked"
                continue
            if task.phase == TaskPhase.ACCEPTED:
                outcomes[name] = "success"
            elif task.phase == TaskPhase.FAILED:
                outcomes[name] = "failure"
            elif task.phase in {TaskPhase.BLOCKED, TaskPhase.REVIEW}:
                outcomes[name] = "blocked"
            elif task.holds_resources:
                active.append(name)
    now = datetime.now(UTC)
    capacity = _capacity(inputs.capacity, snapshot, now, len(workers))
    observed = inputs.model_copy(
        update={
            "trigger": "request" if request else "planning",
            "previous": None,
            "capacity": capacity,
            "active_steps": tuple(active),
            "outcomes": outcomes,
            "failed_attempts": {**inputs.failed_attempts, **failures},
        }
    )
    proposal = propose(graph, observed, employee=employee, model_settings=model_settings)
    proposal = _check_batch(proposal, snapshot, bindings, inputs.policy.coordination_seconds, now)
    if stale:
        proposal = TeamProposal.model_validate(
            {
                **proposal.model_dump(),
                "restrictions": {
                    **proposal.restrictions,
                    **{name: ("scheduler-stale",) for name in sorted(stale)},
                },
            }
        )
    source = _digest([_journal_id(location), project.registration_instance, inputs.project.feature])
    digests = proposal.inputs.model_copy(
        update={
            "work": _digest([source, proposal.inputs.work, states, dict(proposal.restrictions)])
        }
    )
    checkpoint = AdvisorCheckpoint(
        source=source,
        head=head,
        inputs=digests,
        failures=failures,
        completed=tuple(
            sorted(name for name, val in outcomes.items() if val in {"success", "failure"})
        ),
    )
    triggers = _changes(checkpoint, previous, request)
    changed = tuple(
        name
        for name in AdvisorInputDigests.model_fields
        if not previous or getattr(previous.inputs, name) != getattr(digests, name)
    )
    if (
        owner_storage_location(store) != location
        or _project(project.root, provider=None) != project
        or (
            events.head_sequence(project.scope) != head
            if events
            else os.path.lexists(location[0] / _DATABASE_NAME)
        )
    ):
        raise AdvisorError("The project or the scheduler changed during observation.")
    return AdvisorUpdate(
        checkpoint=checkpoint,
        triggers=triggers,
        capacity=capacity,
        proposal=proposal.model_copy(
            update={
                "trigger": triggers[0],
                "inputs": digests,
                "changed_inputs": changed,
                "fingerprint": _digest(digests.model_dump(mode="json")),
                "operational_inputs": "scheduler-and-operator",
            }
        )
        if triggers
        else None,
    )
