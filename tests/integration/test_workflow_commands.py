import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.cli import app


def test_route_command_uses_configured_mode_and_requires_policy_check(tmp_path: Path) -> None:
    source = tmp_path / "manifest.json"
    source.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"id": "test", "kind": "software", "roots": ["."]},
                "team": {"mode": "elastic"},
                "workflow": {"default": "ai-dlc", "allow_direct": ["read-only"]},
            }
        )
    )

    result = CliRunner().invoke(
        app,
        [
            "workflow",
            "route",
            "--config",
            str(source),
            "--work",
            "read-only",
            "--risk",
            "high",
            "--prefer",
            "direct",
            "--json",
        ],
    )

    assert result.exit_code == 0, result.output
    decision = json.loads(result.stdout)
    assert decision["profile"] == "spec"
    assert decision["mode"] == "elastic"
    assert "policy-check" in decision["gates"]
    assert "elevated-policy-review" in decision["gates"]


def test_workflow_template_command_resolves_packaged_spec_driven() -> None:
    result = CliRunner().invoke(app, ["workflow", "template", "spec-driven", "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["id"] == "spec-driven"
