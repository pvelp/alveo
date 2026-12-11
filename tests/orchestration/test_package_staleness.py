import subprocess
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.budget import BudgetLimits, DispatchBounds
from alveo.orchestration.effects import DispatchBinding, EffectError, EffectJournal
from alveo.orchestration.packages import PackageRequest, check_work_package
from alveo.orchestration.runs import cancel_run, enqueue_run, plan_work_package
from alveo.orchestration.scheduler import (
    CleanupEvidence,
    DurableScheduler,
    SchedulerError,
    SchedulerLimits,
    TaskPhase,
    TaskState,
    WorkPackage,
)
from alveo.security.approvals import ApprovalLedger, EffectAuthority, EffectIntent
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.storage import (
    EventInput,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
    supports_fixed_wal,
)

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")

NOW = datetime(2026, 12, 11, tzinfo=UTC)
FEATURE = "specs/001-accounts"
TASKS = "# Tasks\n\n- [ ] T001 [US1] Build accounts\n- [ ] T002 [US1] Build settings\n"


def _checkout(root: Path) -> Path:
    artifacts = {
        ".specify/memory/constitution.md": "# Project rules\n",
        f"{FEATURE}/spec.md": "# Account requirements\n",
        f"{FEATURE}/plan.md": "# Account design\n",
        f"{FEATURE}/tasks.md": TASKS,
        "controls/policy.json": "{}",
        "controls/skills.json": "{}",
        "controls/accounts.json": "accounts contract",
        "controls/settings.json": "settings contract",
        "controls/criteria.md": "criteria",
    }
    for name, content in artifacts.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "example", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    store = root / "state"
    store.mkdir(mode=0o700)
    return store


def _request(contract: str) -> PackageRequest:
    return PackageRequest(
        policy_lock="controls/policy.json",
        skill_lock="controls/skills.json",
        contracts=(f"controls/{contract}.json",),
        criteria=("controls/criteria.md",),
        resources=(contract,),
        budget_units=1,
        timeout_seconds=30,
        dispatch_bounds=DispatchBounds(time_ms_bound=10),
    )


def _scheduler(
    store: Path, scope: ProjectScope
) -> tuple[DurableScheduler, Principal, Principal, Principal, AuthorityRoster]:
    coordinator = Principal(
        actor_id="owner", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    worker = Principal(actor_id="worker", tenant_id=scope.tenant_id, project_id=scope.project_id)
    reviewer = Principal(
        actor_id="reviewer", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    approver = Principal(
        actor_id="approver", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    roster = AuthorityRoster(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        assignments=(
            AuthorityAssignment(coordinator, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            AuthorityAssignment(reviewer, AuthorityRole.REVIEWER, IdentityKind.HUMAN),
            AuthorityAssignment(approver, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
        ),
    )
    limits = SchedulerLimits(
        max_leases=2,
        max_reserved_units=2,
        heartbeat_seconds=10,
        max_lease_seconds=60,
        dispatch_budget=BudgetLimits(max_steps=4),
    )
    return (
        DurableScheduler(LocalEventStore(store), coordinator, roster, limits),
        coordinator,
        worker,
        reviewer,
        roster,
    )


def test_revalidation_is_selective_for_task_lines_and_contract_inputs(tmp_path: Path) -> None:
    store = _checkout(tmp_path)
    accounts = plan_work_package(tmp_path, FEATURE, "T001", store, _request("accounts"))
    settings = plan_work_package(tmp_path, FEATURE, "T002", store, _request("settings"))
    assert not list(store.iterdir())
    enqueue_run(tmp_path, FEATURE, "T001", store, accounts.run_id)
    enqueue_run(tmp_path, FEATURE, "T002", store, settings.run_id)
    scheduler, coordinator, _, _, _ = _scheduler(store, accounts.scope)
    for package in (accounts, settings):
        scheduler.plan(package, now=NOW)
        scheduler.admit(
            package.package_id,
            reviewed_digest=package.digest,
            live_admission_digest=package.admission_digest,
            now=NOW,
        )
    (tmp_path / FEATURE / "tasks.md").write_text(
        TASKS.replace("Build settings", "Improve settings")
    )
    accounts_check = check_work_package(accounts, store)
    assert accounts_check.status == "current"
    assert check_work_package(settings, store).changed == ("task",)
    (tmp_path / FEATURE / "tasks.md").write_text(TASKS)
    (tmp_path / "controls/accounts.json").write_text("revised accounts contract")
    blocked = scheduler.revalidate_ready(accounts.package_id, authenticated=coordinator, now=NOW)
    assert blocked.phase is TaskPhase.BLOCKED
    assert blocked.reason == "stale-admission"
    unaffected = scheduler.revalidate_ready(settings.package_id, authenticated=coordinator, now=NOW)
    assert unaffected.phase is TaskPhase.READY
    assert (
        scheduler.revalidate_ready(accounts.package_id, authenticated=coordinator, now=NOW)
        == blocked
    )
    assert check_work_package(accounts, store).changed == ("contract:controls/accounts.json",)


def test_current_inputs_are_observed_before_start_and_acceptance(tmp_path: Path) -> None:
    store = _checkout(tmp_path)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, _request("accounts"))
    enqueue_run(tmp_path, FEATURE, "T001", store, package.run_id)
    scheduler, _, worker, reviewer, _ = _scheduler(store, package.scope)
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    with pytest.raises(SchedulerError, match="timeout"):
        scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=ready.revision,
            live_admission_digest=package.admission_digest,
            deadline=NOW + timedelta(seconds=31),
            now=NOW,
        )
    token = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=10),
        now=NOW,
    )
    policy = tmp_path / "controls/policy.json"
    policy.write_text('{"changed":true}')
    with pytest.raises(SchedulerError, match="policy"):
        scheduler.record_start(
            token, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
        )
    policy.write_text("{}")
    scheduler.record_start(
        token, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    scheduler.submit_result(
        token, authenticated=worker, result_digest="c" * 64, evidence_ref="test-evidence", now=NOW
    )
    scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="no-effects"),
        now=NOW,
    )
    (tmp_path / "controls/skills.json").unlink()
    unavailable = check_work_package(package, store)
    assert unavailable.status == "blocked"
    assert "skill" in unavailable.reason
    with pytest.raises(SchedulerError, match="skill"):
        scheduler.accept(
            package.package_id,
            reviewer=reviewer,
            result_digest="c" * 64,
            review_ref="review",
            live_admission_digest=package.admission_digest,
            now=NOW,
        )
    assert scheduler.inspect(package.package_id).phase is TaskPhase.REVIEW


@pytest.mark.parametrize("cancel_kind", (None, "effect.reserved", "effect.dispatch-claimed"))
def test_effect_reservation_and_claim_recheck_frozen_inputs_and_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel_kind: str | None
) -> None:
    store_path = _checkout(tmp_path)
    package = plan_work_package(tmp_path, FEATURE, "T001", store_path, _request("accounts"))
    enqueue_run(tmp_path, FEATURE, "T001", store_path, package.run_id)
    scheduler, _, worker, _, roster = _scheduler(store_path, package.scope)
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
        deadline=NOW + timedelta(seconds=10),
        now=NOW,
    )
    scheduler.record_start(
        lease, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    binding = DispatchBinding(lease=lease, admission_digest=package.admission_digest)
    resource = Resource(
        tenant_id=package.scope.tenant_id,
        project_id=package.scope.project_id,
        object_id="accounts",
        version="v1",
        audience="internal",
    )
    action = Action(capability="contracts", operation="update")
    intent = EffectIntent(
        scope=PolicyScope(worker, resource, action),
        effect_key="test-update",
        target_account="workspace",
        payload_digest="d" * 64,
        preview_digest="e" * 64,
        context_revision=binding.context_revision,
        policy_revision="test-policy",
    )
    approver = Principal(
        actor_id="approver", tenant_id=package.scope.tenant_id, project_id=package.scope.project_id
    )
    rules = (
        PolicyRule("effect", intent.scope, Disposition.NEEDS_APPROVAL, required_gates=()),
        PolicyRule(
            "issue",
            PolicyScope(approver, resource, Action(capability="approval", operation="issue")),
            Disposition.ALLOW,
        ),
    )
    authority = EffectAuthority(
        roster=roster,
        policy=PolicyContext(
            revision="test-policy",
            platform=rules,
            user_org=rules,
            project=rules,
            role=rules,
            skills_powers=rules,
            task=rules,
        ),
        resource=resource,
        action=action,
        target_account=intent.target_account,
        context_revision=binding.context_revision,
    )
    store = LocalEventStore(store_path, create=False)
    grant = ApprovalLedger(store).issue(
        intent,
        presented=intent,
        issuer=approver,
        authority=authority,
        issued_at=NOW,
        expires_at=NOW + timedelta(seconds=10),
        nonce="a" * 32,
    )
    journal = EffectJournal(store)
    if cancel_kind is not None:
        original_append = store.append

        def append_after_cancellation(
            scope: ProjectScope, event: EventInput, *, expected_sequence: int | None = None
        ) -> StoredEvent:
            if event.kind == cancel_kind:
                cancel_run(tmp_path, store_path, package.run_id)
            return original_append(scope, event, expected_sequence=expected_sequence)

        monkeypatch.setattr(store, "append", append_after_cancellation)
        if cancel_kind == "effect.reserved":
            with pytest.raises(EffectError, match="cancelled"):
                journal.stage(intent, binding, worker, grant, authority=authority, now=NOW)
            assert journal.inspect(intent) is None
        else:
            staged = journal.stage(intent, binding, worker, grant, authority=authority, now=NOW)
            with pytest.raises(EffectError, match="cancelled"):
                journal.claim(intent, binding, worker, grant, authority=authority, now=NOW)
            assert journal.inspect(intent) == staged
        return
    criteria = tmp_path / "controls/criteria.md"
    criteria.write_text("changed criteria")
    with pytest.raises(EffectError, match="criteria"):
        journal.stage(intent, binding, worker, grant, authority=authority, now=NOW)
    assert journal.inspect(intent) is None
    criteria.write_text("criteria")
    staged = journal.stage(intent, binding, worker, grant, authority=authority, now=NOW)
    criteria.write_text("changed again")
    with pytest.raises(EffectError, match="criteria"):
        journal.claim(intent, binding, worker, grant, authority=authority, now=NOW)
    assert journal.inspect(intent) == staged
    criteria.write_text("criteria")
    assert journal.claim(intent, binding, worker, grant, authority=authority, now=NOW).attempt == 1


def test_revalidation_rejects_tampered_metadata_and_a_linked_input(tmp_path: Path) -> None:
    store = _checkout(tmp_path)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, _request("accounts"))
    altered = package.model_copy(update={"budget_units": package.budget_units + 1})
    assert check_work_package(altered, store).status == "blocked"
    stripped = package.model_copy(update={"frozen_inputs": None})
    assert check_work_package(stripped, store).status == "blocked"
    original = tmp_path / "controls/skills.json"
    redirected = tmp_path / "unregistered-skills.json"
    original.rename(redirected)
    original.symlink_to(redirected)
    observed = check_work_package(package, store)
    assert observed.status == "blocked"
    assert "skill" in observed.reason


def test_base_revision_only_change_invalidates_frozen_package(tmp_path: Path) -> None:
    store = _checkout(tmp_path)

    def git(*args: str) -> str:
        result = subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                *args,
            ],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip()

    git("init", "--quiet", "--template=")
    git("commit", "--quiet", "--allow-empty", "-m", "Reviewed base")
    package = plan_work_package(tmp_path, FEATURE, "T001", store, _request("accounts"))
    assert package.frozen_inputs is not None
    assert package.frozen_inputs.base_revision == git("rev-parse", "HEAD")
    git("commit", "--quiet", "--allow-empty", "-m", "New base")
    observed = check_work_package(package, store)
    assert observed.status == "stale"
    assert observed.changed == ("checkout",)


def test_preview_is_read_only_but_scheduler_requires_exact_durable_run(tmp_path: Path) -> None:
    directory = _checkout(tmp_path)
    accounts = plan_work_package(tmp_path, FEATURE, "T001", directory, _request("accounts"))
    settings = plan_work_package(tmp_path, FEATURE, "T002", directory, _request("settings"))
    assert check_work_package(accounts, directory).status == "current"
    assert not list(directory.iterdir())
    scheduler, _, worker, _, _ = _scheduler(directory, accounts.scope)
    with pytest.raises(SchedulerError, match="durable run|recorded run"):
        scheduler.plan(accounts, now=NOW)
    enqueue_run(tmp_path, FEATURE, "T002", directory, settings.run_id)
    assert accounts.frozen_inputs is not None
    wrong_task = accounts.model_copy(
        update={
            "run_id": settings.run_id,
            "package_id": accounts.frozen_inputs.package_id(settings.run_id),
        }
    )
    with pytest.raises(SchedulerError, match="run.*package|package.*run"):
        scheduler.plan(wrong_task, now=NOW)
    enqueue_run(tmp_path, FEATURE, "T001", directory, accounts.run_id)
    planned = scheduler.plan(accounts, now=NOW)
    assert planned.phase is TaskPhase.PLANNED
    cancel_run(tmp_path, directory, accounts.run_id)
    with pytest.raises(SchedulerError, match="cancelled"):
        scheduler.plan(accounts, now=NOW)
    with pytest.raises(SchedulerError, match="cancelled"):
        scheduler.admit(
            accounts.package_id,
            reviewed_digest=accounts.digest,
            live_admission_digest=accounts.admission_digest,
            now=NOW,
        )
    assert scheduler.inspect(accounts.package_id) == planned
    scheduler.plan(settings, now=NOW)
    ready = scheduler.admit(
        settings.package_id,
        reviewed_digest=settings.digest,
        live_admission_digest=settings.admission_digest,
        now=NOW,
    )
    lease = scheduler.acquire(
        settings.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=settings.admission_digest,
        deadline=NOW + timedelta(seconds=10),
        now=NOW,
    )
    cancel_run(tmp_path, directory, settings.run_id)
    with pytest.raises(SchedulerError, match="cancelled"):
        scheduler.record_start(
            lease, authenticated=worker, live_admission_digest=settings.admission_digest, now=NOW
        )
    task = scheduler.inspect(settings.package_id)
    assert task is not None
    assert task.phase is TaskPhase.LEASED


def test_scheduler_rejects_new_unsealed_work_by_default(tmp_path: Path) -> None:
    directory = _checkout(tmp_path)
    frozen = plan_work_package(tmp_path, FEATURE, "T001", directory, _request("accounts"))
    legacy = WorkPackage(
        scope=frozen.scope,
        package_id="legacy-owner-input",
        run_id="informal-run",
        input_digest="a" * 64,
        admission_digest="b" * 64,
        resources=(),
        budget_units=1,
    )
    scheduler, _, _, _, _ = _scheduler(directory, frozen.scope)
    with pytest.raises(SchedulerError, match="unsealed|frozen input"):
        scheduler.plan(legacy, now=NOW)


def test_current_inputs_cannot_rebind_an_older_run_to_a_new_provider(tmp_path: Path) -> None:
    directory = _checkout(tmp_path)
    original = plan_work_package(tmp_path, FEATURE, "T001", directory, _request("accounts"))
    enqueue_run(tmp_path, FEATURE, "T001", directory, original.run_id)
    (tmp_path / ".specify/integration.json").write_text(
        '{"version":"1.5.0","integration":"claude"}'
    )
    latest = plan_work_package(tmp_path, FEATURE, "T001", directory, _request("accounts"))
    assert latest.frozen_inputs is not None
    rebound = latest.model_copy(
        update={
            "run_id": original.run_id,
            "package_id": latest.frozen_inputs.package_id(original.run_id),
        }
    )
    assert check_work_package(rebound, directory).status == "current"
    scheduler, _, _, _, _ = _scheduler(directory, original.scope)
    with pytest.raises(SchedulerError, match="durable run binding"):
        scheduler.plan(rebound, now=NOW)


def test_legacy_record_remains_readable_and_cannot_gain_dispatch_authority_on_reopen(
    tmp_path: Path,
) -> None:
    directory = _checkout(tmp_path)
    package = plan_work_package(tmp_path, FEATURE, "T001", directory, _request("accounts"))
    legacy = WorkPackage(
        scope=package.scope,
        package_id="old-package",
        run_id="informal-run",
        input_digest="a" * 64,
        admission_digest="b" * 64,
        resources=(),
        budget_units=1,
    )
    scheduler, coordinator, _, _, roster = _scheduler(directory, legacy.scope)
    original = TaskState(package=legacy, phase=TaskPhase.PLANNED, revision=1, updated_at=NOW)
    store = LocalEventStore(directory, create=False)
    state = original.model_dump(mode="json")
    assert "legacy_admission" not in state
    store.append(
        legacy.scope,
        EventInput(
            event_id="historical-scheduler-record",
            actor_id=coordinator.actor_id,
            kind="scheduler.task-state",
            correlation_id="scheduler-v1",
            payload={
                "schema_version": 1,
                "coordinator": asdict(coordinator),
                "limits": scheduler._limits.model_dump(mode="json"),
                "state": state,
            },
        ),
    )
    assert scheduler.inspect(legacy.package_id) == original
    compatibility = DurableScheduler(
        store, coordinator, roster, scheduler._limits, allow_legacy_admission=True
    )
    assert compatibility.plan(legacy, now=NOW) == original
    with pytest.raises(SchedulerError, match="unsealed"):
        compatibility.admit(
            legacy.package_id,
            reviewed_digest=legacy.digest,
            live_admission_digest=legacy.admission_digest,
            now=NOW,
        )
    new_compatibility = legacy.model_copy(update={"package_id": "explicit-legacy"})
    assert compatibility.plan(new_compatibility, now=NOW).legacy_admission
    with pytest.raises(SchedulerError, match="unsealed"):
        scheduler.admit(
            new_compatibility.package_id,
            reviewed_digest=new_compatibility.digest,
            live_admission_digest=new_compatibility.admission_digest,
            now=NOW,
        )
    assert scheduler.request_cancel(legacy.package_id, now=NOW).phase is TaskPhase.CANCELLED
