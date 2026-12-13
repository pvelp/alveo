import json
import time
from datetime import timedelta
from pathlib import Path

import pytest
from test_experience import FEATURE, NOW, _project
from test_locked_skill_lifecycle import bundle
from typer.testing import CliRunner

from alveo.cli import app
from alveo.orchestration.budget import BudgetLimits, DispatchBounds
from alveo.orchestration.packages import PackageRequest, check_work_package
from alveo.orchestration.runs import enqueue_run, plan_work_package
from alveo.orchestration.scheduler import (
    DurableScheduler,
    SchedulerError,
    SchedulerLimits,
    TaskPhase,
    WorkPackage,
)
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal
from alveo.storage import LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def install(root: Path, store: Path):
    registry = RegistryLifecycle(root, store)
    source, _ = bundle(root, "1.0.0", power=True, variant="Private skill prose")
    plan = registry.plan_install(source)
    receipt = registry.apply(plan, plan.digest, inputs=source)
    return registry, receipt


def package_request(**extra) -> PackageRequest:
    return PackageRequest(
        policy_lock="policy.json",
        skill_lock="skills.json",
        criteria=("criteria.md",),
        resources=(),
        budget_units=1,
        timeout_seconds=30,
        dispatch_bounds=DispatchBounds(),
        **extra,
    )


def reopen(store: Path, package: WorkPackage):
    tenant, project = package.scope.tenant_id, package.scope.project_id
    owner = Principal(actor_id="owner", tenant_id=tenant, project_id=project)
    worker = Principal(actor_id="worker", tenant_id=tenant, project_id=project)
    roster = AuthorityRoster(
        tenant_id=tenant,
        project_id=project,
        assignments=(
            AuthorityAssignment(owner, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
        ),
    )
    limits = SchedulerLimits(
        max_leases=1,
        max_reserved_units=1,
        heartbeat_seconds=30,
        max_lease_seconds=60,
        dispatch_budget=BudgetLimits(max_steps=4),
    )
    return DurableScheduler(LocalEventStore(store), owner, roster, limits), worker


def ready(root, store, package):
    enqueue_run(root, FEATURE, "T001", store, package.run_id)
    scheduler, _ = reopen(store, package)
    scheduler.plan(package, now=NOW)
    return scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )


def test_revoking_skill_dependency_blocks_start_after_lease_and_journal_restart(tmp_path):
    store, _ = _project(tmp_path)
    registry, _ = install(tmp_path, store)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, package_request())
    task = ready(tmp_path, store, package)
    scheduler, worker = reopen(store, package)
    lease = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=task.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=30),
        now=NOW,
    )
    revoke = registry.plan_revoke(registry.run_binding().skills[0].sha256)
    registry.apply(revoke, revoke.digest)
    scheduler, worker = reopen(store, package)
    with pytest.raises(SchedulerError, match="registry"):
        scheduler.record_start(
            lease, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
        )
    assert scheduler.inspect(package.package_id).phase == TaskPhase.LEASED


def test_reopened_checkpoint_keeps_obligation_and_unresolved_refs_without_prose(tmp_path):
    store, _ = _project(tmp_path)
    registry, _ = install(tmp_path, store)
    (tmp_path / "decisions.md").write_text("Private acceptance obligations")
    (tmp_path / "questions.md").write_text("Private follow-up questions")
    request = package_request(obligations=("decisions.md",), unresolved=("questions.md",))
    request_file = tmp_path / "request.json"
    request_file.write_text(request.model_dump_json())
    args = ["--root", str(tmp_path), "--store", str(store)]
    preview = CliRunner().invoke(
        app, ["run", "package", str(request_file), "--feature", FEATURE, "--task", "T001", *args]
    )
    assert preview.exit_code == 0, preview.output
    assert "Private" not in preview.output
    package = WorkPackage.model_validate_json(preview.stdout)
    ready(tmp_path, store, package)
    scheduler, _ = reopen(store, package)
    restored = scheduler.inspect(package.package_id).package
    assert restored == package
    assert restored.frozen_inputs.registry == registry.run_binding()
    refs = {ref.role: ref.path for ref in restored.frozen_inputs.refs}
    assert refs["obligation"] == "decisions.md" and refs["unresolved"] == "questions.md"
    assert "Private" not in restored.model_dump_json()
    archive = tmp_path / "reviewed.json"
    archive.write_text(preview.stdout)
    check = ["run", "check-package", str(archive), *args]
    assert CliRunner().invoke(app, check).exit_code == 0
    (tmp_path / "questions.md").write_text("Updated follow-up")
    changed = CliRunner().invoke(app, check)
    assert changed.exit_code == 2
    assert json.loads(changed.stdout)["changed"] == ["unresolved:questions.md"]
    (tmp_path / FEATURE / "spec.md").write_text("Revised requirement")
    assert f"spec:{FEATURE}/spec.md" in check_work_package(restored, store).changed


def test_pre_registry_package_keeps_wire_identity_and_cannot_ignore_first_install(tmp_path):
    store, _ = _project(tmp_path)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, package_request())
    wire = package.model_dump_json()
    assert '"registry"' not in wire and '"obligations"' not in wire and '"unresolved"' not in wire
    assert check_work_package(WorkPackage.model_validate_json(wire), store).status == "current"
    _, receipt = install(tmp_path, store)
    assert check_work_package(package, store).changed == ("registry",)
    current = plan_work_package(tmp_path, FEATURE, "T001", store, package_request())
    Path(receipt["locks"]["powers"]).write_text("{}")
    assert check_work_package(current, store).status == "blocked"


def test_private_learning_promotion_preserves_current_package_registry_pins(tmp_path):
    from test_learning_promotion import environment, evidence

    from alveo.learning.promotion import PromotionJournal

    service, receipt, keys, feed = environment(tmp_path, artifact_id="review", version="2.0.0")
    store = tmp_path / "state"
    registry, _ = install(tmp_path, store)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, package_request())
    before = registry.run_binding()
    assert before.skills[0].identity.id == "review"
    assert before.skills[0].identity.version == "1.0.0"
    authority = service.load().model_copy(update={"baseline_sha256": before.skills[0].sha256})
    service = PromotionJournal(service.candidates, lambda: authority)
    packet = evidence(receipt, feed.scope, baseline_sha256=before.skills[0].sha256)
    for action, actor in (
        ("review", "reviewer"),
        ("evaluate", "grader"),
        ("approve", "human"),
        ("promote", "release"),
    ):
        ev = packet if action == "evaluate" else None
        command = service.preview(receipt.receipt_id, action, int(time.time()) + 600, ev)
        status = service.apply(command, keys[actor].sign(command.signing_bytes()), ev)
    assert status.state == "released-private"
    assert registry.run_binding() == before == package.frozen_inputs.registry
    assert check_work_package(package, store).status == "current"


def test_registry_commit_cannot_interleave_between_start_recheck_and_append(tmp_path, monkeypatch):
    import fcntl
    import os

    store, _ = _project(tmp_path)
    install(tmp_path, store)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, package_request())
    task = ready(tmp_path, store, package)
    scheduler, worker = reopen(store, package)
    lease = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=task.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=30),
        now=NOW,
    )
    original = LocalEventStore.append
    checked = []

    def competing_writer(self, scope, event, **options):
        if event.kind == "scheduler.task-state":
            target = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with pytest.raises(BlockingIOError):
                    fcntl.flock(target, fcntl.LOCK_EX | fcntl.LOCK_NB)
                checked.append(event.payload["transition"])
            finally:
                os.close(target)
        return original(self, scope, event, **options)

    monkeypatch.setattr(LocalEventStore, "append", competing_writer)
    scheduler.record_start(
        lease, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    assert checked == ["task.started"]


def test_package_snapshot_is_scoped_to_registration_and_journal(tmp_path):
    project = tmp_path / "first"
    other = tmp_path / "second"
    store, _ = _project(project)
    independent, _ = _project(other)
    registry, _ = install(project, store)
    request = package_request()
    package = plan_work_package(project, FEATURE, "T001", store, request)
    assert package.frozen_inputs.registry == registry.run_binding()
    for root, directory in ((other, store), (project, independent)):
        foreign = plan_work_package(root, FEATURE, "T001", directory, request)
        assert foreign.frozen_inputs.registry is None
        assert foreign.digest != package.digest
    assert check_work_package(package, independent).status == "blocked"


def test_revalidation_of_earlier_package_blocks_on_updated_constitution(tmp_path):
    store, _ = _project(tmp_path)
    install(tmp_path, store)
    package = plan_work_package(tmp_path, FEATURE, "T001", store, package_request())
    ready(tmp_path, store, package)
    scheduler, worker = reopen(store, package)
    (tmp_path / ".specify/memory/constitution.md").write_text("New review requirements")
    state = scheduler.inspect(package.package_id)
    with pytest.raises(SchedulerError, match="constitution"):
        scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=state.revision,
            live_admission_digest=package.admission_digest,
            deadline=NOW + timedelta(seconds=30),
            now=NOW,
        )
    assert scheduler.inspect(package.package_id) == state
