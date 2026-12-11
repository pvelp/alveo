import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.cli import app


def test_catalog_is_inspectable_without_installing_a_team() -> None:
    result = CliRunner().invoke(app, ["registry", "catalog", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert len(data["teams"]) == 6
    assert any(role["identity"]["id"] == "architect" for role in data["roles"])


def test_skill_inspection_only_returns_metadata(tmp_path: Path) -> None:
    directory = tmp_path / "example"
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        "---\nname: example\ndescription: Check documentation.\n---\nPrivate body text.\n"
    )
    result = CliRunner().invoke(app, ["registry", "skill", str(directory), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["name"] == "example"
    assert "Private body text" not in result.output
