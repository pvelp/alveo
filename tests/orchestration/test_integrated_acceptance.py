"""Review staged repositories through the real acceptance and canonical handoff journals."""

import hashlib
from dataclasses import replace

import pytest
from test_multi_repo_scopes import allocate, request
from test_multi_repo_scopes import project as project
from test_package_staleness import FEATURE, NOW, _scheduler

from alveo.orchestration.scheduler import CleanupEvidence, SchedulerError
from alveo.providers.specs.task_updates import publish_speckit_task_completion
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
)
from alveo.security.verification import (
    AcceptanceProfile,
    AcceptanceProof,
    ArtifactPin,
    CheckProfile,
    VerificationTarget,
    verify_acceptance,
)
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def submit(job, worker, data):
    scheduler = job._scheduler
    scheduler.submit_result(
        job._token,
        authenticated=worker,
        result_digest=sha(data),
        evidence_ref="worker-report",
        now=NOW,
    )
    return scheduler.confirm_cleanup(
        job._token,
        evidence=CleanupEvidence(
            termination_ref="child-terminated", reconciliation_ref="no-effects"
        ),
        now=NOW,
    )


def test_self_report_cannot_bypass_integration(project):
    job, scheduler, worker, _, package = allocate(project, request())
    reviewer = _scheduler(project[1], package.scope)[3]
    task = submit(job, worker, b"pass")
    with pytest.raises(SchedulerError, match="verification"):
        scheduler.accept(
            package.package_id,
            reviewer=reviewer,
            result_digest=task.result_digest,
            review_ref="self-report",
            live_admission_digest=package.admission_digest,
            now=NOW,
        )


def policy(scheduler, task, reviewer):
    package = task.package
    release = replace(scheduler._coordinator, actor_id="release")
    scheduler._roster = replace(
        scheduler._roster,
        assignments=(
            *scheduler._roster.assignments,
            AuthorityAssignment(release, AuthorityRole.RELEASE, IdentityKind.SERVICE),
        ),
    )
    profile = AcceptanceProfile(
        target=VerificationTarget(
            package_id=package.package_id,
            package_sha256=package.digest,
            task_revision=task.revision,
            admission_sha256=package.admission_digest,
            result=ArtifactPin(path="result.json", sha256=task.result_digest),
        ),
        checks=(CheckProfile(id="independent", method="review"),),
    )
    intent = profile.intent(release, package.scope, policy_revision="policy-1")
    rules = (
        PolicyRule(
            "accept",
            intent.scope,
            Disposition.NEEDS_APPROVAL,
            (GateDeclaration("independent", GateKind.INDEPENDENT_REVIEW),),
        ),
        PolicyRule(
            "review",
            PolicyScope(
                reviewer,
                intent.scope.resource,
                Action(capability="verification", operation="review"),
            ),
            Disposition.ALLOW,
        ),
    )
    authority = EffectAuthority(
        roster=scheduler._roster,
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
    return dict(profile=profile, intent=intent, authority=authority)


@pytest.fixture
def candidate(project):
    from alveo.orchestration.integration import CommandResult, IntegrationChecks, WorkerResult

    root, store, _ = project
    job, scheduler, worker, _, package = allocate(project, request())
    (job.directory / "api/add.py").write_text("v2")
    (job.directory / "web/src/app.py").write_text("v2")
    result = WorkerResult(
        staged=job.stage(worker, clock=lambda: NOW),
        commands=(CommandResult(id="unit", argv_sha256=sha(b"pytest"), exit_code=0),),
        next_steps=("owner-review",),
    )

    checks = IntegrationChecks(
        revision=sha(b"review-policy-1"),
        contract=lambda repo, refs: (
            refs == (("controls/accounts.json", b"accounts contract"),)
            and all(value.isascii() for _, value in repo.files)
        ),
        security=lambda repo: all(b"password" not in data for _, data in repo.files),
        end_to_end=lambda repos: (
            dict(repos[0].files)["src/app.py"] == dict(repos[1].files)["add.py"]
        ),
    )

    def review(result=result, checks=checks):
        data = result.manifest(checks.revision)
        (root / "result.json").write_bytes(data)
        task = submit(job, worker, data)
        reviewer = _scheduler(store, package.scope)[3]
        context = policy(scheduler, task, reviewer)
        return scheduler, reviewer, context

    return result, checks, review


def assess(case, result, checks):
    scheduler, reviewer, context = case
    return verify_acceptance(
        scheduler, reviewer, **context, review_outcome="pass", integrated=(result, checks), now=NOW
    )


def accept(case, receipt):
    scheduler, reviewer, context = case
    proof = AcceptanceProof(event_id=receipt.event_id, **context)
    target = proof.profile.target
    task = scheduler.accept(
        target.package_id,
        reviewer=reviewer,
        result_digest=target.result.sha256,
        review_ref=receipt.event_id,
        live_admission_digest=target.admission_sha256,
        verification=proof,
        now=NOW,
    )
    return task, proof


def test_exact_combined_revision_controls_owner_handoff(project, candidate):
    root, _, _ = project
    result, checks, review = candidate
    case = review()
    receipt = assess(case, result, checks)
    assert receipt.state == "eligible" and not receipt.publication_authorized
    assert receipt.integration.status == "passed"
    assert [r.id for r in receipt.integration.repositories] == ["web", "api"]
    assert assess(case, result, checks) == receipt
    task, proof = accept(case, receipt)
    tasks = root / FEATURE / "tasks.md"
    preimage = tasks.read_bytes()
    ticket = publish_speckit_task_completion(
        case[0],
        root=root,
        authenticated=case[0]._coordinator,
        run_id=task.package.run_id,
        package_id=task.package.package_id,
        expected_sha256=sha(preimage),
        verification=proof,
    )
    assert ticket.apply_to(preimage) == preimage.replace(b"[ ] T001", b"[x] T001")
    assert tasks.read_bytes() == preimage
    assert (root / "web/src/app.py").read_bytes() == b"dirty\r\n"
    assert not (root / "api/add.py").exists()


@pytest.mark.parametrize(
    "reason", ["contract", "security", "joint", "exit", "blocker", "exception", "missing"]
)
def test_failed_checks_leave_canonical_open(project, candidate, reason):
    result, checks, review = candidate
    if reason in ("contract", "security"):
        checks = replace(checks, **{reason: lambda repo, *_: repo.id == "web"})
    if reason == "joint":
        checks = replace(checks, end_to_end=lambda _: False)
    if reason == "exception":
        checks = replace(checks, security=lambda _: 1 / 0)
    if reason == "exit":
        result = replace(result, commands=(result.commands[0].model_copy(update={"exit_code": 2}),))
    if reason == "blocker":
        result = replace(result, blockers=("needs-owner",))
    case = review(result, checks)
    if reason == "missing":
        with pytest.raises(ValueError, match="integrat"):
            verify_acceptance(case[0], case[1], **case[2], review_outcome="pass", now=NOW)
        return
    receipt = assess(case, result, checks)
    assert receipt.state == "blocked"
    if reason in ("contract", "security"):
        assert receipt.integration.status == "partial"
    with pytest.raises(SchedulerError):
        accept(case, receipt)
    assert b"[ ] T001" in (project[0] / FEATURE / "tasks.md").read_bytes()


@pytest.mark.parametrize(
    "mutation", ["file", "generation", "checks", "outside", "duplicate", "authority"]
)
def test_integration_refuses_result_or_scope_substitution(candidate, mutation):
    result, checks, review = candidate
    staged = result.staged
    first, *others = staged.changes
    if mutation == "file":
        first = replace(first, after=b"replacement")
    if mutation == "outside":
        first = replace(first, path="private.txt")
    if mutation == "duplicate":
        others.append(first)
    if mutation == "generation":
        staged = replace(staged, generation=77)
    if mutation == "checks":
        checks = replace(checks, revision="f" * 64)
    changed = replace(result, staged=replace(staged, changes=(first, *others)))
    case = review(changed) if mutation in ("duplicate", "outside", "generation") else review()
    if mutation == "authority":
        case = (
            case[0],
            case[0].inspect(case[2]["profile"].target.package_id).lease.worker,
            case[2],
        )
    with pytest.raises(ValueError):
        assess(case, changed, checks)


@pytest.mark.parametrize("path", ["controls/accounts.json", "result.json", "web/src/app.py"])
def test_post_review_drift_blocks_acceptance(project, candidate, path):
    result, checks, review = candidate
    case = review()
    receipt = assess(case, result, checks)
    (project[0] / path).write_text("new edit")
    with pytest.raises(SchedulerError):
        accept(case, receipt)


def test_recheck_result_after_end_to_end(project, candidate):
    result, checks, review = candidate
    case = review()

    def changed(_):
        (project[0] / "result.json").write_text("stale")
        return True

    with pytest.raises(ValueError):
        assess(case, result, replace(checks, end_to_end=changed))


def test_legacy_workspace_receipt_has_no_completion_authority(project, candidate):
    from alveo.orchestration.scheduler import TaskPhase, _advance

    result, checks, review = candidate
    scheduler, reviewer, context = review()
    package_id = context["profile"].target.package_id
    legacy = scheduler._commit(
        package_id,
        reviewer,
        lambda _, state: _advance(state, NOW, phase=TaskPhase.ACCEPTED, review_ref="legacy"),
    )
    root = project[0]
    with pytest.raises(ValueError, match="verification"):
        publish_speckit_task_completion(
            scheduler,
            root=root,
            authenticated=scheduler._coordinator,
            run_id=legacy.package.run_id,
            package_id=package_id,
            expected_sha256=sha((root / FEATURE / "tasks.md").read_bytes()),
        )


def test_integrator_collects_exact_accepted_dependencies_under_project_lock(project, candidate):
    from datetime import timedelta

    from alveo.orchestration.integration import collect_changes
    from alveo.orchestration.runs import enqueue_run, plan_work_package
    from alveo.orchestration.workspaces import allocate_workspace

    root, store, private = project
    result, checks, review = candidate
    case = review()
    scheduler, reviewer, _ = case
    source, proof = accept(case, assess(case, result, checks))
    worker = source.lease.worker
    config = request().model_copy(update={"dependency_ids": (source.package.package_id,)})
    target = plan_work_package(root, FEATURE, "T002", store, config)
    enqueue_run(root, FEATURE, "T002", store, target.run_id)
    scheduler.plan(target, now=NOW)
    ready = scheduler.admit(
        target.package_id,
        reviewed_digest=target.digest,
        live_admission_digest=target.admission_digest,
        now=NOW,
    )
    token = scheduler.acquire(
        target.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=target.admission_digest,
        deadline=NOW + timedelta(seconds=5),
        now=NOW,
    )
    scheduler.record_start(
        token, authenticated=worker, live_admission_digest=target.admission_digest, now=NOW
    )
    job = allocate_workspace(scheduler, token, worker, private, clock=lambda: NOW)
    contributions = ((result, proof),)
    merged = collect_changes(job, worker, contributions, clock=lambda: NOW)
    assert merged.changes == result.staged.changes
    assert merged.assignment.tasks == ("T002",)
    with pytest.raises(ValueError):
        collect_changes(job, worker, (), clock=lambda: NOW)
    with pytest.raises(ValueError):
        collect_changes(job, worker, ((replace(result, commands=()), proof),), clock=lambda: NOW)
    (job.directory / "api/add.py").write_text("worker conflict")
    with pytest.raises(ValueError, match="overlap"):
        collect_changes(job, worker, contributions, clock=lambda: NOW)
    (job.directory / "api/add.py").unlink()
    (root / "result.json").write_text("changed")
    with pytest.raises(ValueError):
        collect_changes(job, worker, contributions, clock=lambda: NOW)
    assert not (root / "api/add.py").exists()


def test_failed_integration_routes_one_bounded_repair(project):
    from datetime import timedelta

    from test_repair_exhaustion import _approve

    from alveo.orchestration.budget import BudgetLimits
    from alveo.orchestration.integration import IntegrationChecks, WorkerResult
    from alveo.orchestration.runs import enqueue_run, plan_work_package
    from alveo.orchestration.scheduler import DurableScheduler, TaskPhase
    from alveo.orchestration.workspaces import allocate_workspace

    root, store, private = project
    config = request(repositories=[{"id": "api", "root": "api", "writes": ["add.py"]}])
    package = plan_work_package(root, FEATURE, "T001", store, config)
    enqueue_run(root, FEATURE, "T001", store, package.run_id)
    initial, owner, worker, reviewer, roster = _scheduler(store, package.scope)
    scheduler = DurableScheduler(
        initial._store,
        owner,
        roster,
        initial._limits.model_copy(
            update={
                "max_generations": 2,
                "dispatch_budget": BudgetLimits(max_steps=2, deadline=NOW + timedelta(seconds=30)),
            }
        ),
    )
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    for generation in (1, 2):
        token = scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=ready.revision,
            live_admission_digest=package.admission_digest,
            deadline=NOW + timedelta(seconds=5),
            now=NOW,
        )
        assert token.generation == generation
        scheduler.record_start(
            token, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
        )
        job = allocate_workspace(scheduler, token, worker, private, clock=lambda: NOW)
        (job.directory / "api/add.py").write_text("v1")
        result = WorkerResult(staged=job.stage(worker, clock=lambda: NOW))
        checks = IntegrationChecks(
            revision=sha(b"v2-check"),
            contract=lambda repo, refs: bool(refs),
            security=lambda repo: all(b"password" not in file for _, file in repo.files),
            end_to_end=lambda repos: dict(repos[0].files)["add.py"] == b"v2",
        )
        data = result.manifest(checks.revision)
        (root / "result.json").write_bytes(data)
        task = submit(job, worker, data)
        if generation == 2:
            scheduler._roster = roster
        context = policy(scheduler, task, reviewer)
        receipt = assess((scheduler, reviewer, context), result, checks)
        assert receipt.state == "blocked"
        if generation == 1:
            assert receipt.repair == "review-repair"
            proof = AcceptanceProof(event_id=receipt.event_id, **context)
            ready = _approve(scheduler, reviewer, replace(owner, actor_id="approver"), proof)
            assert ready.phase == TaskPhase.READY
        else:
            assert receipt.repair == "escalate" and receipt.repair_blocker == "attempts"
