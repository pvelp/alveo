import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.runs import plan_run
from alveo.storage import EventInput, LocalEventStore, supports_fixed_wal

_FEATURE = "specs/001-accounts"
_TASKS = "# Tasks\n\n- [ ] T001 [US1] Prepare the account view\n"


def _project(root: Path) -> Path:
    constitution = root / ".specify" / "memory" / "constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Project rules\n")
    feature = root / _FEATURE
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("# Accounts specification\n")
    (feature / "plan.md").write_text("# Accounts implementation plan\n")
    (feature / "tasks.md").write_text(_TASKS)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "example", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    return feature


def _cli(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alveo", *args],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )


def _plan(root: Path, store: Path) -> dict[str, object]:
    result = _cli(
        root,
        "run",
        "plan",
        "--feature",
        _FEATURE,
        "--task",
        "T001",
        "--store",
        str(store),
        "--json",
    )
    assert result.returncode == 0, result.stderr
    return dict(json.loads(result.stdout))


def _enqueue(root: Path, store: Path, approval: str) -> subprocess.CompletedProcess[str]:
    return _cli(
        root,
        "run",
        "enqueue",
        "--feature",
        _FEATURE,
        "--task",
        "T001",
        "--store",
        str(store),
        "--approve-plan",
        approval,
        "--json",
    )


def test_plan_freezes_registered_canonical_refs_without_creating_state(tmp_path: Path) -> None:
    feature = _project(tmp_path)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    plan = _plan(tmp_path, store)

    assert plan == _plan(tmp_path, store)
    assert plan["state"] == "planned"
    assert plan["provider"] == "spec-kit"
    assert plan["lifecycle"] == "ai-dlc"
    binding = plan["lifecycle_binding"]
    assert isinstance(binding, dict)
    assert len(binding["route_sha256"]) == 64
    assert binding == {
        "revision": 1,
        "checkpoint_owner": "alveo",
        "depth": "standard",
        "risk": "standard",
        "gates": ["policy-check"],
        "upstream_commit": "a278ff752ef08068e491adaebd191767e4e203d9",
        "route_sha256": binding["route_sha256"],
    }
    assert plan["task_id"] == "T001"
    assert plan["story_id"] == "US1"
    assert len(str(plan["digest"])) == 64
    paths = {artifact["path"] for artifact in json.loads(json.dumps(plan))["artifacts"]}
    assert paths == {
        ".specify/memory/constitution.md",
        f"{_FEATURE}/spec.md",
        f"{_FEATURE}/plan.md",
        f"{_FEATURE}/tasks.md",
    }
    assert not list(tmp_path.rglob("*.sqlite3"))
    assert not (tmp_path / ".specify" / "feature.json").exists()
    assert (feature / "tasks.md").read_text() == _TASKS


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs the concurrent WAL fix")
def test_existing_journal_plans_remain_checkable_after_lifecycle_binding(tmp_path: Path) -> None:
    _project(tmp_path)
    directory = tmp_path / "state"
    directory.mkdir(mode=0o700)
    plan = plan_run(tmp_path, _FEATURE, "T001", directory)
    payload = plan.payload()
    payload.pop("lifecycle_binding")
    legacy_id = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()
    LocalEventStore(directory).append(
        plan.project.scope,
        EventInput(
            event_id=legacy_id,
            actor_id="local-cli",
            kind="run.planned",
            correlation_id=legacy_id,
            payload=payload,
        ),
    )
    result = _cli(tmp_path, "run", "check", legacy_id, "--store", str(directory), "--json")
    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout) == {
        "current_digest": plan.digest,
        "freshness": "requires-review",
        "legacy_plan": True,
        "run_id": legacy_id,
    }
    shown = _cli(tmp_path, "run", "show", legacy_id, "--store", str(directory), "--json")
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout)["digest"] == legacy_id


def test_plan_requires_a_complete_open_canonical_task(tmp_path: Path) -> None:
    feature = _project(tmp_path)
    (feature / "tasks.md").write_text(_TASKS.replace("[ ]", "[x]"))
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    args = ("run", "plan", "--feature", _FEATURE, "--task", "T001", "--store", str(store))
    completed = _cli(tmp_path, *args)
    assert completed.returncode != 0
    assert "already complete" in completed.stderr.lower()

    (feature / "tasks.md").write_text(_TASKS)
    (feature / "plan.md").unlink()
    missing = _cli(tmp_path, *args)
    assert missing.returncode != 0
    assert "plan.md" in missing.stderr


def test_enqueue_rejects_stale_approval_before_opening_store(tmp_path: Path) -> None:
    feature = _project(tmp_path)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    prior = _plan(tmp_path, store)
    (feature / "spec.md").write_text("# Updated account requirements\n")

    rejected = _enqueue(tmp_path, store, str(prior["digest"]))

    assert rejected.returncode != 0
    assert "current run plan" in rejected.stderr.lower()
    assert not list(store.iterdir())


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires SQLite with the concurrent WAL fix")
def test_approved_plan_survives_restart_and_retries_without_updating_spec_kit(
    tmp_path: Path,
) -> None:
    project = tmp_path / "workspace"
    other_project = tmp_path / "other"
    feature = _project(project)
    _project(other_project)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    plan = _plan(project, store)

    queued = _enqueue(project, store, str(plan["digest"]))
    repeated = _enqueue(project, store, str(plan["digest"]))

    assert queued.returncode == repeated.returncode == 0, (queued.stderr, repeated.stderr)
    receipt = json.loads(queued.stdout)
    assert receipt == json.loads(repeated.stdout)
    assert receipt["state"] == "planned"
    assert receipt["sequence"] == 1
    assert receipt["run_id"] == plan["digest"]
    args = ("run", "show", receipt["run_id"], "--store", str(store), "--json")
    recovered = _cli(project, *args)
    assert recovered.returncode == 0, recovered.stderr
    assert json.loads(recovered.stdout) == receipt
    denied = _cli(other_project, *args)
    assert denied.returncode != 0
    assert not denied.stdout
    assert (feature / "tasks.md").read_text() == _TASKS


def test_show_does_not_create_an_uninitialized_store(tmp_path: Path) -> None:
    _project(tmp_path)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)

    result = _cli(tmp_path, "run", "show", "a" * 64, "--store", str(store), "--json")

    assert result.returncode != 0
    assert not list(store.iterdir())


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires SQLite with the concurrent WAL fix")
def test_run_check_detects_canonical_drift_without_mutating_the_receipt(tmp_path: Path) -> None:
    project = tmp_path / "workspace"
    feature = _project(project)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    plan = _plan(project, store)
    queued = _enqueue(project, store, str(plan["digest"]))
    assert queued.returncode == 0, queued.stderr
    receipt = json.loads(queued.stdout)
    run_id = receipt["run_id"]

    checked = _cli(project, "run", "check", run_id, "--store", str(store), "--json")
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout)["freshness"] == "current"

    (feature / "spec.md").write_text("# Changed after enqueue\n")
    checked = _cli(project, "run", "check", run_id, "--store", str(store), "--json")
    assert checked.returncode == 2, checked.stderr
    assert json.loads(checked.stdout)["freshness"] == "stale"

    (feature / "plan.md").unlink()
    checked = _cli(project, "run", "check", run_id, "--store", str(store), "--json")
    assert checked.returncode == 2, checked.stderr
    result = json.loads(checked.stdout)
    assert result["freshness"] == "blocked"
    assert "plan.md" in result["reason"]

    shown = _cli(project, "run", "show", run_id, "--store", str(store), "--json")
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout) == receipt


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires SQLite with the concurrent WAL fix")
def test_planned_run_can_be_cancelled_idempotently_without_changing_canonical_status(
    tmp_path: Path,
) -> None:
    project = tmp_path / "workspace"
    feature = _project(project)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    plan = _plan(project, store)
    run_id = str(plan["digest"])
    queued = _enqueue(project, store, run_id)
    assert queued.returncode == 0, queued.stderr

    args = ("run", "cancel", run_id, "--store", str(store), "--json")
    first = _cli(project, *args)
    again = _cli(project, *args)
    assert first.returncode == again.returncode == 0, (first.stderr, again.stderr)
    receipt = json.loads(first.stdout)
    assert receipt == json.loads(again.stdout)
    assert receipt["state"] == "cancelled"
    assert receipt["sequence"] == 1
    assert receipt["cancellation_sequence"] == 2

    queued_again = _enqueue(project, store, run_id)
    assert queued_again.returncode == 0, queued_again.stderr
    assert json.loads(queued_again.stdout) == receipt

    checked = _cli(project, "run", "check", run_id, "--store", str(store), "--json")
    assert checked.returncode == 2, checked.stderr
    assert json.loads(checked.stdout)["freshness"] == "blocked"
    assert (feature / "tasks.md").read_text() == _TASKS


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires SQLite with the concurrent WAL fix")
def test_check_observes_cancellation_committed_during_canonical_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alveo.orchestration import runs

    project = tmp_path / "workspace"
    _project(project)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    original = runs.plan_run
    plan = _plan(project, store)
    run_id = str(plan["digest"])
    queued = _enqueue(project, store, run_id)
    assert queued.returncode == 0, queued.stderr

    def cancel_during_scan(
        root: Path, feature: str, task_id: str, directory: Path, *, risk: RiskLevel = "standard"
    ) -> runs.RunPlan:
        current = original(root, feature, task_id, directory, risk=risk)
        runs.cancel_run(project, store, run_id)
        return current

    monkeypatch.setattr(runs, "plan_run", cancel_during_scan)
    assert runs.check_run(project, store, run_id)["freshness"] == "blocked"


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires SQLite with the concurrent WAL fix")
def test_a_reviewed_run_cannot_be_replayed_in_another_journal(tmp_path: Path) -> None:
    project = tmp_path / "workspace"
    _project(project)
    first, other = tmp_path / "first", tmp_path / "other"
    for store in (first, other):
        store.mkdir(mode=0o700)
    plan = _plan(project, first)

    queued = _enqueue(project, first, str(plan["digest"]))
    replay = _enqueue(project, other, str(plan["digest"]))

    assert queued.returncode == 0, queued.stderr
    assert replay.returncode != 0
    assert not list(other.iterdir())
    independent = _plan(project, other)
    assert independent["journal_id"] != plan["journal_id"]
    assert independent["digest"] != plan["digest"]


@pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs the concurrent WAL fix")
def test_elevated_risk_deepens_reviewed_plan_and_survives_revalidation(tmp_path: Path) -> None:
    _project(tmp_path)
    store = tmp_path / "state"
    store.mkdir(mode=0o700)
    base = _plan(tmp_path, store)
    args = ("--feature", _FEATURE, "--task", "T001", "--store", str(store), "--json")
    preview = _cli(tmp_path, "run", "plan", *args, "--risk", "high")
    assert preview.returncode == 0, preview.stderr
    plan = json.loads(preview.stdout)
    assert plan["digest"] != base["digest"]
    binding = plan["lifecycle_binding"]
    assert binding["risk"] == "high"
    assert binding["depth"] == "spec"
    assert "elevated-policy-review" in binding["gates"]
    assert "human-review" in binding["gates"]
    assert "policy-check" in binding["gates"]

    rejected = _cli(tmp_path, "run", "enqueue", *args, "--approve-plan", plan["digest"])
    assert rejected.returncode == 2, rejected.stdout
    queued = _cli(
        tmp_path, "run", "enqueue", *args, "--risk", "high", "--approve-plan", plan["digest"]
    )
    assert queued.returncode == 0, queued.stderr
    checked = _cli(tmp_path, "run", "check", plan["digest"], "--store", str(store), "--json")
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout)["freshness"] == "current"
