"""One real coordinator journal with independent Git checkouts and dirty user files."""

import json
from datetime import timedelta

import pytest
from dulwich.repo import Repo
from test_package_staleness import FEATURE, NOW, _checkout, _request, _scheduler

from alveo.orchestration.packages import PackageRequest, check_work_package
from alveo.orchestration.runs import enqueue_run, plan_work_package
from alveo.orchestration.scheduler import SchedulerError
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def request(resource="contract:api", **changes):
    values = _request("accounts").model_dump(mode="json")
    values["resources"] = [resource]
    values["workspace"] = {
        "repositories": [
            {"id": "web", "root": "web", "writes": ["src/app.py"], "reads": ["shared.txt"]},
            {"id": "api", "root": "api", "writes": ["add.py"]},
        ],
        **changes,
    }
    return PackageRequest.model_validate_json(json.dumps(values))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    store = _checkout(root)
    for name in ("web", "api"):
        Repo.init(root / name, mkdir=True).close()
    (root / "web/src").mkdir()
    (root / "web/src/app.py").write_bytes(b"dirty\r\n")
    (root / "web/shared.txt").write_text("shared")
    (root / "web/private.txt").write_text("excluded")
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    return root, store, private


def start(project, config):
    root, store, _ = project
    package = plan_work_package(root, FEATURE, "T001", store, config)
    enqueue_run(root, FEATURE, "T001", store, package.run_id)
    scheduler, _, worker, _, _ = _scheduler(store, package.scope)
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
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
    scheduler.record_start(
        token, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    return scheduler, worker, token, package


def allocate(project, config):
    from alveo.orchestration.workspaces import allocate_workspace

    scheduler, worker, token, package = start(project, config)
    job = allocate_workspace(scheduler, token, worker, project[2], clock=lambda: NOW)
    return job, scheduler, worker, token, package


def test_dirty_two_repo_checkout_and_bounded_staging(project):
    job, _, worker, _, package = allocate(project, request())
    web = job.directory / "web"
    api = job.directory / "api"
    assert (web / "src/app.py").read_bytes() == b"dirty\r\n"
    assert not (web / "private.txt").exists()
    assert job.environment["SPECIFY_FEATURE_DIRECTORY"] == FEATURE
    assert job.environment["SPECIFY_FEATURE_NO_PERSIST"] == "1"
    with Repo(web) as repo:
        assert repo.refs.read_ref(b"HEAD").startswith(b"ref: refs/heads/alveo-")
    (web / "src/app.py").write_text("changed")
    (api / "add.py").write_text("added")
    staged = job.stage(worker, clock=lambda: NOW)
    assert staged.package_sha256 == package.digest
    assert staged == job.stage(worker, clock=lambda: NOW)
    assert {(d.repository, d.path, d.after) for d in staged.changes} == {
        ("web", "src/app.py", b"changed"),
        ("api", "add.py", b"added"),
    }
    assert (project[0] / "web/src/app.py").read_bytes() == b"dirty\r\n"
    assert not (project[0] / "api/add.py").exists()


@pytest.mark.parametrize(
    "damage", ["extra", "link", "read", "budget", "stale", "cancel", "escape", "secret"]
)
def test_worker_output_cannot_escape_lease_or_file_selection(project, damage):
    job, scheduler, worker, token, package = allocate(project, request())
    web = job.directory / "web"
    output = web / "src/app.py"
    if damage == "extra":
        (web / ".extra").write_text("extra")
    elif damage == "link":
        output.unlink()
        output.symlink_to(project[0] / "web/private.txt")
    elif damage == "read":
        (web / "shared.txt").chmod(0o600)
        (web / "shared.txt").write_text("edited")
    elif damage == "budget":
        output.write_bytes(b"a" * 1048577)
    elif damage == "stale":
        (project[0] / "web/src/app.py").write_text("later edit")
        assert check_work_package(package, project[1]).status == "stale"
    elif damage == "cancel":
        scheduler.request_cancel(token.package_id, now=NOW)
    elif damage == "escape":
        web.rename(job.directory / "other")
        web.symlink_to(project[0] / "web")
    else:
        output.write_text("sk-" + "syntheticcredentialmarker" * 2)
    with pytest.raises((ValueError, OSError)):
        job.stage(worker, clock=lambda: NOW)


def test_monorepo_and_expiry(project):
    config = request(repositories=[{"id": "root", "root": ".", "writes": ["service.py"]}])
    job, _, worker, _, _ = allocate(project, config)
    (job.directory / "root/service.py").write_text("safe")
    assert len(job.stage(worker, clock=lambda: NOW).changes) == 1
    with pytest.raises(SchedulerError, match="expired"):
        job.stage(worker, clock=lambda: NOW + timedelta(seconds=11))


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        "../outside",
        "src/../b",
        "state/events.db",
        "controls/policy.json",
        FEATURE + "/tasks.md",
        ".git/config",
    ],
)
def test_sensitive_and_control_files_are_never_worker_targets(project, name):
    with pytest.raises(ValueError):
        plan_work_package(
            project[0],
            FEATURE,
            "T001",
            project[1],
            request(repositories=[{"id": "root", "root": ".", "writes": [name]}]),
        )


def second_lease(project, scheduler, first, config):
    from dataclasses import replace

    from alveo.orchestration.scheduler import DurableScheduler
    from alveo.security.authority import AuthorityAssignment, AuthorityRole, IdentityKind

    root, store, _ = project
    worker = replace(first, actor_id="second")
    extra = AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE)
    roster = replace(scheduler._roster, assignments=(*scheduler._roster.assignments, extra))
    engine = DurableScheduler(scheduler._store, scheduler._coordinator, roster, scheduler._limits)
    other = plan_work_package(root, FEATURE, "T002", store, config)
    enqueue_run(root, FEATURE, "T002", store, other.run_id)
    engine.plan(other, now=NOW)
    ready = engine.admit(
        other.package_id,
        reviewed_digest=other.digest,
        live_admission_digest=other.admission_digest,
        now=NOW,
    )
    return engine.acquire(
        other.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=other.admission_digest,
        deadline=NOW + timedelta(seconds=10),
        now=NOW,
    )


@pytest.mark.parametrize("kind", ["same", "read-write", "alias", "case", "shared", "parallel"])
def test_scoped_lock_serializes_only_conflicting_files_and_logical_resources(project, kind):
    scheduler, worker, _, _ = start(project, request())
    names = {
        "same": "src/app.py",
        "read-write": "shared.txt",
        "case": "src/APP.py",
        "alias": "src/app.py",
    }
    config = request(
        "contract:api" if kind == "shared" else "contract:web",
        repositories=[
            {
                "id": "alias" if kind == "alias" else "web",
                "root": "web",
                "writes": [names.get(kind, "parallel.py")],
            }
        ],
    )
    if kind == "parallel":
        assert second_lease(project, scheduler, worker, config).generation == 1
    else:
        with pytest.raises(SchedulerError, match="resource"):
            second_lease(project, scheduler, worker, config)


def test_whole_feature_holds_exclusive_lease_across_disjoint_repositories(project):
    scheduler, worker, _, _ = start(
        project, request(implementation={"mode": "feature", "tasks": ["T001", "T002"]})
    )
    with pytest.raises(SchedulerError, match="resource"):
        second_lease(
            project,
            scheduler,
            worker,
            request(
                "unrelated",
                repositories=[{"id": "api", "root": "api", "writes": ["independent.py"]}],
            ),
        )


def test_assignment_and_preimage_preserve_missing_vs_empty(project):
    job, _, worker, _, package = allocate(
        project, request(implementation={"mode": "feature", "tasks": ["T001", "T002"]})
    )
    job.environment.clear()
    assert job.environment["SPECIFY_FEATURE_DIRECTORY"] == FEATURE
    assert job.assignment.tasks == ("T001", "T002")
    assert job.assignment.tasks_sha256 == package.frozen_inputs.grouped_tasks_sha256
    (job.directory / "web/src/app.py").unlink()
    (job.directory / "api/add.py").write_bytes(b"")
    staged = job.stage(worker, clock=lambda: NOW)
    assert staged.assignment == job.assignment
    deleted, added = staged.changes
    assert deleted.apply_to(b"dirty\r\n") is None
    assert added.apply_to(None) == b""
    with pytest.raises(ValueError):
        deleted.apply_to(b"changed")
    with pytest.raises(ValueError):
        added.apply_to(b"")


def test_workspace_refuses_private_parent_inside_project_even_through_case_alias(project):
    from alveo.orchestration.workspaces import allocate_workspace

    root, _, _ = project
    scheduler, worker, token, _ = start(project, request())
    (root / "private").mkdir(mode=0o700)
    alias = root.with_name("PROJECT")
    parent = (alias if alias.exists() else root) / "private"
    with pytest.raises(ValueError, match="separate"):
        allocate_workspace(scheduler, token, worker, parent, clock=lambda: NOW)
    assert not list(parent.iterdir())


def test_unsealed_legacy_package_cannot_share_workspace(project):
    from alveo.orchestration.packages import workspace_conflict

    root, store, _ = project
    frozen = plan_work_package(root, FEATURE, "T001", store, request()).frozen_inputs
    assert workspace_conflict(frozen, None)
    assert workspace_conflict(None, frozen)
    assert not workspace_conflict(None, None)
