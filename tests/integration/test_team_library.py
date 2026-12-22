"""A packaged team installs only a reviewed registration in an unregistered project."""

import hashlib
import json

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.domain.roles import DefinitionRef
from alveo.registry import BuiltinCatalog, RegistryError, load_builtin_catalog

runner = CliRunner()
TEAMS = (
    "software-engineering",
    "secure-engineering",
    "security-research",
    "business-product-research",
    "content-production",
    "personal-finance-solo",
)


def registry(*args):
    result = runner.invoke(app, ["registry", *args])
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


def blocked(*args):
    result = runner.invoke(app, ["registry", *args])
    assert result.exit_code == 2 and not result.stdout
    assert "No such command" not in result.output


def test_library_is_local_and_searches_roles_without_project_access(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    library = registry("library")
    assert {row["template"]["id"] for row in library["teams"]} == set(TEAMS)
    assert library["setup_skill"]["ref"]["id"] == "alveo-bootstrap"
    assert len(library["setup_skill"]["sha256"]) == 64
    assert [
        row["template"]["id"] for row in registry("library", "--query", "CONTENT-AUTHOR")["teams"]
    ] == ["content-production"]
    assert registry("library", "--query", "missing")["teams"] == []
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("team", TEAMS)
def test_exact_setup_and_rollback_preserve_local_content(tmp_path, team):
    note = tmp_path / "AGENTS.md"
    note.write_bytes(b"private local instructions\r\n")
    args = ["install-team", team, "demo", "--root", str(tmp_path)]
    preview = registry(*args)
    assert not preview["changed"]
    assert "private local instructions" not in json.dumps(preview)
    selection = preview["selection"]
    assert selection["granted_permissions"] == []
    assert selection["template"]["id"] == team
    assert len(selection["workflow"]["source_digest"]) == 64
    assert all(len(member["role_sha256"]) == 64 for member in selection["members"])
    assert selection["configuration_sha256"] == next(
        r["configuration_sha256"]
        for r in registry("library")["teams"]
        if r["template"]["id"] == team
    )
    blocked(*args, "--approve-plan", "f" * 64)
    assert list(tmp_path.iterdir()) == [note]
    installed = registry(*args, "--approve-plan", preview["digest"])
    assert installed["changed"]
    path = tmp_path / ".alveo" / "project.json"
    original = path.read_bytes()
    registration = json.loads(original)
    assert registration["adoption_lock"]["packaged_team_sha256"]
    manifest = registration["manifest"]
    assert manifest["team"]["template"] == team
    assert manifest["project"]["kind"] == (
        "standalone" if team == "personal-finance-solo" else "software"
    )
    assert "runtime" not in manifest and "learning" not in manifest
    assert manifest["security"]["network"] == "deny"
    assert not registry(*args, "--approve-plan", preview["digest"])["changed"]
    installed_sha = hashlib.sha256(original).hexdigest()
    assert installed["registration_sha256"] == installed_sha
    blocked(*args, "--rollback", "0" * 64)
    undo = [*args, "--rollback", installed_sha]
    rollback = registry(*undo)
    blocked(*undo, "--approve-plan", preview["digest"])
    assert path.read_bytes() == original
    assert registry(*undo, "--approve-plan", rollback["digest"])["changed"]
    assert not path.exists()
    assert next(path.parent.glob("project.detached-*.json")).read_bytes() == original
    assert note.read_bytes() == b"private local instructions\r\n"


def test_changed_registration_or_selection_blocks_apply_and_rollback(tmp_path):
    args = ["install-team", "content-production", "demo", "--root", str(tmp_path)]
    other = ["install-team", "software-engineering", *args[2:]]
    digest = registry(*args)["digest"]
    blocked(*other, "--approve-plan", digest)
    installed = registry(*args, "--approve-plan", digest)
    blocked(*other)
    undo = ["--rollback", installed["registration_sha256"]]
    blocked(*other, *undo)
    digest = registry(*args, *undo)["digest"]
    path = tmp_path / ".alveo" / "project.json"
    modified = path.read_bytes() + b"\n"
    path.write_bytes(modified)
    blocked(*args, *undo, "--approve-plan", digest)
    blocked(*args)
    assert path.read_bytes() == modified


@pytest.mark.parametrize("change", ["skill", "role"])
def test_unqualified_role_or_missing_skill_cannot_enter_the_library(change):
    source = load_builtin_catalog()
    team = source.teams[0]
    role = next(role for role in source.roles if role.identity == team.members[0].role)
    skill = DefinitionRef(namespace="external", id="unknown", version="1.0.0")
    edit = {"skills": (skill,)} if change == "skill" else {"mission": "Different mission."}
    roles = tuple(r.model_copy(update=edit) if r == role else r for r in source.roles)
    with pytest.raises(RegistryError):
        BuiltinCatalog(roles, (team,)).library_team(team.identity.id)


def test_unpinned_legacy_registration_is_preserved_without_claiming_compatibility(tmp_path):
    args = ["install-team", "secure-engineering", "demo", "--root", str(tmp_path)]
    preview = registry(*args)
    legacy = json.loads(preview["changes"][0]["content"])
    del legacy["adoption_lock"]
    path = tmp_path / ".alveo" / "project.json"
    path.parent.mkdir()
    content = (json.dumps(legacy, sort_keys=True, indent=2) + "\n").encode()
    path.write_bytes(content)
    blocked(*args)
    assert path.read_bytes() == content


def test_setup_cannot_substitute_different_packaged_roles(tmp_path, monkeypatch):
    from alveo.bootstrap import team

    source = load_builtin_catalog()
    roles = tuple(r.model_copy(update={"mission": "Different mission."}) for r in source.roles)
    monkeypatch.setattr(team, "load_builtin_catalog", lambda: BuiltinCatalog(roles, source.teams))
    blocked("install-team", "secure-engineering", "demo", "--root", str(tmp_path))
    assert not list(tmp_path.iterdir())
