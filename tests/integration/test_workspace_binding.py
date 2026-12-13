from pathlib import Path

import pytest


def request():
    from alveo.config.workspace import WorkspaceManifest

    return WorkspaceManifest.model_validate(
        {
            "schema_version": 1,
            "workspace_id": "alpha",
            "policy_revision": "policy-v1",
            "roots": {"notes": "vault"},
            "projects": {"product": {"kind": "business", "sources": ["notes"]}},
        }
    )


def vault(path: Path) -> Path:
    (path / ".obsidian").mkdir(parents=True)
    return path


def test_preview_is_read_only_and_exact_approval_survives_retry(tmp_path: Path):
    from alveo.bootstrap.workspace import bind_workspace, export_workspace, show_workspace

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = vault(tmp_path / "notes")
    roots = {"notes": notes}
    manifest = request()
    preview = bind_workspace(manifest, store, roots)
    assert preview["status"] == "preview"
    assert not list(store.iterdir())
    assert preview["bindings"]["notes"]["path"] == str(notes)
    with pytest.raises(ValueError):
        bind_workspace(manifest, store, roots, approval="0" * 64)
    assert not list(store.iterdir())
    for _ in range(2):
        receipt = bind_workspace(manifest, store, roots, approval=preview["digest"])
        assert receipt["status"] == "bound"
        assert receipt["digest"] == preview["digest"]
    assert show_workspace(store, "alpha")["digest"] == preview["digest"]
    assert export_workspace(store, "alpha") == manifest.model_dump(mode="json")


def test_rebind_rejects_stale_preview_and_previous_approval(tmp_path: Path):
    from alveo.bootstrap.workspace import bind_workspace, show_workspace

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    roots = {"notes": vault(tmp_path / "a")}
    changed = {"notes": vault(tmp_path / "b")}
    manifest = request()
    first = bind_workspace(manifest, store, roots)["digest"]
    stale = bind_workspace(manifest, store, changed)["digest"]
    bind_workspace(manifest, store, roots, approval=first)
    with pytest.raises(ValueError):
        bind_workspace(manifest, store, changed, approval=stale)
    fresh = bind_workspace(manifest, store, changed)["digest"]
    assert fresh != stale
    bind_workspace(manifest, store, changed, approval=fresh)
    with pytest.raises(ValueError):
        bind_workspace(manifest, store, roots, approval=first)
    assert show_workspace(store, "alpha")["bindings"]["notes"]["path"] == str(changed["notes"])


def test_replaced_directory_blocks_approval_and_live_status_but_allows_portable_export(tmp_path):
    from alveo.bootstrap.workspace import bind_workspace, export_workspace, show_workspace

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    path = vault(tmp_path / "notes")
    manifest = request()
    roots = {"notes": path}
    digest = bind_workspace(manifest, store, roots)["digest"]
    bind_workspace(manifest, store, roots, approval=digest)
    path.rename(tmp_path / "saved")
    vault(path)
    with pytest.raises(ValueError):
        bind_workspace(manifest, store, roots, approval=digest)
    with pytest.raises(ValueError):
        show_workspace(store, "alpha")
    assert export_workspace(store, "alpha")["workspace_id"] == "alpha"


@pytest.mark.parametrize("layout", ["inside-store", "inside-source", "linked", "bad-marker"])
def test_source_scope_is_checked_before_review(tmp_path: Path, layout: str):
    from alveo.bootstrap.workspace import bind_workspace

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = vault(tmp_path / "notes")
    if layout == "inside-store":
        notes = vault(store / "source")
    elif layout == "inside-source":
        store = notes / "state"
        store.mkdir(mode=0o700)
    elif layout == "linked":
        alias = tmp_path / "alias"
        alias.symlink_to(notes, target_is_directory=True)
        notes = alias
    else:
        (notes / ".obsidian").rmdir()
        (notes / ".obsidian").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError):
        bind_workspace(request(), store, {"notes": notes})


@pytest.mark.parametrize("retry", [False, True])
def test_root_replaced_while_waiting_for_store_lock(tmp_path, monkeypatch, retry):
    import fcntl

    from alveo.bootstrap.workspace import bind_workspace

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = vault(tmp_path / "notes")
    roots = {"notes": notes}
    manifest = request()
    digest = bind_workspace(manifest, store, roots)["digest"]
    if retry:
        bind_workspace(manifest, store, roots, approval=digest)
    before = {p.name: p.read_bytes() for p in store.iterdir()}
    lock = fcntl.flock

    def replace_before_lock(fd, op):
        if op == fcntl.LOCK_EX:
            notes.rename(tmp_path / "original")
            vault(notes)
        return lock(fd, op)

    monkeypatch.setattr(fcntl, "flock", replace_before_lock)
    with pytest.raises(ValueError):
        bind_workspace(manifest, store, roots, approval=digest)
    assert {p.name: p.read_bytes() for p in store.iterdir()} == before


def register(repo: Path, project_id: str):
    from alveo.bootstrap.project import apply_plan, compile_plan, registration_status
    from alveo.config import BootstrapManifest

    local = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": project_id, "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    plan = compile_plan(local, repo)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    status = registration_status(repo)
    return {
        "root": repo,
        "project_id": project_id,
        "registration_instance": status["registration_instance"],
        "registration_sha256": status["registration_sha256"],
    }


def test_binding_pins_existing_repository_registration_without_exporting_it(tmp_path):
    import json

    from dulwich.repo import Repo

    from alveo.bootstrap.workspace import bind_workspace, export_workspace, show_workspace
    from alveo.config.workspace import WorkspaceManifest

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    repo = tmp_path / "repo"
    repo.mkdir()
    with Repo.init(repo):
        pass
    roots = {"notes": vault(tmp_path / "notes"), "code": repo}
    data = request().model_dump(mode="json")
    data["roots"]["code"] = "repository"
    data["projects"]["product"]["repositories"] = ["code"]
    manifest = WorkspaceManifest.model_validate(data)
    before = bind_workspace(manifest, store, roots)["digest"]
    registration = register(repo, "local-project")
    with pytest.raises(ValueError):
        bind_workspace(manifest, store, roots, approval=before)
    reviewed = bind_workspace(manifest, store, roots)
    binding = reviewed["bindings"]["code"]["registration"]
    assert binding["project_id"] == "local-project"
    assert binding["registration_instance"] == registration["registration_instance"]
    assert binding["provider"] == "none"
    bind_workspace(manifest, store, roots, approval=reviewed["digest"])
    assert "local-project" not in json.dumps(export_workspace(store, "alpha"))
    (repo / ".alveo" / "project.json").rename(repo / "saved.json")
    with pytest.raises(ValueError):
        show_workspace(store, "alpha")


@pytest.fixture
def registered_employee(tmp_path):
    from dulwich.repo import Repo

    from alveo.bootstrap.workspace import bind_workspace
    from alveo.config.workspace import WorkspaceManifest, workspace_schema

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    repo = tmp_path / "repo"
    repo.mkdir()
    with Repo.init(repo):
        pass
    registration = register(repo, "product")
    data = workspace_schema()["examples"][0]
    data["roots"]["code"] = "repository"
    data["projects"]["product"]["repositories"] = ["code"]
    roots = {"notes": vault(tmp_path / "notes"), "code": repo}
    manifest = WorkspaceManifest.model_validate(data)
    args = manifest, store, roots
    bind_workspace(*args, approval=bind_workspace(*args)["digest"])
    return manifest, store, roots, registration


def test_portable_employee_needs_fresh_approval_for_an_identical_project(
    registered_employee, tmp_path
):
    from dulwich.repo import Repo

    from alveo.bootstrap.workspace import bind_employee, bind_workspace, export_workspace
    from alveo.config.workspace import WorkspaceManifest

    _, store, roots, first = registered_employee
    original = bind_employee(store, "studio", "alex", **first)
    portable = export_workspace(store, "studio")
    portable["workspace_id"] = "client"
    repo = tmp_path / "other"
    Repo.init(repo, mkdir=True).close()
    second = register(repo, "product")
    assert first["registration_sha256"] == second["registration_sha256"]
    assert first["registration_instance"] != second["registration_instance"]
    args = WorkspaceManifest.model_validate(portable), store, {**roots, "code": repo}
    with pytest.raises(ValueError, match="approval"):
        bind_workspace(*args, approval=original.binding_sha256)
    bind_workspace(*args, approval=bind_workspace(*args)["digest"])
    with pytest.raises(ValueError, match="registration"):
        bind_employee(store, "studio", "alex", **second)
    with pytest.raises(ValueError, match="registration"):
        bind_employee(store, "client", "alex", **first)
    (roots["code"] / ".alveo/project.json").rename(tmp_path / "withdrawn")
    with pytest.raises(ValueError, match="registration"):
        bind_employee(store, "studio", "alex", **first)
    assert bind_employee(store, "client", "alex", **second).workspace == "client"


def test_employee_lookup_refuses_a_registration_withdrawn_during_selection(
    registered_employee, monkeypatch
):
    from alveo.bootstrap import workspace

    _, store, roots, registration = registered_employee
    project = roots["code"] / ".alveo" / "project.json"
    assert workspace.bind_employee(store, "studio", "alex", **registration).slot == "design"
    load = workspace.load_builtin_catalog

    def withdraw_registration():
        project.rename(project.with_suffix(".saved"))
        return load()

    monkeypatch.setattr(workspace, "load_builtin_catalog", withdraw_registration)
    with pytest.raises(ValueError, match="registration"):
        workspace.bind_employee(store, "studio", "alex", **registration)


@pytest.mark.parametrize("damage", ["unpinned", "missing-history", "different-profile"])
def test_cold_lookup_rejects_inconsistent_employee_records(registered_employee, damage):
    import hashlib
    import json

    from alveo.bootstrap.workspace import bind_employee, bind_workspace

    def canonical(value):
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()

    manifest, store, roots, registration = registered_employee
    path = store / "workspace-studio.binding"
    record = json.loads(path.read_bytes().partition(b"\n")[2])
    profile = record["manifest"]["employees"]["alex"]
    if damage == "unpinned":
        del profile["role_sha256"]
        record["employee_revisions"]["alex"]["1.0.0"] = hashlib.sha256(
            canonical(profile)
        ).hexdigest()
    elif damage == "missing-history":
        del record["employee_revisions"]
    else:
        profile["runtimes"] = ["codex"]
    body = canonical(record)
    digest = hashlib.sha256(body).hexdigest()
    packet = f"ALVEO-WORKSPACE/1 studio {digest}\n".encode() + body
    path.write_bytes(packet)
    with pytest.raises(ValueError, match="cannot be verified"):
        bind_employee(store, "studio", "alex", **registration)
    with pytest.raises(ValueError, match="cannot be verified"):
        bind_workspace(manifest, store, roots)
    assert path.read_bytes() == packet


def test_show_refuses_rebinding_during_root_verification(registered_employee, monkeypatch):
    from alveo.bootstrap import workspace

    manifest, store, roots, _ = registered_employee
    replacement = manifest.model_copy(update={"policy_revision": "policy-v2"})
    approval = workspace.bind_workspace(replacement, store, roots)["digest"]
    observe = workspace._registration_status_at

    def rebind_after_read(fd):
        status = observe(fd)
        monkeypatch.setattr(workspace, "_registration_status_at", observe)
        workspace.bind_workspace(replacement, store, roots, approval=approval)
        return status

    monkeypatch.setattr(workspace, "_registration_status_at", rebind_after_read)
    with pytest.raises(ValueError, match="changed"):
        workspace.show_workspace(store, "studio")
    assert workspace.show_workspace(store, "studio")["digest"] == approval


def test_role_change_during_apply_preserves_reviewed_binding(
    registered_employee, tmp_path, monkeypatch
):
    import fcntl
    import json

    from alveo.bootstrap.workspace import bind_workspace
    from alveo.registry import catalog

    manifest, store, roots, _ = registered_employee
    before = {p.name: p.read_bytes() for p in store.iterdir()}
    replacement = manifest.model_copy(update={"policy_revision": "policy-v2"})
    approval = bind_workspace(replacement, store, roots)["digest"]
    for kind in ("agents", "teams"):
        local = tmp_path / "catalog" / kind / "core.json"
        local.parent.mkdir(parents=True)
        local.write_bytes((catalog.files("alveo") / "catalog" / kind / "core.json").read_bytes())
    roles = tmp_path / "catalog/agents/core.json"
    data = json.loads(roles.read_bytes())
    architect = next(role for role in data["roles"] if role["identity"]["id"] == "architect")
    architect["mission"] = "Changed mission after approval."
    roles.write_text(json.dumps(data))
    lock = fcntl.flock

    def update_before_lock(fd, op):
        monkeypatch.setattr(catalog, "files", lambda package: tmp_path)
        return lock(fd, op)

    monkeypatch.setattr(fcntl, "flock", update_before_lock)
    with pytest.raises(ValueError, match="digest"):
        bind_workspace(replacement, store, roots, approval=approval)
    assert {p.name: p.read_bytes() for p in store.iterdir()} == before


@pytest.mark.parametrize("lookup", ["employee", "show", "apply"])
def test_live_lookup_checks_the_reviewed_directory_before_reading_git_metadata(
    registered_employee, monkeypatch, lookup
):
    import fcntl
    import os

    from dulwich.repo import Repo

    from alveo.bootstrap import workspace

    manifest, store, roots, registration = registered_employee
    repo = roots["code"]
    original = os.open

    def check_open(name, *args, **kwargs):
        assert name != "HEAD", "Read Git metadata from an unreviewed replacement"
        return original(name, *args, **kwargs)

    def replace_repo():
        repo.rename(repo.with_name("saved"))
        repo.mkdir()
        with Repo.init(repo):
            pass
        monkeypatch.setattr(os, "open", check_open)

    approval = workspace.bind_workspace(manifest, store, roots)["digest"]
    if lookup == "apply":
        lock = fcntl.flock

        def replace_before_lock(fd, op):
            replace_repo()
            return lock(fd, op)

        monkeypatch.setattr(fcntl, "flock", replace_before_lock)
    else:
        replace_repo()
    with pytest.raises(ValueError):
        if lookup == "employee":
            workspace.bind_employee(store, "studio", "alex", **registration)
        elif lookup == "apply":
            workspace.bind_workspace(manifest, store, roots, approval=approval)
        else:
            workspace.show_workspace(store, "studio")
