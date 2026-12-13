import json
import re
from urllib.parse import unquote

import pytest
import yaml
from dulwich.repo import Repo
from test_workspace_employees import declaration
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.bootstrap.workspace import bind_workspace
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.config.workspace import WorkspaceManifest


@pytest.fixture
def dashboard(tmp_path):
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / ".obsidian" / "settings.json").write_text("private-settings")
    (vault / "Decisions #1.md").write_text("private decision")
    (vault / "risk.md").write_text("private blocker")
    repo = tmp_path / "repo"
    Repo.init(repo, mkdir=True).close()
    feature = repo / "specs/001-site"
    feature.mkdir(parents=True)
    (repo / ".specify/memory").mkdir(parents=True)
    (repo / ".specify/memory/constitution.md").write_text("policy")
    (feature / "spec.md").write_text("spec")
    (feature / "plan.md").write_text("plan")
    tasks = feature / "tasks.md"
    tasks.write_text("- [x] T001 Done\n- [ ] T002 Internal ticket\n")
    bootstrap = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "app", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(bootstrap, repo)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    raw = declaration()
    raw["roots"] = {"notes": "vault", "repo": "repository"}
    raw["projects"]["app"]["repositories"] = ["repo"]
    roots = {"notes": vault, "repo": repo}
    manifest = WorkspaceManifest.model_validate(raw)
    bind_workspace(
        manifest, store, roots, approval=bind_workspace(manifest, store, roots)["digest"]
    )

    def invoke(*args, code=0):
        res = CliRunner().invoke(
            app,
            [
                "knowledge",
                "dashboard",
                "studio",
                "--project",
                "app",
                "--vault",
                "notes",
                "--store",
                str(store),
                *args,
            ],
        )
        assert res.exit_code == code, (res.output, res.exception)
        return json.loads(res.stdout) if not code else res.output

    return vault, tasks, invoke


DETAILS = (
    "--repository",
    "repo",
    "--feature",
    "specs/001-site",
    "--decisions",
    "Decisions #1.md",
    "--blockers",
    "risk.md",
)


def test_dashboard_preview_refresh_and_links(dashboard):
    vault, tasks, invoke = dashboard
    preview = invoke(*DETAILS)
    assert not (vault / preview["directory"]).exists()
    assert "1/2" in preview["pages"]["Dashboard.md"]
    assert "T002" in preview["pages"]["Tasks.md"]
    assert "alex" in preview["pages"]["Agents.md"]
    assert "architect" in preview["pages"]["Roles.md"]
    assert "private decision" not in str(preview)
    receipt = invoke(*DETAILS, "--approve", preview["digest"])
    assert receipt["status"] == "published"
    assert invoke(*DETAILS, "--approve", preview["digest"]) == receipt
    folder = vault / receipt["directory"]
    for path in folder.glob("*.md"):
        text = path.read_text()
        assert yaml.safe_load(text.split("---")[1])["audience"] == "internal"
        for link in re.findall(r"\]\(([^)]+)\)", text):
            assert (folder / unquote(link)).is_file()
    old = (folder / "Dashboard.md").read_bytes()
    tasks.write_text("- [x] T001 Done\n- [x] T002 Delivered\n")
    invoke(*DETAILS, "--approve", preview["digest"], code=2)
    refresh = (*DETAILS, "--previous", receipt["directory"])
    new = invoke(*refresh)
    assert "2/2" in new["pages"]["Dashboard.md"]
    invoke(*refresh, "--approve", new["digest"])
    assert (folder / "Dashboard.md").read_bytes() == old
    (folder / "Tasks.md").write_text("user change")
    invoke(*refresh, code=2)
    assert (folder / "Tasks.md").read_text() == "user change"
    assert (vault / ".obsidian/settings.json").read_text() == "private-settings"


def test_unknown_and_redacted_shared_dashboard(dashboard):
    vault, tasks, invoke = dashboard
    assert "unknown" in invoke()["pages"]["Dashboard.md"].lower()
    shared = invoke("--audience", "shared")
    for private in [
        "alex",
        "architect",
        "studio",
        "private",
        "Decisions #1",
        "Internal ticket",
        str(vault),
    ]:
        assert private not in str(shared["pages"])
    invoke("--audience", "shared", "--decisions", "risk.md", code=2)
    invoke("--repository", "repo", "--feature", "../outside", code=2)
    invoke("--previous", "../outside", code=2)
    (vault / "evil.md").symlink_to(tasks)
    invoke("--blockers", "evil.md", code=2)
    target = vault / shared["directory"]
    target.mkdir()
    (target / "Dashboard.md").write_text("other notes")
    invoke("--audience", "shared", "--approve", shared["digest"], code=2)
    assert (target / "Dashboard.md").read_text() == "other notes"


def test_dashboard_refuses_sensitive_or_generated_note_links(dashboard):
    vault, _, invoke = dashboard
    (vault / "secrets.md").write_text("private")
    invoke("--blockers", "secrets.md", code=2)
    preview = invoke()
    invoke("--approve", preview["digest"])
    invoke("--decisions", preview["directory"] + "/Decisions.md", code=2)


def test_dashboard_publication_does_not_replace_competing_folder(dashboard, monkeypatch):
    from alveo.knowledge import dashboard as module

    vault, _, invoke = dashboard
    preview = invoke(*DETAILS)
    target = vault / preview["directory"]
    publish = module.rename_no_replace

    def race(*args):
        target.mkdir()
        (target / "saved.md").write_text("concurrent edit")
        publish(*args)

    monkeypatch.setattr(module, "rename_no_replace", race)
    invoke(*DETAILS, "--approve", preview["digest"], code=2)
    assert (target / "saved.md").read_text() == "concurrent edit"
    assert not (target / "Dashboard.md").exists()
