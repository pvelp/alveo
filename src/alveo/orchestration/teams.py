"""Owner-local decisions, authorized scheduler leases and scoped retirement checkpoints."""

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel, RuntimeId, StableId
from alveo.domain.roles import SchemaV1
from alveo.orchestration.advisor import (
    AdvisorInputs,
    Digest,
    ModelRoute,
    ModelSettings,
    TeamProposal,
    _digest,
    _unordered,
    propose,
)
from alveo.orchestration.advisor_events import _snapshot as advisor_snapshot
from alveo.orchestration.advisor_events import observe_advisor
from alveo.orchestration.budget import BudgetUsage
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Board
from alveo.orchestration.runs import _journal_id, _project
from alveo.orchestration.scheduler import (
    _STREAM,
    CleanupEvidence,
    DurableScheduler,
    LeaseToken,
    TaskPhase,
    TaskState,
    _advance,
    _Projection,
    _require_task,
)
from alveo.orchestration.workflow import CompiledWorkflow
from alveo.orchestration.workspace_scope import _inside
from alveo.security.approvals import (
    ApprovalGrant,
    ApprovalLedger,
    EffectAuthority,
    EffectIntent,
    _approval_id,
    _require_live_grant,
)
from alveo.security.authority import AuthorityRole
from alveo.security.policy import Action, GateKind, PolicyScope, Principal, Resource
from alveo.storage import (
    _DATABASE_NAME,
    EventInput,
    LocalEventStore,
    ProjectScope,
    StorageLocation,
    owner_storage_location,
)

type Decision = Literal["approve-all", "partial", "reject", "defer"]
_KIND = "team.decision"
_OWNER = "local-team-owner"


class _Choice(ConfigModel):
    schema_version: SchemaV1 = 1
    proposal: Digest
    action: Decision
    approved_steps: tuple[StableId, ...]
    previous: Digest | None

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))


def _selected_steps(
    workers: tuple[str, ...], action: Decision, selected: tuple[str, ...]
) -> tuple[str, ...]:
    if action == "partial":
        names = set(selected)
        if not names or len(names) != len(selected) or not names < set(workers):
            raise ValueError("Select a nonempty proper subset of proposed steps without repeats.")
        return tuple(step for step in workers if step in names)
    if selected:
        raise ValueError("Use --step only for a partial decision.")
    return workers if action == "approve-all" else ()


def _history(
    location: StorageLocation, scope: ProjectScope, stream: str, workers: tuple[str, ...]
) -> _Choice | None:
    if not os.path.lexists(location[0] / _DATABASE_NAME):
        return None
    journal = LocalEventStore(location[0], create=False, expected_location=location)
    # A proposal allows one final decision, optionally preceded by a deferral.
    events = journal.read_events(scope, correlation_id=stream, limit=3)
    current = None
    for event in events:
        try:
            choice = _Choice.model_validate_json(event.payload_json)
            selected = choice.approved_steps if choice.action == "partial" else ()
            if (
                event.kind != _KIND
                or event.actor_id != _OWNER
                or event.schema_version != 1
                or event.event_id != choice.digest
                or choice.proposal != stream
                or choice.approved_steps != _selected_steps(workers, choice.action, selected)
                or choice.previous != event.causation_id
                or choice.previous != (current.digest if current else None)
                or (current is not None and (current.action != "defer" or choice.action == "defer"))
            ):
                raise ValueError
        except ValueError:
            raise ValueError("The recorded team decision cannot be verified.") from None
        current = choice
    return current


def _report(proposal: TeamProposal, choice: _Choice, *, recorded: bool) -> dict[str, object]:
    result: dict[str, object] = {
        "status": "recorded" if recorded else "preview",
        "fingerprint": proposal.fingerprint,
        "digest": choice.digest,
        "action": choice.action,
        "approved_steps": list(choice.approved_steps),
        "sequential_steps": [
            step for step in proposal.sequential_order if step not in choice.approved_steps
        ],
        "sequential_requires_dependency_checks": True,
        "granted_permissions": [],
    }
    if not recorded:
        result["proposal"] = proposal.model_dump(mode="json")
    return result


def _proposal_stream(proposal: TeamProposal, location: StorageLocation) -> str:
    return _digest(
        {
            "kind": _KIND,
            "journal": _journal_id(location),
            "fingerprint": proposal.fingerprint,
            "workers": [_unordered(worker.model_dump(mode="json")) for worker in proposal.workers],
            "sequential_order": proposal.sequential_order,
        }
    )


def _rebuild(
    graph: CompiledWorkflow,
    inputs: AdvisorInputs,
    store: Path,
    bindings: Mapping[str, str] | None,
    model_settings: Mapping[RuntimeId, ModelSettings] | None,
) -> TeamProposal:
    if bindings is None:
        return propose(
            graph, inputs.model_copy(update={"previous": None}), model_settings=model_settings
        )

    update = observe_advisor(
        graph,
        inputs,
        store,
        bindings=bindings,
        request=inputs.trigger == "request",
        model_settings=model_settings,
    )
    if update.proposal is None:
        raise ValueError("No current scheduler proposal is available.")
    return update.proposal


def team_decision(
    graph: CompiledWorkflow,
    inputs: AdvisorInputs,
    store: Path,
    *,
    action: Decision | None = None,
    selected: tuple[str, ...] = (),
    approval: str | None = None,
    bindings: Mapping[str, str] | None = None,
    model_settings: Mapping[RuntimeId, ModelSettings] | None = None,
) -> dict[str, object]:
    """Rebuild the current scoped recommendation before inspecting or confirming a choice."""
    if action is None and (selected or approval is not None):
        raise ValueError("Select a decision action before supplying steps or approval.")
    # Use the journal for suppression. Operator-provided prior digests are only advisory.
    proposal = _rebuild(graph, inputs, store, bindings, model_settings)
    binding = proposal.scope
    if binding is None:
        raise ValueError("Team decisions require an owner-registered project in the inputs.")
    if proposal.state != "recommendation" or not proposal.workers:
        raise ValueError("This workflow has no eligible worker proposal to decide.")
    workers = tuple(item.step for item in proposal.workers)
    location = owner_storage_location(store)
    stream = _proposal_stream(proposal, location)
    root = Path(binding.root)
    with _lock_project(root):
        project = _project(root, provider=None)
        if (
            project.registration_instance != binding.registration_instance
            or project.registration_digest != binding.registration_sha256
        ):
            raise ValueError("The project registration changed during proposal review.")
        current = _history(location, project.scope, stream, workers)
        if action is None:
            if current is None:
                return {"status": "pending", "proposal": proposal.model_dump(mode="json")}
            return _report(proposal, current, recorded=True)
        approved = _selected_steps(workers, action, selected)
        if current and current.action == action and current.approved_steps == approved:
            if approval is not None and current.digest != approval:
                raise ValueError("The decision approval differs from the recorded choice.")
            return _report(proposal, current, recorded=True)
        if current and current.action != "defer":
            raise ValueError("This proposal already has a final decision.")
        choice = _Choice(
            proposal=stream,
            action=action,
            approved_steps=approved,
            previous=current.digest if current else None,
        )
        if approval is None:
            return _report(proposal, choice, recorded=False)
        if approval != choice.digest:
            raise ValueError("The decision or proposal changed. Review the current preview.")
        journal = LocalEventStore(store, expected_location=location)
        journal.append(
            project.scope,
            EventInput(
                event_id=choice.digest,
                actor_id=_OWNER,
                kind=_KIND,
                correlation_id=stream,
                causation_id=choice.previous,
                payload=choice.model_dump(mode="json"),
            ),
        )
        return _report(proposal, choice, recorded=True)


@dataclass(frozen=True, slots=True)
class WorkerAssignment:
    """One exact appointment. The scheduler still controls admission and start."""

    step: str
    mode: str
    proposal: str
    decision: str | None
    package_id: str
    package_sha256: str
    admission_sha256: str
    worker: Principal
    revision: int
    deadline: datetime
    model_route: ModelRoute | None = None

    def intent(self, policy_revision: str) -> EffectIntent:
        fields = asdict(self)
        if self.model_route is None:
            del fields["model_route"]
        else:
            fields["model_route"] = self.model_route.model_dump(mode="json")
        payload = _digest({**fields, "deadline": self.deadline.astimezone(UTC).isoformat()})
        slot = _digest(["team-worker-v1", self.proposal, self.step])
        resource = Resource(
            tenant_id=self.worker.tenant_id,
            project_id=self.worker.project_id,
            object_id=slot,
            version=payload,
            audience="internal",
        )
        return EffectIntent(
            scope=PolicyScope(
                self.worker, resource, Action(capability="team", operation=self.mode)
            ),
            effect_key=slot,
            target_account=self.worker.project_id,
            payload_digest=payload,
            preview_digest=payload,
            context_revision=self.proposal,
            policy_revision=policy_revision,
        )


def preview_assignment(
    scheduler: DurableScheduler,
    graph: CompiledWorkflow,
    inputs: AdvisorInputs,
    *,
    step: str,
    package_id: str,
    worker: Principal,
    deadline: datetime,
    bindings: Mapping[str, str] | None = None,
    model_settings: Mapping[RuntimeId, ModelSettings] | None = None,
) -> WorkerAssignment:
    """Bind the owner selection and worker to an admitted, file-scoped package."""
    scheduler._require_role(worker, AuthorityRole.EXECUTOR)
    if bindings is not None and bindings.get(step) != package_id:
        raise ValueError("The workflow step must select its reviewed scheduler package.")
    proposal = _rebuild(graph, inputs, scheduler._store.location[0], bindings, model_settings)
    binding = proposal.scope
    candidate = next((item for item in proposal.workers if item.step == step), None)
    if binding is None or proposal.state != "recommendation" or candidate is None:
        raise ValueError("The workflow has no current scoped recommendation for this step.")
    store, scope = scheduler._store, scheduler._scope
    stream = _proposal_stream(proposal, store.location)
    choice = _history(store.location, scope, stream, tuple(item.step for item in proposal.workers))
    if (choice is None and inputs.policy.mode != "automatic") or (
        choice is not None and step not in choice.approved_steps
    ):
        raise ValueError("The current team decision does not permit this worker.")
    state, _, used = advisor_snapshot(store, scope, store.head_sequence(scope), {})
    task = state.tasks.get(package_id)
    if task is None or task.phase != TaskPhase.READY or task.package.frozen_inputs is None:
        raise ValueError("A ready frozen package is required for team assignment.")
    frozen = task.package.frozen_inputs
    workspace = frozen.request.workspace
    if (
        frozen.root != binding.root
        or frozen.feature != binding.feature
        or frozen.registration_instance != binding.registration_instance
        or frozen.registration_sha256 != binding.registration_sha256
        or workspace is None
        or deadline.utcoffset() is None
        or deadline <= task.updated_at
    ):
        raise ValueError("The worker package differs from the reviewed scope.")
    if any(
        not any(_inside(repo.relative(name), path) for path in candidate.write_paths)
        for repo in workspace.repositories
        for name in repo.writes
    ):
        raise ValueError("The requested files exceed the recommended write scope.")
    contracts = {(r.path, r.sha256) for r in frozen.refs if r.role == "contract"}
    if any(
        (item.pin.path, item.pin.sha256) not in contracts
        for item in binding.contracts
        if item.pin.id in candidate.contracts
    ) or any(f"migration:{item}" not in task.package.resources for item in candidate.migrations):
        raise ValueError("Worker contract or migration claims are missing.")
    held = sum(row.holds_resources for row in state.tasks.values())
    if (
        held >= inputs.capacity.max_parallel_agents
        or len(used | {worker}) > inputs.capacity.max_total_agents
    ):
        raise ValueError("The committed assignment count exceeds the team limits.")
    scheduler._require_current_package(task.package, legacy_admission=False)
    return WorkerAssignment(
        step,
        inputs.policy.mode,
        stream,
        choice.digest if choice else None,
        package_id,
        task.package.digest,
        task.package.admission_digest,
        worker,
        task.revision,
        deadline,
        candidate.model_route,
    )


def _require_unused_slot(scheduler: DurableScheduler, slot: str) -> None:
    # Each committed lease is itself the receipt. A failed capacity check consumes no slot.
    store, scope = scheduler._store, scheduler._scope
    issued = store.read_events(scope, correlation_id=slot, kinds=("approval.issued",), limit=129)
    if len(issued) > 128:
        raise ValueError("Too many approval attempts for one assignment.")
    identifiers = {item.event_id for item in issued}
    cursor = 0
    head = store.head_sequence(scope)
    while cursor < head:
        rows = store.read_events(scope, correlation_id=_STREAM, after_sequence=cursor)
        if not rows:
            break
        if any(row.causation_id in identifiers for row in rows):
            raise ValueError("This proposal step already obtained a worker lease.")
        cursor = rows[-1].sequence


def assign_worker(
    scheduler: DurableScheduler,
    graph: CompiledWorkflow,
    inputs: AdvisorInputs,
    preview: WorkerAssignment,
    *,
    grant: ApprovalGrant,
    authority: EffectAuthority,
    now: datetime,
    bindings: Mapping[str, str] | None = None,
    model_settings: Mapping[RuntimeId, ModelSettings] | None = None,
) -> LeaseToken:
    """Consume one approved assignment slot with the scheduler's journal head check."""

    def preflight() -> None:
        current = preview_assignment(
            scheduler,
            graph,
            inputs,
            step=preview.step,
            package_id=preview.package_id,
            worker=preview.worker,
            deadline=preview.deadline,
            bindings=bindings,
            model_settings=model_settings,
        )
        if current != preview or authority.roster != scheduler._roster:
            raise ValueError("A current reviewed assignment and authority roster are required.")
        intent = current.intent(authority.policy.revision)
        _require_live_grant(intent, current.worker, grant, authority, now)
        if not any(
            item.kind == GateKind.TEAM_EXPANSION
            for item in authority.policy.effect_gates(intent.scope)
        ):
            raise ValueError("A team expansion gate is required.")
        ledger = ApprovalLedger(scheduler._store)
        ledger._require_issued(grant, scheduler._scope)
        ledger._require_unrevoked(grant, scheduler._scope)
        ledger._require_gates(grant, authority)
        _require_unused_slot(scheduler, intent.effect_key)

    return scheduler.acquire(
        preview.package_id,
        preview.worker,
        expected_revision=preview.revision,
        live_admission_digest=preview.admission_sha256,
        deadline=preview.deadline,
        now=now,
        preflight=preflight,
        causation_id=_approval_id("issued", grant),
    )


def retire_worker(
    scheduler: DurableScheduler,
    token: LeaseToken,
    *,
    authenticated: Principal,
    checkpoint_sha256: str,
    now: datetime,
    cleanup: CleanupEvidence | None = None,
    usage: BudgetUsage | None = None,
) -> TaskState:
    """Archive a trusted checkpoint reference before fencing a specific lease generation.

    The scheduler retains the immutable package and context references. A running
    worker continues to hold its resources until termination and settlement.
    """
    if authenticated != scheduler._coordinator or token.scope != scheduler._scope:
        raise ValueError("Only the committed coordinator may retire a scoped worker.")
    if usage is not None and cleanup is None:
        raise ValueError("Usage settlement requires cleanup evidence.")
    checkpoint = TypeAdapter(Digest).validate_python(checkpoint_sha256)
    archive = _digest(["team-handoff-v1", token.model_dump(mode="json"), checkpoint])

    def fence(snapshot: _Projection, current: TaskState | None) -> TaskState:
        task = _require_task(current, now)
        if (
            task.lease != token
            or task.package.frozen_inputs is None
            or task.package.digest != token.package_digest
        ):
            raise ValueError("The worker lease changed before retirement.")
        if task.cancel_requested:
            if task.evidence_ref != archive:
                raise ValueError("The recorded handoff differs from this checkpoint.")
            return task
        if task.phase not in (TaskPhase.LEASED, TaskPhase.RUNNING):
            raise ValueError("Retirement requires an active worker.")
        if task.phase == TaskPhase.LEASED and cleanup is not None:
            raise ValueError("An unstarted lease needs no termination receipt.")
        # Exact idempotent append also rejects a foreign handoff using the same ID.
        # Its first commit advances the head, so the scheduler rechecks this token
        # and the cancellation preconditions before committing the actual fence.
        scheduler._store.append(
            token.scope,
            EventInput(
                kind="team.handoff",
                event_id=archive,
                actor_id=authenticated.actor_id,
                correlation_id=task.package.run_id,
                causation_id=task.package.run_id,
                payload={
                    "package_sha256": token.package_digest,
                    "context_sha256": task.package.frozen_inputs.digest,
                    "generation": token.generation,
                    "worker": token.worker.actor_id,
                    "checkpoint_sha256": checkpoint,
                },
            ),
        )
        running = task.phase == TaskPhase.RUNNING
        return _advance(
            task,
            now,
            phase=TaskPhase.BLOCKED if running else TaskPhase.CANCELLED,
            cancel_requested=True,
            holds_resources=running,
            reason="cancel-pending" if running else None,
            evidence_ref=archive,
        )

    task = scheduler._commit(token.package_id, authenticated, fence, causation_id=archive)
    if cleanup is None:
        return task
    return scheduler.confirm_cleanup(token, evidence=cleanup, usage=usage, now=now)


def demonstrated_profiles(board: Board) -> dict[str, dict[str, int]]:
    """Count prior independently checked work by exact bound employee and test profile."""
    profiles: dict[str, dict[str, int]] = {}
    for token, attempt in board.attempts.items():
        job = attempt.job
        reviewer = board.members.get(board.review_role(job))
        if (
            not job.code
            or not job.thread
            or job.thread != board.members.get(job.role)
            or job.thread == reviewer
            or attempt.replacement
            or attempt.stopped
            or board.groups.get(token) in board.stopped
            or not attempt.test
            or attempt.test.state != "passed"
            or not attempt.test.tests
            or not attempt.review
            or attempt.review.state != "approve"
            or not reviewer
            or attempt.review.thread != reviewer
            or not attempt.integration
            or attempt.integration.state != "passed"
            or not attempt.integration.tests
        ):
            continue
        counts = profiles.setdefault(job.code.scope.profile, {})
        counts[job.role] = counts.get(job.role, 0) + 1
    return profiles


def reassignment(log: ChatLog, board: Board, feature: str, task: str) -> dict[str, object] | None:
    """Suggest one bound specialist after a confirmed standalone author failure."""
    from alveo.orchestration.chat_delivery import REVIEWER, _source
    from alveo.orchestration.chat_routing import specialties

    last = next(
        (r for r in reversed(board.results) if r["feature"] == feature and r["task"] == task),
        None,
    )
    if not last or last["state"] != "failed" or board.pending:
        return None
    token = str(last["token"])
    group = board.groups.get(token)
    if not group or group not in board.stopped:
        return None
    claim = board.grants[group]
    grant = claim.grant
    if not grant or grant.itinerary or len(claim.pending) != 1:
        return None
    job = claim.pending[0]
    if (
        job.token != token
        or not job.code
        or job.code.stage != "change"
        or job.code.failure
        or board.members.get(job.role) != job.thread
        or board.members.get(REVIEWER) != grant.reviewer
        or not job.parent
        or log.cancelled(job.parent)
    ):
        return None
    try:
        brief, _ = _source(log, log.location[0], job)
    except (ValueError, OSError):
        return None
    candidates = [
        role
        for role in specialties(brief.decode())
        if role not in ("lead", REVIEWER, job.role)
        and board.members.get(role) not in (None, job.thread, grant.reviewer, board.coordinator)
    ]
    if len(candidates) != 1:
        return None
    return {
        "task": task,
        "previous": job.role,
        "role": candidates[0],
        "approval_required": True,
        "authorized": False,
    }


def staffing_status(board: Board) -> dict[str, list[str]]:
    """Only terminal reports release assignment slots. Roster bindings stay intact."""
    assigned = {
        job.role
        for claim in board.grants.values()
        if claim.grant and claim.grant.samples
        for job in claim.pending
    }
    held = {job.role for job in board.pending.values()} & assigned
    return {"held": sorted(held), "released": sorted(assigned - held)}
