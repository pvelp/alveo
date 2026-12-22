import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.domain.roles import DefinitionRef
from alveo.registry import load_builtin_catalog
from alveo.registry.catalog import BuiltinCatalog


@pytest.mark.parametrize(
    ("name", "kind", "role", "required_input", "workflow"),
    [
        (
            "content-production",
            "software",
            "content-author",
            "Editorial brief and source notes",
            "documentation",
        ),
        (
            "personal-finance-solo",
            "standalone",
            "finance-steward",
            "Scoped ledger records and date range",
            "direct",
        ),
    ],
)
def test_catalog_team_can_be_selected_in_fresh_setup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    kind: str,
    role: str,
    required_input: str,
    workflow: str,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.chdir(source)
    history = source / ".alveo"
    history.mkdir()
    (history / "project.json").write_text('{"history":"private-project-history"}')
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-private-key")
    runner = CliRunner()
    inspected = runner.invoke(app, ["registry", "catalog", "--team", name, "--json"])
    assert inspected.exit_code == 0, inspected.output
    for private in (str(tmp_path), "private-project-history", "synthetic-private-key"):
        assert private not in inspected.output
    view = json.loads(inspected.stdout)
    assert view["workflow"]["id"] == workflow
    assert view["workflow"]["order"]
    assert len(view["workflow"]["source_digest"]) == 64
    worker = next(member for member in view["members"] if member["role"]["id"] == role)
    assert worker["skills"] == []
    assert required_input in worker["prerequisites"]["inputs"]
    assert view["team"]["template"] == name
    assert set(view["team"]) == {"template", "mode", "max_parallel_agents", "max_total_agents"}

    project = tmp_path / "fresh"
    project.mkdir()
    config = project / "setup.json"
    config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"id": "fresh", "kind": kind, "roots": ["."]},
                "team": view["team"],
            }
        )
    )
    result = runner.invoke(
        app,
        [
            "setup",
            "--root",
            str(project),
            "--config",
            str(config),
            "--dry-run",
            "--non-interactive",
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    selection = json.loads(result.stdout)["team_preview"]
    assert selection["template"]["id"] == name
    assert selection["template_sha256"] == view["template_sha256"]
    assert selection["granted_permissions"] == []
    assert selection["members"] == [
        {key: value for key, value in member.items() if key != "prerequisites"}
        for member in view["members"]
    ]
    assert list(project.iterdir()) == [config]


def test_unavailable_catalog_team_cannot_fall_back_to_another_template() -> None:
    result = CliRunner().invoke(app, ["registry", "catalog", "--team", "unavailable", "--json"])
    assert result.exit_code == 2
    assert "Unknown packaged team" in result.output
    assert not result.stdout


def test_catalog_preserves_declared_skill_revision_and_capability_without_granting_it() -> None:
    catalog = load_builtin_catalog()
    team = next(t for t in catalog.teams if t.identity.id == "personal-finance-solo")
    role = next(r for r in catalog.roles if r.identity == team.members[0].role)
    skill = DefinitionRef(namespace="fixture", id="summarize", version="2.1.0")
    role = role.model_copy(update={"skills": (skill,), "capabilities": ("read-ledger",)})
    view = BuiltinCatalog((role,), (team,)).portable_team(team.identity.id)
    members = view["members"]
    assert isinstance(members, list)
    assert members[0]["skills"] == [{"namespace": "fixture", "id": "summarize", "version": "2.1.0"}]
    assert members[0]["prerequisites"]["capabilities"] == ["read-ledger"]
    assert view["granted_permissions"] == []
