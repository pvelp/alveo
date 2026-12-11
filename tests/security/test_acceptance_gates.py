import hashlib
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.budget import BudgetLimits, DispatchBounds
from alveo.orchestration.packages import PackageRequest
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.runs import enqueue_run, plan_work_package
from alveo.orchestration.scheduler import (
    CleanupEvidence,
    DurableScheduler,
    SchedulerError,
    SchedulerLimits,
    TaskPhase,
)
from alveo.security.approvals import EffectAuthority
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.gates import GateCheck, GateRequirement, record_waiver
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
    EvidenceClaim,
    VerificationError,
    VerificationTarget,
    read_verification,
    verify_acceptance,
)
from alveo.storage import EventInput, LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
NOW = datetime(2026, 12, 11, tzinfo=UTC)
FEATURE = "specs/001-delivery"
PRIVATE = "test-marker/private-validator-output"


def pin(root: Path, path: str) -> ArtifactPin:
    return ArtifactPin(path=path, sha256=hashlib.sha256((root / path).read_bytes()).hexdigest())


@dataclass(frozen=True)
class Review:
    root: Path
    store: LocalEventStore
    scheduler: DurableScheduler
    target: VerificationTarget
    roster: AuthorityRoster
    worker: Principal
    reviewer: Principal
    release: Principal
    owner: Principal

    def authority(self, profile: AcceptanceProfile, optional: bool = False):
        intent = profile.intent(self.release, self.store_scope, policy_revision="policy-1")
        declarations = tuple(
            GateDeclaration(
                gate_id=check.id,
                kind=(
                    GateKind.INDEPENDENT_REVIEW
                    if check.method == "review"
                    else GateKind.OPTIONAL_CHECK
                    if optional
                    else GateKind.HARD_SECURITY_CONTROL
                ),
                waiver_allowed=optional and check.method != "review",
            )
            for check in profile.checks
        )
        rules = (
            PolicyRule("acceptance", intent.scope, Disposition.NEEDS_APPROVAL, declarations),
            PolicyRule(
                "review",
                PolicyScope(
                    self.reviewer,
                    intent.scope.resource,
                    Action(capability="verification", operation="review"),
                ),
                Disposition.ALLOW,
            ),
            PolicyRule(
                "waive",
                PolicyScope(
                    self.owner, intent.scope.resource, Action(capability="gate", operation="waive")
                ),
                Disposition.ALLOW,
            ),
        )
        authority = EffectAuthority(
            roster=self.roster,
            policy=PolicyContext(
                revision="policy-1",
                platform=rules,
                user_org=rules,
                project=rules,
                role=rules,
                skills_powers=rules,
                task=rules,
            ),
            resource=intent.scope.resource,
            action=intent.scope.action,
            target_account=intent.target_account,
            context_revision=intent.context_revision,
            execution_role=AuthorityRole.RELEASE,
        )
        return intent, authority

    @property
    def store_scope(self):
        return self.scheduler._scope


def setup_review(
    root: Path,
    *,
    attempts: int = 2,
    steps: int = 2,
    evidence_required: bool = False,
    risk: RiskLevel = "standard",
) -> Review:
    for name in (
        ".specify/memory/constitution.md",
        f"{FEATURE}/spec.md",
        f"{FEATURE}/plan.md",
        f"{FEATURE}/tasks.md",
        "policy.lock",
        "skills.lock",
        "criteria.md",
        "integration.md",
        "reviewed-input.json",
        "claimed-test.json",
    ):
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(
            "- [ ] T001 Verify independently\n"
            if name.endswith("/tasks.md")
            else PRIVATE
            if name == "claimed-test.json"
            else f"reviewed {name}\n"
        )
    manifest = {
        "schema_version": 1,
        "project": {"id": "delivery", "kind": "software", "roots": ["."]},
    }
    if evidence_required:
        manifest["quality"] = {"max_repair_attempts": 0}
    config = BootstrapManifest.model_validate(manifest)
    setup = compile_plan(config, root)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    directory = root / "state"
    directory.mkdir(mode=0o700)
    package = plan_work_package(
        root,
        FEATURE,
        "T001",
        directory,
        PackageRequest(
            policy_lock="policy.lock",
            skill_lock="skills.lock",
            criteria=("criteria.md",),
            resources=(),
            budget_units=1,
            timeout_seconds=30,
            dispatch_bounds=DispatchBounds(time_ms_bound=10),
        ),
        risk=risk,
    )
    enqueue_run(root, FEATURE, "T001", directory, package.run_id, risk=risk)
    scope = package.scope

    def principal(actor: str) -> Principal:
        return Principal(actor_id=actor, tenant_id=scope.tenant_id, project_id=scope.project_id)

    coordinator, worker, reviewer, release, owner = map(
        principal, ("coordinator", "worker", "reviewer", "release", "owner")
    )
    roster = AuthorityRoster(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        assignments=(
            AuthorityAssignment(coordinator, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            AuthorityAssignment(reviewer, AuthorityRole.REVIEWER, IdentityKind.HUMAN),
            AuthorityAssignment(release, AuthorityRole.RELEASE, IdentityKind.SERVICE),
            AuthorityAssignment(owner, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
        ),
    )
    store = LocalEventStore(directory)
    scheduler = DurableScheduler(
        store,
        coordinator,
        roster,
        SchedulerLimits(
            max_leases=1,
            max_reserved_units=1,
            heartbeat_seconds=10,
            max_lease_seconds=30,
            max_generations=attempts,
            dispatch_budget=BudgetLimits(max_steps=steps, deadline=NOW + timedelta(seconds=30)),
        ),
    )
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    lease = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=20),
        now=NOW,
    )
    scheduler.record_start(
        lease, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    result = pin(root, "integration.md")
    scheduler.submit_result(
        lease,
        authenticated=worker,
        result_digest=result.sha256,
        evidence_ref="validates-reviewed-output",
        now=NOW,
    )
    task = scheduler.confirm_cleanup(
        lease,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="no-effects"),
        now=NOW,
    )
    target = VerificationTarget(
        package_id=package.package_id,
        package_sha256=package.digest,
        task_revision=task.revision,
        admission_sha256=package.admission_digest,
        result=result,
    )
    return Review(root, store, scheduler, target, roster, worker, reviewer, release, owner)


def test_current_exact_deterministic_evidence_and_independent_review(tmp_path: Path) -> None:
    session = setup_review(tmp_path)
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(
                id="input", method="sha256", artifact=pin(tmp_path, "reviewed-input.json")
            ),
        ),
    )
    intent, authority = session.authority(profile)
    with pytest.raises(VerificationError, match="reviewer"):
        verify_acceptance(
            session.scheduler, session.worker, profile, intent=intent, authority=authority, now=NOW
        )
    receipt = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW,
    )
    assert receipt.state == "eligible"
    assert receipt.publication_authorized is False
    durable = session.store.get_event(session.store_scope, receipt.event_id)
    assert durable is not None
    assert durable.causation_id == receipt.source_event_id
    source = session.store.get_event(session.store_scope, receipt.source_event_id)
    assert source is not None and source.kind == "scheduler.task-state"
    assert {row.origin for row in receipt.evidence} == {"local-deterministic", "independent-review"}
    assert (
        read_verification(
            session.scheduler,
            session.reviewer,
            receipt.event_id,
            profile,
            intent=intent,
            authority=authority,
        )
        == receipt
    )
    assert session.scheduler.inspect(session.target.package_id).phase is TaskPhase.REVIEW


def _proof(session: Review, *, checked: str = "reviewed-input.json") -> AcceptanceProof:
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(id="input", method="sha256", artifact=pin(session.root, checked)),
        ),
    )
    intent, authority = session.authority(profile)
    receipt = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW,
    )
    assert receipt.state == "eligible"
    return AcceptanceProof(
        event_id=receipt.event_id, profile=profile, intent=intent, authority=authority
    )


def _accept(session: Review, proof: AcceptanceProof, **changes):
    kwargs = {
        "reviewer": session.reviewer,
        "result_digest": session.target.result.sha256,
        "review_ref": proof.event_id,
        "live_admission_digest": session.target.admission_sha256,
        "verification": proof,
        "now": NOW,
    }
    return session.scheduler.accept(session.target.package_id, **(kwargs | changes))


def test_normal_scheduler_accept_consumes_exact_receipt_and_replays(tmp_path: Path) -> None:
    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)
    with pytest.raises(SchedulerError, match="requires a current verification receipt"):
        _accept(session, proof, verification=None)
    with pytest.raises(SchedulerError, match="review reference"):
        _accept(session, proof, review_ref="manually-entered-review")
    accepted = _accept(session, proof)
    head = session.store.head_sequence(session.store_scope)
    assert accepted.phase is TaskPhase.ACCEPTED
    assert accepted.review_ref == proof.event_id
    terminal = session.store.read_events(session.store_scope, after_sequence=head - 1)[0]
    assert terminal.causation_id == proof.event_id
    assert _accept(session, proof) == accepted
    assert session.store.head_sequence(session.store_scope) == head


@pytest.mark.parametrize("filename", ["integration.md", "reviewed-input.json"])
def test_normal_scheduler_accept_remeasures_evidence_before_transition(
    tmp_path: Path, filename: str
) -> None:
    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)
    (tmp_path / filename).write_text("Edited after verification.")
    head = session.store.head_sequence(session.store_scope)
    with pytest.raises(SchedulerError, match="changed after verification"):
        _accept(session, proof)
    assert session.scheduler.inspect(session.target.package_id).phase is TaskPhase.REVIEW
    assert session.store.head_sequence(session.store_scope) == head


def test_detached_registration_cannot_accept_a_previous_receipt(tmp_path: Path) -> None:
    from alveo.bootstrap.ownership import apply_detach, compile_detach

    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)
    detach = compile_detach(tmp_path)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    head = session.store.head_sequence(session.store_scope)
    with pytest.raises(SchedulerError, match="project registration"):
        _accept(session, proof)
    assert session.store.head_sequence(session.store_scope) == head


def test_normal_scheduler_accept_refuses_changed_policy_with_same_revision(tmp_path: Path) -> None:
    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)
    policy = proof.authority.policy
    updated = replace(
        policy, task=tuple(replace(rule, rule_id="new-" + rule.rule_id) for rule in policy.task)
    )
    stale = replace(proof, authority=replace(proof.authority, policy=updated))
    with pytest.raises(SchedulerError, match="current policy"):
        _accept(session, stale)
    assert session.scheduler.inspect(session.target.package_id).phase is TaskPhase.REVIEW


def test_high_risk_package_requires_receipt_without_optional_quality_block(tmp_path: Path) -> None:
    session = setup_review(tmp_path, risk="high")
    proof = _proof(session)
    with pytest.raises(SchedulerError, match="requires a current verification receipt"):
        _accept(session, proof, verification=None, review_ref="manually-entered-review")
    assert _accept(session, proof).phase is TaskPhase.ACCEPTED


def test_owner_repair_limit_is_applied_when_scheduler_has_budget(tmp_path: Path) -> None:
    session = setup_review(tmp_path, evidence_required=True)
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(
                id="input", method="sha256", artifact=pin(tmp_path, "reviewed-input.json")
            ),
        ),
    )
    intent, authority = session.authority(profile)
    (tmp_path / "reviewed-input.json").write_text("Drifted check artifact.")
    receipt = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW,
    )
    assert receipt.state == "blocked"
    assert receipt.repair == "escalate" and receipt.repair_blocker == "attempts"


def test_normal_scheduler_accept_rechecks_after_concurrent_journal_event(tmp_path, monkeypatch):
    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)
    append = session.store.append
    raced = False

    def competing(scope, event, **options):
        nonlocal raced
        if event.kind == "scheduler.task-state" and not raced:
            raced = True
            (tmp_path / "integration.md").write_text("Edited after the first observation.")
            append(
                scope,
                EventInput(
                    event_id="competing-event",
                    actor_id="local-owner",
                    kind="test.concurrent",
                    correlation_id="test",
                    payload={},
                ),
            )
        return append(scope, event, **options)

    monkeypatch.setattr(session.store, "append", competing)
    with pytest.raises(SchedulerError, match="changed after verification"):
        _accept(session, proof)
    assert raced and session.scheduler.inspect(session.target.package_id).phase is TaskPhase.REVIEW


def test_missing_initial_task_cannot_later_enter_unverified_acceptance(tmp_path, monkeypatch):
    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)
    monkeypatch.setattr(session.scheduler, "inspect", lambda _: None)
    head = session.store.head_sequence(session.store_scope)
    with pytest.raises(SchedulerError, match="task was not found"):
        _accept(session, proof, verification=None, review_ref="manually-entered-review")
    assert session.store.head_sequence(session.store_scope) == head


def test_later_failed_assessment_fences_old_pass_and_fresh_pass_can_restore(tmp_path: Path) -> None:
    session = setup_review(tmp_path, evidence_required=True)
    proof = _proof(session)

    def observe(outcome, previous=None):
        return verify_acceptance(
            session.scheduler,
            session.reviewer,
            proof.profile,
            intent=proof.intent,
            authority=proof.authority,
            review_outcome=outcome,
            expected_previous=previous,
            now=NOW,
        )

    failed = observe("fail", proof.event_id)
    assert failed.state == "blocked"
    with pytest.raises(SchedulerError, match="superseded"):
        _accept(session, proof)
    assert session.scheduler.inspect(session.target.package_id).phase is TaskPhase.REVIEW
    with pytest.raises(VerificationError, match="assessment changed"):
        observe("pass")
    recovered = observe("pass", failed.event_id)
    assert recovered.state == "eligible"
    assert recovered.event_id != proof.event_id
    before_retry = session.store.head_sequence(session.store_scope)
    assert observe("pass", failed.event_id).event_id == recovered.event_id
    assert session.store.head_sequence(session.store_scope) == before_retry
    assert _accept(session, replace(proof, event_id=recovered.event_id)).phase is TaskPhase.ACCEPTED


def test_legacy_run_scoped_receipt_does_not_collide_with_new_assessment(tmp_path, monkeypatch):
    from alveo.security.verification import _receipt_id

    session = setup_review(tmp_path, evidence_required=True)
    profile = AcceptanceProfile(
        target=session.target, checks=(CheckProfile(id="independent", method="review"),)
    )
    intent, authority = session.authority(profile)
    task = session.scheduler.inspect(session.target.package_id)
    append = session.store.append
    old_id = ""

    def legacy(scope, event, **options):
        nonlocal old_id
        fields = dict(event.payload)
        fields.pop("event_id")
        fields.pop("assessment_stream", None)
        old_id = _receipt_id(fields)
        return append(
            scope,
            replace(
                event,
                event_id=old_id,
                correlation_id=task.package.run_id,
                payload={**fields, "event_id": old_id},
            ),
            **options,
        )

    with monkeypatch.context() as override:
        override.setattr(session.store, "append", legacy)
        verify_acceptance(
            session.scheduler,
            session.reviewer,
            profile,
            intent=intent,
            authority=authority,
            review_outcome="pass",
            now=NOW,
        )
    assert (
        read_verification(
            session.scheduler,
            session.reviewer,
            old_id,
            profile,
            intent=intent,
            authority=authority,
        ).event_id
        == old_id
    )
    receipt = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW,
    )
    assert receipt.event_id != old_id and receipt.state == "eligible"


@pytest.mark.parametrize(
    ("origin", "outcome"),
    (("live", "pass"), ("live", "skip"), ("live", "not-run"), ("reported", "pass")),
)
def test_unqualified_evidence_is_preserved_but_cannot_satisfy_hard_gate(
    tmp_path: Path,
    origin: str,
    outcome: str,
) -> None:
    session = setup_review(tmp_path)
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(id="runtime", method=origin),
        ),
    )
    intent, authority = session.authority(profile)
    claim = EvidenceClaim(
        check_id="runtime",
        profile_sha256=profile.digest,
        origin=origin,
        outcome=outcome,
        artifact=pin(tmp_path, "claimed-test.json"),
    )
    receipt = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=replace(
            authority,
            gates=(
                GateCheck(
                    GateRequirement(
                        gate_id="runtime", kind=GateKind.HARD_SECURITY_CONTROL, intent=intent
                    ),
                    check_passed=True,
                ),
            ),
        ),
        claims=(claim,),
        review_outcome="pass",
        now=NOW,
    )
    assert receipt.state == "blocked"
    runtime = next(row for row in receipt.evidence if row.check_id == "runtime")
    assert runtime.outcome == outcome and runtime.origin == origin
    assert not runtime.qualified
    assert PRIVATE not in receipt.model_dump_json()
    assert receipt.repair == "escalate"


def test_existing_exact_human_waiver_is_only_used_for_optional_gate(tmp_path: Path) -> None:
    session = setup_review(tmp_path)
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(id="extra", method="reported"),
        ),
    )
    intent, authority = session.authority(profile, optional=True)
    missing = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW,
    )
    assert missing.state == "blocked"
    requirement = GateRequirement(
        gate_id="extra",
        kind=GateKind.OPTIONAL_CHECK,
        intent=intent,
        waiver_allowed=True,
    )
    waiver = record_waiver(
        session.store,
        requirement,
        issuer=session.owner,
        authority=authority,
        reason="Reviewed substitute.",
    )
    accepted = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=replace(authority, gates=(GateCheck(requirement, waiver=waiver),)),
        review_outcome="pass",
        expected_previous=missing.event_id,
        now=NOW,
    )
    assert accepted.state == "eligible"
    assert accepted.evidence[0].waiver_event_id == waiver.event.event_id
    assert "Reviewed substitute." not in accepted.model_dump_json()
    gate = GateCheck(requirement, waiver=waiver)
    proof = AcceptanceProof(
        event_id=accepted.event_id,
        profile=profile,
        intent=intent,
        authority=authority,
    )
    with pytest.raises(SchedulerError, match="waiver is no longer current"):
        _accept(session, proof)
    proof = replace(proof, authority=replace(authority, gates=(gate,)))
    assert _accept(session, proof).phase is TaskPhase.ACCEPTED


@pytest.mark.parametrize(
    ("attempts", "steps", "delay", "repair", "blocker"),
    (
        (1, 2, 0, "escalate", "attempts"),
        (2, 1, 0, "escalate", "steps"),
        (2, 2, 30, "escalate", "deadline"),
        (2, 2, 0, "review-repair", None),
    ),
)
def test_deterministic_failure_respects_attempt_budget_and_clock(
    tmp_path: Path, attempts: int, steps: int, delay: int, repair: str, blocker: str | None
) -> None:
    session = setup_review(tmp_path, attempts=attempts, steps=steps)
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(
                id="input", method="sha256", artifact=pin(tmp_path, "reviewed-input.json")
            ),
        ),
    )
    intent, authority = session.authority(profile)
    (tmp_path / "reviewed-input.json").write_text("different bytes")
    receipt = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW + timedelta(seconds=delay),
    )
    assert receipt.state == "blocked"
    assert receipt.repair == repair and receipt.repair_blocker == blocker
    input_check = next(item for item in receipt.evidence if item.check_id == "input")
    assert input_check.outcome == "fail" and not input_check.qualified
    assert input_check.observed_sha256 != input_check.expected_sha256
    assert session.scheduler.inspect(session.target.package_id).phase is TaskPhase.REVIEW


def test_unrecorded_review_and_stale_package_block_readiness(tmp_path: Path) -> None:
    session = setup_review(tmp_path)
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            CheckProfile(id="independent", method="review"),
            CheckProfile(
                id="input", method="sha256", artifact=pin(tmp_path, "reviewed-input.json")
            ),
        ),
    )
    intent, authority = session.authority(profile)
    receipt = verify_acceptance(
        session.scheduler, session.reviewer, profile, intent=intent, authority=authority, now=NOW
    )
    assert receipt.state == "blocked"
    check = next(item for item in receipt.evidence if item.check_id == "independent")
    assert check.outcome == "not-run" and not check.qualified
    (tmp_path / "criteria.md").write_text("new canonical criteria")
    with pytest.raises(VerificationError, match="stale"):
        verify_acceptance(
            session.scheduler,
            session.reviewer,
            profile,
            intent=intent,
            authority=authority,
            review_outcome="pass",
            now=NOW,
        )


def test_missing_integration_result_and_mutated_gate_profile_are_refused(tmp_path: Path) -> None:
    session = setup_review(tmp_path)
    review = CheckProfile(id="independent", method="review")
    profile = AcceptanceProfile(
        target=session.target,
        checks=(
            review,
            CheckProfile(
                id="input", method="sha256", artifact=pin(tmp_path, "reviewed-input.json")
            ),
        ),
    )
    intent, authority = session.authority(profile)
    substituted = profile.model_copy(update={"checks": (review,)})
    with pytest.raises(VerificationError, match="exact policy intent"):
        verify_acceptance(
            session.scheduler,
            session.reviewer,
            substituted,
            intent=intent,
            authority=authority,
            review_outcome="pass",
            now=NOW,
        )
    result = tmp_path / "integration.md"
    result.rename(tmp_path / "renamed.md")
    blocked = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        now=NOW,
    )
    assert blocked.state == "blocked" and blocked.result_blocker == "artifact-missing"
    result.symlink_to(tmp_path / "renamed.md")
    link = verify_acceptance(
        session.scheduler,
        session.reviewer,
        profile,
        intent=intent,
        authority=authority,
        review_outcome="pass",
        expected_previous=blocked.event_id,
        now=NOW,
    )
    assert link.state == "blocked" and link.result_blocker == "artifact-unavailable"
