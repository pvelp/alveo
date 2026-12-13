import hashlib
from pathlib import Path

import pytest
from dulwich.repo import Repo

from alveo.bootstrap.project import apply_plan, compile_plan, registration_status
from alveo.bootstrap.workspace import bind_employee, bind_workspace, workspace_employee_assignment
from alveo.bootstrap.workspace_team import with_starter
from alveo.config import BootstrapManifest
from alveo.config.models import RuntimeId
from alveo.config.workspace import WorkspaceManifest
from alveo.registry.catalog import load_builtin_catalog


def declaration(kind: str = "software") -> WorkspaceManifest:
    return WorkspaceManifest.model_validate(
        {
            "schema_version": 1,
            "workspace_id": "studio",
            "policy_revision": "local-v1",
            "roots": {"notes": "knowledge"},
            "projects": {"app": {"kind": kind, "sources": ["notes"]}},
        }
    )


@pytest.mark.parametrize(
    ("kind", "runtime"),
    [
        ("software", "codex"),
        ("hybrid", "claude-code"),
        ("software", "openbot"),
        ("hybrid", "generic"),
    ],
)
def test_starter_binds_every_packaged_slot_without_grants(
    tmp_path: Path, kind: str, runtime: RuntimeId
) -> None:
    original = declaration(kind)
    manifest = with_starter(original, runtime)
    assert original == declaration(kind)
    assert manifest.projects["app"].sources == ("notes",)
    assert manifest.projects["app"].kind == kind
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "notes"
    notes.mkdir()
    roots = {"notes": notes}
    preview = bind_workspace(manifest, store, roots)
    assert not list(store.iterdir())
    reviewed = WorkspaceManifest.model_validate(preview["manifest"])
    catalog = load_builtin_catalog()
    team = next(t for t in catalog.teams if t.identity.id == "software-engineering")
    roles = {role.identity: role for role in catalog.roles}
    slots = {member.id for member in team.members}
    assert reviewed.employees.keys() == reviewed.projects["app"].assignments.keys() == slots
    for member in team.members:
        profile = reviewed.employees[member.id]
        assert profile.revision == team.identity.version
        assert profile.role == member.role
        assert profile.runtimes == (runtime,)
        role_bytes = roles[member.role].model_dump_json().encode()
        assert profile.role_sha256 == hashlib.sha256(role_bytes).hexdigest()

    bind_workspace(with_starter(original, runtime), store, roots, approval=str(preview["digest"]))
    for member in team.members:
        selected = workspace_employee_assignment(store, "studio", "app", role_id=member.role.id)
        assert selected["scope"] == {"workspace": "studio", "project": "app", "slot": member.id}
        assert selected["employee"] == member.id
        assert selected["runtime"] == runtime
        assert selected["role"] == roles[member.role].model_dump(mode="json")
        assert selected["granted_permissions"] == []
    with pytest.raises(ValueError, match="No assigned employee"):
        workspace_employee_assignment(store, "studio", "app", role_id="finance-steward")
    with pytest.raises(ValueError, match="independent reviewer"):
        workspace_employee_assignment(store, "studio", "app", "backend", review_of=("backend",))


def test_starter_refuses_business_project() -> None:
    with pytest.raises(ValueError, match="software or hybrid"):
        with_starter(declaration("business"), "codex")


def test_employee_selection_requires_the_reviewed_runtime_and_registration(tmp_path: Path) -> None:
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    roots = {"notes": tmp_path / "notes", "code": tmp_path / "repo"}
    roots["notes"].mkdir()
    repo = roots["code"]
    Repo.init(repo, mkdir=True).close()
    local = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "app", "kind": "software", "roots": ["."]},
            "specification": {"provider": "none", "required": False},
        }
    )
    plan = compile_plan(local, repo)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    registration = registration_status(repo)
    data = declaration("hybrid").model_dump()
    data["roots"]["code"] = "repository"
    data["projects"]["app"]["repositories"] = ["code"]
    original = WorkspaceManifest.model_validate(data)
    manifest = with_starter(original, "claude-code")
    digest = str(bind_workspace(manifest, store, roots)["digest"])
    with pytest.raises(ValueError, match="approval"):
        bind_workspace(with_starter(original, "codex"), store, roots, approval=digest)
    assert not list(store.iterdir())
    bind_workspace(manifest, store, roots, approval=digest)
    selected = bind_employee(
        store,
        "studio",
        "quality-reviewer",
        root=repo,
        project_id="app",
        registration_instance=str(registration["registration_instance"]),
        registration_sha256=str(registration["registration_sha256"]),
    )
    assert selected.binding_sha256 == digest
    assert selected.runtime == "claude-code"
    assert selected.slot == selected.employee == selected.role.id == "quality-reviewer"
    role = next(role for role in load_builtin_catalog().roles if role.identity == selected.role)
    assert selected.skills == role.skills
    assert selected.role_sha256 == hashlib.sha256(role.model_dump_json().encode()).hexdigest()


def test_starter_refuses_ambiguous_project() -> None:
    data = declaration().model_dump()
    data["projects"]["another"] = {"kind": "software"}
    with pytest.raises(ValueError, match="one project"):
        with_starter(WorkspaceManifest.model_validate(data), "codex")


@pytest.mark.parametrize("assigned", [True, False])
def test_starter_refuses_to_replace_owner_profiles(assigned: bool) -> None:
    data = declaration().model_dump()
    data["employees"] = {
        "alex": {
            "revision": "2.0.0",
            "role": {"namespace": "alveo", "id": "qa", "version": "1.0.0"},
            "runtimes": ["codex"],
        }
    }
    if assigned:
        data["projects"]["app"]["assignments"] = {"qa": {"employee": "alex", "runtime": "codex"}}
    with pytest.raises(ValueError, match="employees"):
        with_starter(WorkspaceManifest.model_validate(data), "codex")
