from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from test_leases_and_cancel import COORDINATOR, LIMITS, NOW, PACKAGE, REVIEWER, ROSTER, WORKER
from test_package_staleness import FEATURE, _checkout, _request, _scheduler

from alveo.orchestration.budget import BudgetLimits, DispatchBounds
from alveo.orchestration.convergence import (
    ConvergenceError,
    RepairEvidence,
    approve_repair,
    record_repair,
)
from alveo.orchestration.runs import cancel_run, enqueue_run, plan_work_package
from alveo.orchestration.scheduler import (
    CleanupEvidence,
    DurableScheduler,
    SchedulerError,
    TaskPhase,
    _Record,
)
from alveo.security.approvals import EffectAuthority
from alveo.security.authority import AuthorityAssignment, AuthorityRole, IdentityKind
from alveo.security.policy import (
    Action,
    Disposition,
    GateDeclaration,
    GateKind,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Principal,
)
from alveo.security.verification import (
    AcceptanceProfile,
    AcceptanceProof,
    ArtifactPin,
    CheckProfile,
    VerificationTarget,
    verify_acceptance,
)
from alveo.storage import EventInput, LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def _review(tmp_path: Path, *, attempts: int = 2, steps: int = 2):
    package = PACKAGE.model_copy(update={"dispatch_bounds": DispatchBounds(time_ms_bound=10)})
    limits = LIMITS.model_copy(
        update={
            "max_generations": attempts,
            "dispatch_budget": BudgetLimits(max_steps=steps, deadline=NOW + timedelta(seconds=5)),
        }
    )
    store = LocalEventStore(tmp_path)
    scheduler = DurableScheduler(store, COORDINATOR, ROSTER, limits, allow_legacy_admission=True)
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    token = scheduler.acquire(
        package.package_id,
        WORKER,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=5),
        now=NOW,
    )
    scheduler.record_start(
        token, authenticated=WORKER, live_admission_digest=package.admission_digest, now=NOW
    )
    scheduler.submit_result(
        token, authenticated=WORKER, result_digest="c" * 64, evidence_ref="worker-pass", now=NOW
    )
    task = scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="no-effects"),
        now=NOW,
    )
    review = RepairEvidence(
        task_revision=task.revision,
        result_digest="c" * 64,
        admission_digest=package.admission_digest,
        evidence_ref="independent-check",
        checkpoint_ref="bounded-artifacts",
        verdict="failed",
        confirmed_gaps=("contract-check",),
    )
    return store, scheduler, task, review


@pytest.mark.parametrize(
    ("attempts", "steps", "delay", "reason"),
    [(1, 2, 0, "attempts"), (2, 1, 0, "steps"), (2, 2, 5, "deadline")],
)
def test_exhaustion_persists_checkpoint_and_keeps_canonical_task_open(
    tmp_path: Path, attempts: int, steps: int, delay: int, reason: str
) -> None:
    store, scheduler, task, review = _review(tmp_path, attempts=attempts, steps=steps)
    now = NOW + timedelta(seconds=delay)
    receipt = record_repair(
        scheduler,
        task.package.package_id,
        REVIEWER,
        review,
        live_admission_digest=task.package.admission_digest,
        now=now,
    )
    assert receipt.decision == "escalate"
    assert receipt.blocker == reason
    durable = LocalEventStore(tmp_path, create=False).get_event(
        task.package.scope, receipt.event_id
    )
    assert durable is not None
    assert "bounded-artifacts" in durable.payload_json
    assert "independent-check" in durable.payload_json
    assert scheduler.inspect(task.package.package_id).phase is TaskPhase.REVIEW
    assert (
        record_repair(
            scheduler,
            task.package.package_id,
            REVIEWER,
            review,
            live_admission_digest=task.package.admission_digest,
            now=now,
        )
        == receipt
    )
    assert store.head_sequence(task.package.scope) == durable.sequence


def test_repair_respects_live_admission_review_authority_and_confirmed_gap(tmp_path: Path) -> None:
    _, scheduler, task, review = _review(tmp_path)
    package_id = task.package.package_id
    with pytest.raises(ConvergenceError, match="reviewer"):
        record_repair(
            scheduler,
            package_id,
            WORKER,
            review,
            live_admission_digest=task.package.admission_digest,
            now=NOW,
        )
    with pytest.raises(ConvergenceError, match="admission|requirements"):
        record_repair(
            scheduler,
            package_id,
            REVIEWER,
            review.model_copy(update={"admission_digest": "d" * 64}),
            live_admission_digest=task.package.admission_digest,
            now=NOW,
        )
    with pytest.raises(ConvergenceError, match="admission|requirements"):
        record_repair(
            scheduler,
            package_id,
            REVIEWER,
            review,
            live_admission_digest="e" * 64,
            now=NOW,
        )
    result = record_repair(
        scheduler,
        package_id,
        REVIEWER,
        review,
        live_admission_digest=task.package.admission_digest,
        now=NOW,
    )
    assert result.decision == "propose-repair"
    assert result.evidence.confirmed_gaps == ("contract-check",)
    assert scheduler.inspect(package_id).phase is TaskPhase.REVIEW


def test_clarification_persists_a_checkpoint_without_approving_a_result(tmp_path: Path) -> None:
    _, scheduler, task, review = _review(tmp_path)
    clarification = review.model_copy(update={"verdict": "clarification", "confirmed_gaps": ()})
    result = record_repair(
        scheduler,
        task.package.package_id,
        REVIEWER,
        clarification,
        live_admission_digest=task.package.admission_digest,
        now=NOW,
    )
    assert result.decision == "escalate"
    assert result.blocker == "clarification"


def _sealed(root: Path, *, attempts: int = 2):
    directory = _checkout(root)
    package = plan_work_package(root, FEATURE, "T001", directory, _request("accounts"))
    enqueue_run(root, FEATURE, "T001", directory, package.run_id)
    original, coordinator, worker, reviewer, roster = _scheduler(directory, package.scope)
    owner = next(
        item.principal for item in roster.assignments if item.role is AuthorityRole.HUMAN_APPROVER
    )
    release = Principal(
        actor_id="release", tenant_id=package.scope.tenant_id, project_id=package.scope.project_id
    )
    roster = replace(
        roster,
        assignments=(
            *roster.assignments,
            AuthorityAssignment(release, AuthorityRole.RELEASE, IdentityKind.SERVICE),
        ),
    )
    limits = original._limits.model_copy(
        update={
            "max_generations": attempts,
            "dispatch_budget": BudgetLimits(
                max_steps=attempts, deadline=NOW + timedelta(seconds=30)
            ),
        }
    )
    scheduler = DurableScheduler(original._store, coordinator, roster, limits)
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    result = ArtifactPin(path="result.md", sha256=sha256(b"result").hexdigest())
    (root / result.path).write_bytes(b"result")
    (root / "expected-test.json").write_bytes(b"failure")
    return scheduler, ready, worker, reviewer, owner, release, result


def _complete(scheduler, ready, worker, result):
    package = ready.package
    token = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=10),
        now=NOW,
    )
    scheduler.record_start(
        token, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    scheduler.submit_result(
        token,
        authenticated=worker,
        result_digest=result.sha256,
        evidence_ref="result-observed",
        now=NOW,
    )
    return scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="no-effects"),
        now=NOW,
    )


def _policy(*rules: PolicyRule) -> PolicyContext:
    return PolicyContext(
        revision="policy-1",
        platform=rules,
        user_org=rules,
        project=rules,
        role=rules,
        skills_powers=rules,
        task=rules,
    )


def _assessment(
    scheduler, review, reviewer, release, result, *, outcome="pass", previous=None, now=NOW
):
    package = review.package
    profile = AcceptanceProfile(
        target=VerificationTarget(
            package_id=package.package_id,
            package_sha256=package.digest,
            task_revision=review.revision,
            admission_sha256=package.admission_digest,
            result=result,
        ),
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(
                id="check",
                method="sha256",
                artifact=ArtifactPin(path="expected-test.json", sha256=sha256(b"pass").hexdigest()),
            ),
        ),
    )
    intent = profile.intent(release, package.scope, policy_revision="policy-1")
    resource = intent.scope.resource
    rules = (
        PolicyRule(
            "accept",
            intent.scope,
            Disposition.NEEDS_APPROVAL,
            (
                GateDeclaration("independent", GateKind.INDEPENDENT_REVIEW),
                GateDeclaration("check", GateKind.HARD_SECURITY_CONTROL),
            ),
        ),
        PolicyRule(
            "review",
            PolicyScope(reviewer, resource, Action(capability="verification", operation="review")),
            Disposition.ALLOW,
        ),
    )
    authority = EffectAuthority(
        roster=scheduler._roster,
        policy=_policy(*rules),
        resource=resource,
        action=intent.scope.action,
        target_account=intent.target_account,
        context_revision=intent.context_revision,
        execution_role=AuthorityRole.RELEASE,
    )
    receipt = verify_acceptance(
        scheduler,
        reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome=outcome,
        expected_previous=previous,
        now=now,
    )
    return receipt, AcceptanceProof(
        event_id=receipt.event_id, profile=profile, intent=intent, authority=authority
    )


def _approve(scheduler, reviewer, owner, proof, *, now=NOW):
    action = Action(capability="verification", operation="repair")
    resource = replace(proof.intent.scope.resource, version=proof.event_id)
    policy = _policy(
        PolicyRule("retry", PolicyScope(owner, resource, action), Disposition.ALLOW, ())
    )
    return approve_repair(scheduler, reviewer, owner, proof, approval_policy=policy, now=now)


def test_verified_repair_queues_once_then_requires_new_lease_and_receipt(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path)
    package = first.package
    original = _complete(scheduler, first, worker, pin)
    failed, proof = _assessment(scheduler, original, reviewer, release, pin)
    assert failed.repair == "review-repair"
    queued = _approve(scheduler, reviewer, owner, proof)
    assert queued.phase is TaskPhase.READY and queued.generation == original.generation
    assert queued.lease is None and queued.cleanup is None and queued.result_digest is None
    assert queued.repair_verification_ref == failed.event_id
    events = scheduler._store
    head = events.head_sequence(package.scope)
    assert (
        events.read_events(package.scope, after_sequence=head - 1)[0].causation_id
        == failed.event_id
    )
    assert _approve(scheduler, reviewer, owner, proof) == queued
    assert events.head_sequence(package.scope) == head
    assert events.get_event(package.scope, failed.source_event_id) is not None
    (tmp_path / "expected-test.json").write_bytes(b"pass")
    repaired = _complete(scheduler, queued, worker, pin)
    assert repaired.generation == original.generation + 1
    with pytest.raises(SchedulerError, match="requires a current verification"):
        scheduler.accept(
            package.package_id,
            reviewer=reviewer,
            result_digest=pin.sha256,
            review_ref="unbound-manual-review",
            live_admission_digest=package.admission_digest,
            now=NOW,
        )
    passed, eligibility = _assessment(scheduler, repaired, reviewer, release, pin)
    assert passed.state == "eligible"
    accepted = scheduler.accept(
        package.package_id,
        reviewer=reviewer,
        result_digest=pin.sha256,
        review_ref=passed.event_id,
        live_admission_digest=package.admission_digest,
        verification=eligibility,
        now=NOW,
    )
    assert accepted.phase is TaskPhase.ACCEPTED


def test_repair_refuses_stale_or_unqualified_approval_and_matched_gaps(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path)
    original = _complete(scheduler, first, worker, pin)
    failed, proof = _assessment(scheduler, original, reviewer, release, pin)
    with pytest.raises(ConvergenceError, match="human approver"):
        _approve(scheduler, reviewer, worker, proof)
    (tmp_path / "expected-test.json").write_bytes(b"different failure")
    with pytest.raises(ConvergenceError, match="changed"):
        _approve(scheduler, reviewer, owner, proof)
    (tmp_path / "expected-test.json").write_bytes(b"failure")
    clarification, clarify_proof = _assessment(
        scheduler, original, reviewer, release, pin, outcome="not-run", previous=failed.event_id
    )
    assert clarification.repair == "escalate"
    with pytest.raises(ConvergenceError, match="superseded"):
        _approve(scheduler, reviewer, owner, proof)
    with pytest.raises(ConvergenceError, match="eligible|qualified"):
        _approve(scheduler, reviewer, owner, clarify_proof)
    assert scheduler.inspect(first.package.package_id) == original


def test_verified_repair_checks_deadline_and_exhaustion_at_approval(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path)
    original = _complete(scheduler, first, worker, pin)
    _, proof = _assessment(scheduler, original, reviewer, release, pin)
    with pytest.raises(ConvergenceError, match="deadline"):
        _approve(scheduler, reviewer, owner, proof, now=NOW + timedelta(seconds=30))
    queued = _approve(scheduler, reviewer, owner, proof)
    second = _complete(scheduler, queued, worker, pin)
    exhausted, exhausted_proof = _assessment(scheduler, second, reviewer, release, pin)
    assert exhausted.repair == "escalate" and exhausted.repair_blocker == "attempts"
    with pytest.raises(ConvergenceError, match="attempts"):
        _approve(scheduler, reviewer, owner, exhausted_proof)
    assert scheduler.inspect(first.package.package_id) == second


def test_frozen_repair_paths_refuse_cancelled_run_and_stale_requirements(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path)
    original = _complete(scheduler, first, worker, pin)
    failed, proof = _assessment(scheduler, original, reviewer, release, pin)
    store = scheduler._store
    package = first.package
    evidence = RepairEvidence(
        task_revision=original.revision,
        result_digest=pin.sha256,
        admission_digest=package.admission_digest,
        evidence_ref=failed.event_id,
        checkpoint_ref=failed.source_event_id,
        verdict="failed",
        confirmed_gaps=("check",),
    )
    requirements = tmp_path / "controls/accounts.json"
    original_data = requirements.read_bytes()
    requirements.write_bytes(b"edited requirement")
    with pytest.raises(ConvergenceError, match="accounts"):
        record_repair(
            scheduler,
            package.package_id,
            reviewer,
            evidence,
            live_admission_digest=package.admission_digest,
            now=NOW,
        )
    with pytest.raises(ConvergenceError, match="accounts"):
        _approve(scheduler, reviewer, owner, proof)
    requirements.write_bytes(original_data)
    assert cancel_run(tmp_path, store.location[0], package.run_id)["state"] == "cancelled"
    head = store.head_sequence(package.scope)
    with pytest.raises(ConvergenceError, match="cancelled"):
        _approve(scheduler, reviewer, owner, proof)
    assert store.head_sequence(package.scope) == head
    assert scheduler.inspect(package.package_id) == original


def test_each_repair_cycle_requires_its_own_current_receipt(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path, attempts=3)
    original = _complete(scheduler, first, worker, pin)
    _, first_proof = _assessment(scheduler, original, reviewer, release, pin)
    second = _complete(scheduler, _approve(scheduler, reviewer, owner, first_proof), worker, pin)
    _, second_proof = _assessment(scheduler, second, reviewer, release, pin)
    with pytest.raises(ConvergenceError, match="generation"):
        _approve(scheduler, reviewer, owner, first_proof)
    third = _complete(scheduler, _approve(scheduler, reviewer, owner, second_proof), worker, pin)
    assert third.generation == 3 and third.repair_verification_ref == second_proof.event_id
    final, _ = _assessment(scheduler, third, reviewer, release, pin)
    assert final.repair == "escalate" and final.repair_blocker == "attempts"
    assert scheduler.budget_accounting().steps == 3


def test_exhausted_deadline_assessment_persists_checkpoint_and_fences_old_proof(
    tmp_path: Path,
) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path)
    review = _complete(scheduler, first, worker, pin)
    pending, proof = _assessment(scheduler, review, reviewer, release, pin)
    deadline = NOW + timedelta(seconds=30)
    blocked, _ = _assessment(
        scheduler, review, reviewer, release, pin, previous=pending.event_id, now=deadline
    )
    assert blocked.repair == "escalate" and blocked.repair_blocker == "deadline"
    assert blocked.source_event_id == pending.source_event_id
    assert scheduler._store.get_event(first.package.scope, blocked.event_id) is not None
    with pytest.raises(ConvergenceError, match="superseded"):
        _approve(scheduler, reviewer, owner, proof, now=deadline)
    assert scheduler.inspect(first.package.package_id) == review


@pytest.mark.parametrize("outcome", ("failure", "lease-timeout", "worker-timeout", "stale"))
def test_generic_routes_cannot_reopen_an_approved_repair(tmp_path: Path, outcome: str) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path, attempts=4)
    review = _complete(scheduler, first, worker, pin)
    _, proof = _assessment(scheduler, review, reviewer, release, pin)
    queued = _approve(scheduler, reviewer, owner, proof)
    package = queued.package
    deadline = NOW + timedelta(seconds=5)
    if outcome == "stale":
        stopped = scheduler.checkpoint_stale_ready(
            package.package_id,
            authenticated=scheduler._coordinator,
            expected_revision=queued.revision,
            reviewed_digest=package.digest,
            observed_digest="d" * 64,
            evidence_ref="observed-drift",
            now=NOW,
        )
    else:
        token = scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=queued.revision,
            live_admission_digest=package.admission_digest,
            deadline=deadline,
            now=NOW,
        )
        if outcome != "lease-timeout":
            scheduler.record_start(
                token,
                authenticated=worker,
                live_admission_digest=package.admission_digest,
                now=NOW,
            )
        if outcome == "failure":
            scheduler.report_failure(
                token, authenticated=worker, evidence_ref="repair-failed", now=NOW
            )
        else:
            scheduler.expire(package.package_id, now=deadline)
        if outcome != "lease-timeout":
            scheduler.confirm_cleanup(
                token,
                evidence=CleanupEvidence(
                    termination_ref="stopped", reconciliation_ref="no-effects"
                ),
                now=deadline,
            )
        stopped = scheduler.inspect(package.package_id)
    assert stopped.phase in {TaskPhase.FAILED, TaskPhase.BLOCKED}
    assert stopped.repair_verification_ref == proof.event_id
    head = scheduler._store.head_sequence(package.scope)
    with pytest.raises(SchedulerError, match="new.*repair approval"):
        scheduler.admit(
            package.package_id,
            reviewed_digest=package.digest,
            live_admission_digest=package.admission_digest,
            now=deadline,
        )
    assert scheduler._store.head_sequence(package.scope) == head


def test_repaired_lease_cannot_outlive_the_project_budget(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path, attempts=4)
    review = _complete(scheduler, first, worker, pin)
    _, proof = _assessment(scheduler, review, reviewer, release, pin)
    queued = _approve(scheduler, reviewer, owner, proof)
    package = queued.package
    wall = NOW + timedelta(seconds=30)
    start = wall - timedelta(seconds=1)
    with pytest.raises(SchedulerError, match="budget deadline"):
        scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=queued.revision,
            live_admission_digest=package.admission_digest,
            deadline=wall + timedelta(seconds=1),
            now=start,
        )
    token = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=queued.revision,
        live_admission_digest=package.admission_digest,
        deadline=wall,
        now=start,
    )
    running = scheduler.record_start(
        token,
        authenticated=worker,
        live_admission_digest=package.admission_digest,
        now=start,
    )
    assert running.deadline == running.heartbeat_due_at == wall
    for now in (wall, wall + timedelta(seconds=1)):
        with pytest.raises(SchedulerError, match="deadline"):
            scheduler.heartbeat(token, authenticated=worker, now=now)
        with pytest.raises(SchedulerError, match="deadline"):
            scheduler.submit_result(
                token,
                authenticated=worker,
                result_digest=pin.sha256,
                evidence_ref="too-late",
                now=now,
            )
    assert scheduler.inspect(package.package_id) == running


def _append_old_state(scheduler, state) -> None:
    record = _Record(coordinator=scheduler._coordinator, limits=scheduler._limits, state=state)
    scheduler._store.append(
        scheduler._scope,
        EventInput(
            event_id="before-repair-fence",
            actor_id=scheduler._coordinator.actor_id,
            kind="scheduler.task-state",
            correlation_id="scheduler-v1",
            payload=record.model_dump(mode="json"),
        ),
    )


def test_reopened_legacy_ready_state_does_not_restore_spent_repair_approval(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path, attempts=4)
    review = _complete(scheduler, first, worker, pin)
    _, proof = _assessment(scheduler, review, reviewer, release, pin)
    queued = _approve(scheduler, reviewer, owner, proof)
    package = queued.package
    deadline = NOW + timedelta(seconds=5)
    scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=queued.revision,
        live_admission_digest=package.admission_digest,
        deadline=deadline,
        now=NOW,
    )
    stopped = scheduler.expire(package.package_id, now=deadline)
    reopened = queued.model_copy(
        update={
            "revision": stopped.revision + 1,
            "generation": stopped.generation,
            "updated_at": deadline,
        }
    )
    _append_old_state(scheduler, reopened)
    with pytest.raises(SchedulerError, match="new.*repair approval"):
        scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=reopened.revision,
            live_admission_digest=package.admission_digest,
            deadline=deadline + timedelta(seconds=5),
            now=deadline,
        )


def test_persisted_overlong_repaired_run_cannot_report_success_past_wall(tmp_path: Path) -> None:
    scheduler, first, worker, reviewer, owner, release, pin = _sealed(tmp_path, attempts=4)
    review = _complete(scheduler, first, worker, pin)
    _, proof = _assessment(scheduler, review, reviewer, release, pin)
    queued = _approve(scheduler, reviewer, owner, proof)
    package = queued.package
    wall = NOW + timedelta(seconds=30)
    start = wall - timedelta(seconds=1)
    token = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=queued.revision,
        live_admission_digest=package.admission_digest,
        deadline=wall,
        now=start,
    )
    running = scheduler.record_start(
        token, authenticated=worker, live_admission_digest=package.admission_digest, now=start
    )
    _append_old_state(
        scheduler,
        running.model_copy(
            update={
                "revision": running.revision + 1,
                "deadline": wall + timedelta(seconds=5),
                "heartbeat_due_at": wall + timedelta(seconds=5),
            }
        ),
    )
    with pytest.raises(SchedulerError, match="deadline"):
        scheduler.submit_result(
            token, authenticated=worker, result_digest=pin.sha256, evidence_ref="too-late", now=wall
        )
    assert scheduler.expire(package.package_id, now=wall).phase is TaskPhase.BLOCKED
