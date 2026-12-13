import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration.runs import RunPlanningError, cancel_run, read_run_events, show_run
from alveo.storage import supports_fixed_wal

REQUEST = "change.md"
BODY = "Add keyboard navigation to the product filter.\n"


def register(root: Path, provider: str = "none") -> None:
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "specification": {"provider": provider, "required": provider != "none"},
            "team": {"mode": "elastic"},
            "quality": {"max_repair_attempts": 0},
        }
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))


@pytest.fixture
def workspace(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "product"
    project.mkdir()
    register(project)
    (project / REQUEST).write_text(BODY)
    journal = tmp_path / "journal"
    journal.mkdir(mode=0o700)
    return project, journal


def run(workspace: tuple[Path, Path], action: str, *args: str):
    root, store = workspace
    return CliRunner().invoke(
        app, ["run", action, *args, "--root", str(root), "--store", str(store), "--json"]
    )


def preview(workspace: tuple[Path, Path], *args: str) -> dict:
    result = run(workspace, "plan", "--request", REQUEST, *args)
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_plan_pins_existing_request_bytes_without_copying_text(workspace) -> None:
    project, journal = workspace
    report = preview(workspace)
    assert report == preview(workspace)
    assert report["provider"] == "none"
    assert report["lifecycle"] == "ai-dlc"
    assert report["team_mode"] == "elastic"
    assert report["request"] == {
        "path": REQUEST,
        "sha256": hashlib.sha256(BODY.encode()).hexdigest(),
    }
    assert report["lifecycle_binding"]["depth"] == "standard"
    assert set(report["lifecycle_binding"]["gates"]) >= {"policy-check", "independent-review"}
    assert report["execution_available"] is False
    assert preview(workspace, "--risk", "high")["lifecycle_binding"]["depth"] == "spec"
    assert BODY.strip() not in json.dumps(report)
    assert list(journal.iterdir()) == []
    assert not (project / ".specify").exists()


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_request_approval_is_revalidated_and_cancelled_idempotently(workspace) -> None:
    project, journal = workspace
    report = preview(workspace)
    request_path = project / REQUEST
    request_path.write_text("Add a keyboard shortcut to the filter.\n")
    refused = run(workspace, "enqueue", "--request", REQUEST, "--approve-plan", report["digest"])
    assert refused.exit_code == 2 and "Approval does not match" in refused.stderr
    assert list(journal.iterdir()) == []

    reviewed = preview(workspace)
    enqueue_args = ("--request", REQUEST, "--approve-plan", reviewed["digest"])
    queued = run(workspace, "enqueue", *enqueue_args)
    assert queued.exit_code == 0, queued.output
    receipt = json.loads(queued.stdout)
    assert receipt["run_id"] == reviewed["digest"]
    for spec_kit_api in (show_run, cancel_run, read_run_events):
        with pytest.raises(RunPlanningError, match="registered Spec Kit project"):
            spec_kit_api(project, journal, receipt["run_id"])
    assert json.loads(run(workspace, "show", receipt["run_id"]).stdout) == receipt
    assert json.loads(run(workspace, "check", receipt["run_id"]).stdout)["freshness"] == "current"
    request_path.write_text(BODY)
    stale = run(workspace, "check", receipt["run_id"])
    assert stale.exit_code == 2 and json.loads(stale.stdout)["freshness"] == "stale"
    request_path.unlink()
    missing = run(workspace, "check", receipt["run_id"])
    assert missing.exit_code == 2 and json.loads(missing.stdout)["freshness"] == "blocked"
    cancelled = run(workspace, "cancel", receipt["run_id"])
    assert cancelled.exit_code == 0, cancelled.output
    assert json.loads(cancelled.stdout)["state"] == "cancelled"
    assert run(workspace, "cancel", receipt["run_id"]).stdout == cancelled.stdout
    request_path.write_text("Add a keyboard shortcut to the filter.\n")
    assert run(workspace, "enqueue", *enqueue_args).stdout == cancelled.stdout
    assert not (project / ".specify").exists()
    for path in journal.iterdir():
        if path.is_file():
            assert b"Add a keyboard shortcut" not in path.read_bytes()


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_another_journal_and_new_registration_cannot_use_an_old_approval(
    workspace, tmp_path
) -> None:
    project, store = workspace
    original = preview(workspace)
    elsewhere = tmp_path / "other"
    elsewhere.mkdir(mode=0o700)
    args = ("--request", REQUEST, "--approve-plan", original["digest"])
    assert run((project, elsewhere), "enqueue", *args).exit_code == 2
    assert not list(elsewhere.iterdir())
    assert run(workspace, "enqueue", *args).exit_code == 0
    detach = compile_detach(project)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    register(project)
    assert run(workspace, "show", original["digest"]).exit_code == 2
    assert run(workspace, "enqueue", *args).exit_code == 2
    assert preview(workspace)["digest"] != original["digest"]
    assert list(store.iterdir())


def test_request_selector_refuses_provider_conflicts_and_mixed_input(workspace, tmp_path) -> None:
    spec_project = tmp_path / "spec"
    spec_project.mkdir()
    register(spec_project, "spec-kit")
    wrong_project = run((spec_project, workspace[1]), "plan", "--request", REQUEST)
    assert wrong_project.exit_code == 2 and "without SDD" in wrong_project.stderr
    mixed = run(workspace, "plan", "--feature", "specs/001", "--task", "T001", "--request", REQUEST)
    assert mixed.exit_code == 2 and "Choose either" in mixed.stderr


@pytest.mark.parametrize(
    "name", ["../outside.md", ".private.md", "linked.md", "empty.md", "secret.md"]
)
def test_request_rejects_unsafe_sources_without_echoing_content(workspace, tmp_path, name) -> None:
    project, journal = workspace
    marker = "synthetic-credential-for-request"
    outside = tmp_path / "outside.md"
    outside.write_text("Outside project")
    (project / "linked.md").symlink_to(outside)
    (project / ".private.md").write_text("Private note")
    (project / "empty.md").write_text(" \n")
    (project / "secret.md").write_text("api_key: " + marker)
    result = run(workspace, "plan", "--request", name)
    assert result.exit_code == 2 and "request" in result.stderr.lower()
    assert marker not in result.output
    assert not list(journal.iterdir())


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_direct_employee_request_approval_and_revalidation(workspace, tmp_path, monkeypatch):
    import fcntl
    import os

    from dulwich.repo import Repo

    from alveo.bootstrap.workspace import bind_workspace
    from alveo.config.workspace import WorkspaceManifest
    from alveo.storage import LocalEventStore

    project, journal = workspace
    with Repo.init(project):
        pass
    notes = tmp_path / "notes"
    notes.mkdir()
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    monkeypatch.setenv("ALVEO_WORKSPACE_STORE", str(store))
    data = {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "roots": {"repo": "repository", "notes": "knowledge"},
        "employees": {
            "alex": {
                "revision": "1.0.0",
                "runtimes": ["codex"],
                "role": {"namespace": "alveo", "id": "frontend", "version": "1.0.0"},
            }
        },
        "projects": {
            "delivery": {
                "kind": "software",
                "repositories": ["repo"],
                "assignments": {"ui": {"employee": "alex", "runtime": "codex"}},
            }
        },
    }

    def bind():
        args = WorkspaceManifest.model_validate(data), store, {"repo": project, "notes": notes}
        bind_workspace(*args, approval=bind_workspace(*args)["digest"])

    bind()
    selection = ("--workspace", "studio", "--employee", "alex")
    reviewed = preview(workspace, *selection)
    assert reviewed["assignment"]["role"]["id"] == "frontend"
    assert reviewed["assignment"]["runtime"] == "codex"
    assert str(store) not in json.dumps(reviewed)
    assert not reviewed["execution_available"]
    assert "independent-review" in reviewed["lifecycle_binding"]["gates"]
    assert reviewed["digest"] != preview(workspace)["digest"]
    enqueue = ("--request", REQUEST, "--approve-plan", reviewed["digest"])
    assert run(workspace, "enqueue", *enqueue).exit_code == 2
    assert not list(journal.iterdir())
    original = LocalEventStore.append
    checks = []

    def competing_binding(self, scope, event, **options):
        if event.kind == "run.planned":
            fd = os.open(store, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with pytest.raises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                checks.append(event.kind)
            finally:
                os.close(fd)
        return original(self, scope, event, **options)

    monkeypatch.setattr(LocalEventStore, "append", competing_binding)
    queued = run(workspace, "enqueue", *enqueue, *selection)
    assert queued.exit_code == 0, queued.output
    assert checks == ["run.planned"]
    run_id = reviewed["digest"]
    assert run(workspace, "check", run_id).exit_code == 0
    monkeypatch.delenv("ALVEO_WORKSPACE_STORE")
    assert run(workspace, "check", run_id).exit_code == 2
    assert run(workspace, "check", run_id, "--workspace-store", str(store)).exit_code == 0
    monkeypatch.setenv("ALVEO_WORKSPACE_STORE", str(store))
    data["employees"]["alex"]["revision"] = "1.1.0"
    bind()
    assert json.loads(run(workspace, "check", run_id).stdout)["freshness"] == "stale"
    assert run(workspace, "enqueue", *enqueue, *selection).exit_code == 2
    data["projects"]["delivery"].pop("assignments")
    bind()
    assert json.loads(run(workspace, "check", run_id).stdout)["freshness"] == "blocked"
    assert run(workspace, "enqueue", *enqueue, *selection).exit_code == 2
    assert run(workspace, "cancel", run_id).exit_code == 0
