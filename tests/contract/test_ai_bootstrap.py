import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.cli import app
from alveo.config import BootstrapManifest


def test_packaged_bootstrap_native_guides_and_manual_manifests_are_available(
    tmp_path: Path,
) -> None:
    runner = CliRunner()
    for runtime, instructions in (("codex", "AGENTS.md"), ("claude-code", "CLAUDE.md")):
        result = runner.invoke(app, ["bootstrap", "guide", "--runtime", runtime, "--json"])
        assert result.exit_code == 0, result.output
        guide = json.loads(result.output)
        assert {instructions, "BOOTSTRAP.md"}.issubset(guide["files"])
        assert "alveo config validate" in guide["files"]["BOOTSTRAP.md"]
        assert any("SKILL.md" in path and "alveo-bootstrap" in path for path in guide["files"])
        for manifest in guide["manual_examples"]:
            BootstrapManifest.model_validate(manifest)
    assert not list(tmp_path.iterdir())


def test_agent_draft_and_cli_setup_use_identical_validated_manifest_and_plan(
    tmp_path: Path,
) -> None:
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "bootstrap",
            "draft",
            "studio",
            "--kind",
            "standalone",
            "--root",
            str(tmp_path),
            "--preview",
        ],
    )
    assert result.exit_code == 0, result.output
    draft = json.loads(result.output)
    manifest = BootstrapManifest.model_validate(draft["manifest"])
    assert manifest.project.kind == "standalone"
    assert manifest.runtime is None
    assert draft["preview"]["lifecycle"] == "direct"
    assert not (tmp_path / ".alveo").exists()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(draft["manifest"]))
    manual = runner.invoke(
        app, ["setup", "--config", str(path), "--root", str(tmp_path), "--dry-run", "--json"]
    )
    assert manual.exit_code == 0, manual.output
    assert json.loads(manual.output) == draft["preview"]
