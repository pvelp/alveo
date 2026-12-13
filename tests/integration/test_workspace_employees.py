import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def declaration() -> dict:
    employee = {
        "revision": "1.0.0",
        "role": {"namespace": "alveo", "id": "architect", "version": "1.0.0"},
        "runtimes": ["codex", "claude-code"],
    }
    return {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "roots": {"notes": "knowledge"},
        "employees": {"alex": employee},
        "projects": {
            name: {
                "kind": "software",
                "sources": ["notes"],
                "assignments": {"design": {"employee": "alex", "runtime": runtime}},
            }
            for name, runtime in (("app", "codex"), ("site", "claude-code"))
        },
    }


def test_owner_can_reuse_inspect_transfer_and_withdraw_one_assignment(tmp_path: Path) -> None:
    store = tmp_path / "store"
    root = tmp_path / "notes"
    store.mkdir(mode=0o700)
    root.mkdir()
    config = tmp_path / "workspace.json"
    manifest = declaration()
    config.write_text(json.dumps(manifest))
    runner = CliRunner(env={"ALVEO_WORKSPACE_STORE": str(store)})

    def invoke(*args: str) -> dict:
        result = runner.invoke(app, ["workspace", *args, "--json"])
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)

    bind = ("bind", "--config", str(config), "--root", f"notes={root}")
    preview = invoke(*bind)
    invoke(*bind, "--approve", preview["digest"])
    show = ("show", "studio")
    for project, runtime in (("app", "codex"), ("site", "claude-code")):
        assignment = invoke(*show, "--project", project, "--employee", "alex")
        assert assignment["scope"] == {"workspace": "studio", "project": project, "slot": "design"}
        assert assignment["runtime"] == runtime
        assert assignment["role"]["identity"]["id"] == "architect"
        assert assignment["granted_permissions"] == []
        assert str(root) not in json.dumps(assignment)
    portable = invoke("export", "studio")
    assert len(portable["employees"]["alex"]["role_sha256"]) == 64
    assert invoke(*show)["manifest"] == portable
    manifest["projects"]["app"].pop("assignments")
    config.write_text(json.dumps(manifest))
    update = invoke(*bind)
    invoke(*bind, "--approve", update["digest"])
    denied = runner.invoke(app, ["workspace", *show, "--project", "app", "--employee", "alex"])
    assert denied.exit_code == 2 and "no assignment" in denied.output.lower()
    assert invoke(*show, "--project", "site", "--employee", "alex")["runtime"] == "claude-code"
    assert runner.invoke(app, ["workspace", *bind, "--approve", preview["digest"]]).exit_code == 2
    portable["employees"]["alex"]["role_sha256"] = "0" * 64
    config.write_text(json.dumps(portable))
    assert runner.invoke(app, ["workspace", *bind]).exit_code == 2


@pytest.mark.parametrize("bad", ["runtime", "employee", "alias", "role", "department"])
def test_employee_binding_rejects_invalid_selection(tmp_path: Path, bad: str) -> None:
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "notes"
    notes.mkdir()
    config = tmp_path / "ws.json"
    manifest = declaration()
    assignments = manifest["projects"]["site"]["assignments"]
    if bad == "runtime":
        assignments["design"]["runtime"] = "openbot"
    elif bad == "employee":
        assignments["design"]["employee"] = "unknown"
    elif bad == "alias":
        assignments["review"] = assignments["design"]
    elif bad == "role":
        manifest["employees"]["alex"]["role"]["version"] = "9.0.0"
    else:
        manifest["employees"]["alex"]["department"] = "unlisted"
    config.write_text(json.dumps(manifest))
    result = CliRunner().invoke(
        app,
        [
            "workspace",
            "bind",
            "--store",
            str(store),
            "--config",
            str(config),
            "--root",
            f"notes={notes}",
        ],
    )
    assert result.exit_code == 2, result.output
    assert not list(store.iterdir())


def test_removed_profile_revision_cannot_be_redefined(tmp_path: Path) -> None:
    from alveo.bootstrap.workspace import bind_workspace
    from alveo.config.workspace import WorkspaceManifest

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "notes"
    notes.mkdir()

    def apply(data: dict) -> dict:
        manifest = WorkspaceManifest.model_validate(data)
        args = (manifest, store, {"notes": notes})
        preview = bind_workspace(*args)
        return bind_workspace(*args, approval=str(preview["digest"]))

    original = declaration()
    apply(original)
    removed = declaration()
    removed.pop("employees")
    for project in removed["projects"].values():
        project.pop("assignments")
    apply(removed)
    changed = declaration()
    changed["employees"]["alex"]["role"]["id"] = "qa"
    with pytest.raises(ValueError, match="revision"):
        apply(changed)
    changed["employees"]["alex"]["revision"] = "1.1.0"
    newer = apply(changed)
    assert apply(changed)["digest"] == newer["digest"]
    assert apply(original)["status"] == "bound"


def test_selected_lookup_only_depends_on_its_own_role(tmp_path: Path, monkeypatch) -> None:
    from alveo.bootstrap import workspace
    from alveo.config.workspace import WorkspaceManifest

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "notes"
    notes.mkdir()
    data = declaration()
    data["employees"]["sam"] = {
        **data["employees"]["alex"],
        "role": {"namespace": "alveo", "id": "qa", "version": "1.0.0"},
    }
    data["projects"]["site"]["assignments"]["design"]["employee"] = "sam"
    args = WorkspaceManifest.model_validate(data), store, {"notes": notes}
    preview = workspace.bind_workspace(*args)
    workspace.bind_workspace(*args, approval=str(preview["digest"]))
    roles = workspace._packaged_roles()
    changed = {
        ref: role.model_copy(update={"mission": "Changed packaged role"})
        if ref.id == "qa"
        else role
        for ref, role in roles.items()
    }
    monkeypatch.setattr(workspace, "_packaged_roles", lambda: changed)
    assert (
        workspace.workspace_employee_assignment(store, "studio", "app", "alex")["runtime"]
        == "codex"
    )
    with pytest.raises(ValueError, match="digest"):
        workspace.workspace_employee_assignment(store, "studio", "site", "sam")


def test_employee_identity_is_scoped_to_workspace_even_in_shared_store(tmp_path: Path) -> None:
    from alveo.bootstrap.workspace import bind_workspace, workspace_employee_assignment
    from alveo.config.workspace import WorkspaceManifest

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    for workspace_id, role_id in (("studio", "architect"), ("client", "qa")):
        notes = tmp_path / workspace_id
        notes.mkdir()
        data = declaration()
        data["workspace_id"] = workspace_id
        data["employees"]["alex"]["role"]["id"] = role_id
        args = WorkspaceManifest.model_validate(data), store, {"notes": notes}
        bind_workspace(*args, approval=str(bind_workspace(*args)["digest"]))
    for workspace_id, expected in (("studio", "architect"), ("client", "qa")):
        assignment = workspace_employee_assignment(store, workspace_id, "app", "alex")
        assert assignment["role"]["identity"]["id"] == expected
        assert assignment["scope"]["workspace"] == workspace_id


@pytest.fixture
def reviewed_team(tmp_path: Path):
    from alveo.bootstrap.workspace import bind_workspace
    from alveo.config.workspace import WorkspaceManifest

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "notes"
    notes.mkdir()
    data = declaration()
    data["employees"]["sam"] = data["employees"]["alex"].copy()
    data["employees"]["lee"] = {
        **data["employees"]["alex"],
        "role": {"namespace": "alveo", "id": "qa", "version": "1.0.0"},
    }
    data["projects"]["site"]["assignments"] = {
        "architecture": {"employee": "alex", "runtime": "claude-code"},
        "design": {"employee": "sam", "runtime": "codex"},
        "testing": {"employee": "lee", "runtime": "codex"},
    }
    args = WorkspaceManifest.model_validate(data), store, {"notes": notes}
    bind_workspace(*args, approval=str(bind_workspace(*args)["digest"]))
    runner = CliRunner(env={"ALVEO_WORKSPACE_STORE": str(store)})

    def show(project: str, *options: str):
        return runner.invoke(
            app, ["workspace", "show", "studio", "--project", project, *options, "--json"]
        )

    return show


def test_select_packaged_role_only_among_current_project_assignments(reviewed_team):
    unique = reviewed_team("app", "--role", "architect")
    assert unique.exit_code == 0, unique.output
    assert json.loads(unique.stdout)["employee"] == "alex"
    assert "sam" not in unique.stdout
    missing = reviewed_team("app", "--role", "qa")
    assert missing.exit_code == 2 and "no assigned employee" in missing.output.lower()
    assert "lee" not in missing.output
    ambiguous = reviewed_team("site", "--role", "architect")
    assert ambiguous.exit_code == 2 and "--employee" in ambiguous.output
    assert "alex" in ambiguous.output and "sam" in ambiguous.output
    chosen = reviewed_team("site", "--role", "architect", "--employee", "sam")
    assert chosen.exit_code == 0 and json.loads(chosen.stdout)["employee"] == "sam"
    mismatch = reviewed_team("site", "--role", "architect", "--employee", "lee")
    assert mismatch.exit_code == 2 and "role" in mismatch.output


def test_reviewer_selection_excludes_employee_across_assignments_and_runtimes(reviewed_team):
    peer = reviewed_team("site", "--role", "architect", "--review-of", "app/alex")
    assert peer.exit_code == 0, peer.output
    result = json.loads(peer.stdout)
    assert result["employee"] == "sam" and result["scope"]["slot"] == "design"
    assert result["granted_permissions"] == []
    for query in (
        ["--employee", "alex", "--review-of", "app/alex"],
        ["--role", "architect", "--review-of", "app/alex", "--review-of", "sam"],
        ["--employee", "sam", "--review-of", "sam"],
    ):
        rejected = reviewed_team("site", *query)
        assert rejected.exit_code == 2 and "independent" in rejected.output.lower()


@pytest.mark.parametrize("author", ["unknown", "app/sam", "unknown/alex", "app/alex/other", ""])
def test_review_requires_each_author_assignment_to_exist(reviewed_team, author: str):
    rejected = reviewed_team("site", "--role", "qa", "--review-of", author)
    assert rejected.exit_code == 2 and "author" in rejected.output.lower()
