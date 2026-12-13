import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Event

import pytest
from test_local_request_runs import REQUEST, preview, register, run
from test_local_request_runs import workspace as workspace
from test_locked_skill_lifecycle import bundle

from alveo.orchestration.runs import check_run, enqueue_request_run
from alveo.registry import lifecycle
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.storage import _DATABASE_NAME, EventInput, LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def install(registry: RegistryLifecycle, directory: Path, version: str, **options):
    source, _ = bundle(directory, version, **options)
    plan = registry.plan_install(source)
    return registry.apply(plan, plan.digest, inputs=source)


def test_request_includes_approved_skill_and_power_pins_from_the_same_store(workspace, tmp_path):
    project, store = workspace
    before_install = preview(workspace)
    assert "registry" not in before_install

    registry = RegistryLifecycle(project, store)
    installed = install(
        registry, tmp_path, "1.0.0", power=True, variant="Private skill instructions"
    )
    reviewed = preview(workspace)
    binding = reviewed["registry"]
    reference = registry.generation_reference()
    assert reference is not None
    assert binding["generation"] == reference.model_dump(mode="json")
    assert binding["generation"]["revision"] == installed["revision"]
    assert binding["skills"][0]["identity"] == {
        "namespace": "studio",
        "id": "review",
        "version": "1.0.0",
    }
    assert binding["powers"][0]["identity"]["id"] == "review-power"
    assert binding["skills"][0]["sha256"] != binding["powers"][0]["sha256"]
    assert "Private skill instructions" not in json.dumps(reviewed)
    assert reviewed["digest"] != before_install["digest"]

    other_store = tmp_path / "other-store"
    other_store.mkdir(mode=0o700)
    assert "registry" not in preview((project, other_store))
    other_project = tmp_path / "other-project"
    other_project.mkdir()
    register(other_project)
    (other_project / REQUEST).write_text("Review the product UI.\n")
    assert "registry" not in preview((other_project, store))

    stale = run(
        workspace, "enqueue", "--request", REQUEST, "--approve-plan", before_install["digest"]
    )
    assert stale.exit_code == 2 and "Approval does not match" in stale.stderr
    queued = run(workspace, "enqueue", "--request", REQUEST, "--approve-plan", reviewed["digest"])
    assert queued.exit_code == 0, queued.output
    assert json.loads(queued.stdout)["registry"] == binding
    assert json.loads(queued.stdout)["execution_available"] is False
    assert "Private skill instructions" not in queued.stdout


def test_updates_and_revocations_require_fresh_review_without_rewriting_receipts(
    workspace, tmp_path
):
    registry = RegistryLifecycle(*workspace)
    install(registry, tmp_path, "1.0.0")
    reviewed = preview(workspace)
    args = ("--request", REQUEST, "--approve-plan", reviewed["digest"])
    queued = run(workspace, "enqueue", *args)
    assert queued.exit_code == 0, queued.output
    assert json.loads(run(workspace, "check", reviewed["digest"]).stdout)["freshness"] == "current"

    install(registry, tmp_path, "2.0.0")
    stale = run(workspace, "check", reviewed["digest"])
    assert stale.exit_code == 2 and json.loads(stale.stdout)["freshness"] == "stale"
    assert run(workspace, "enqueue", *args).exit_code == 2
    assert run(workspace, "show", reviewed["digest"]).stdout == queued.stdout

    newer = preview(workspace)
    skills = newer["registry"]["skills"]
    assert [skill["identity"]["version"] for skill in skills] == ["2.0.0"]
    revoke = registry.plan_revoke(skills[0]["sha256"])
    registry.apply(revoke, revoke.digest)
    assert preview(workspace)["registry"]["skills"] == []
    assert (
        run(workspace, "enqueue", "--request", REQUEST, "--approve-plan", newer["digest"]).exit_code
        == 2
    )


def test_tampered_lock_blocks_request_preview_and_check(workspace, tmp_path):
    receipt = install(RegistryLifecycle(*workspace), tmp_path, "1.0.0")
    reviewed = preview(workspace)
    queued = enqueue_request_run(workspace[0], REQUEST, workspace[1], reviewed["digest"])
    Path(receipt["locks"]["skills"]).write_text("{}\n")
    assert run(workspace, "plan", "--request", REQUEST).exit_code == 2
    blocked = run(workspace, "check", queued["run_id"])
    assert blocked.exit_code == 2
    assert json.loads(blocked.stdout)["freshness"] == "blocked"


def test_missing_registry_history_does_not_restore_preinstall_approval(workspace, tmp_path):
    _, store = workspace
    before_install = preview(workspace)
    registry = RegistryLifecycle(*workspace)
    install(registry, tmp_path, "1.0.0")
    active = preview(workspace)
    revoke = registry.plan_revoke(active["registry"]["skills"][0]["sha256"])
    registry.apply(revoke, revoke.digest)
    for path in store.glob(f"{_DATABASE_NAME}*"):
        path.unlink()

    blocked = run(workspace, "plan", "--request", REQUEST)
    assert blocked.exit_code == 2 and "registry history" in blocked.stderr
    replay = run(
        workspace, "enqueue", "--request", REQUEST, "--approve-plan", before_install["digest"]
    )
    assert replay.exit_code == 2 and "registry history" in replay.stderr
    assert not (store / _DATABASE_NAME).exists()


def test_unknown_event_in_registry_scope_blocks_request_preview(workspace, tmp_path):
    registry = RegistryLifecycle(*workspace)
    install(registry, tmp_path, "1.0.0")
    LocalEventStore(workspace[1]).append(
        registry.scope,
        EventInput(
            event_id="unrecognized-registry-row",
            kind="test.unrecognized",
            actor_id="test-owner",
            correlation_id="unknown-stream",
            payload={},
        ),
    )
    blocked = run(workspace, "plan", "--request", REQUEST)
    assert blocked.exit_code == 2 and "registry journal" in blocked.stderr


def test_registry_commit_waits_for_request_enqueue(workspace, tmp_path, monkeypatch):
    project, store = workspace
    registry = RegistryLifecycle(*workspace)
    install(registry, tmp_path, "1.0.0")
    reviewed = preview(workspace)
    update, _ = bundle(tmp_path, "2.0.0")
    change = registry.plan_install(update)
    appending = Event()
    finish = Event()
    registry_waiting = Event()
    registry_entered = Event()
    original_append = LocalEventStore.append
    project_lock = lifecycle._lock_project

    def held_append(self, scope, event, **options):
        if event.kind == "run.planned":
            appending.set()
            assert finish.wait(10)
        return original_append(self, scope, event, **options)

    @contextmanager
    def observed_lock(root):
        registry_waiting.set()
        with project_lock(root):
            registry_entered.set()
            yield

    monkeypatch.setattr(LocalEventStore, "append", held_append)
    monkeypatch.setattr(lifecycle, "_lock_project", observed_lock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(enqueue_request_run, project, REQUEST, store, reviewed["digest"])
        try:
            assert appending.wait(10)
            installed = pool.submit(registry.apply, change, change.digest, inputs=update)
            assert registry_waiting.wait(10)
            assert not registry_entered.is_set()
        finally:
            finish.set()
        assert pending.result(timeout=10)["registry"] == reviewed["registry"]
        installed.result(timeout=10)
    assert check_run(project, store, reviewed["digest"], provider=None)["freshness"] == "stale"
