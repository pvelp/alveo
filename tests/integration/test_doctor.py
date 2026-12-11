import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def test_doctor_distinguishes_missing_unverified_and_incompatible_runtime_installations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    empty = runner.invoke(app, ["doctor", "--json"])
    assert empty.exit_code == 0, empty.output
    assert json.loads(empty.output)["runtime_inventory"]["codex"]["status"] == "missing"

    codex = tmp_path / "Cellar/codex/0.46.0/bin/codex"
    codex.parent.mkdir(parents=True)
    codex.write_text("#!/bin/sh\ntouch launched\n")
    codex.chmod(0o700)
    (bin_dir / "codex").symlink_to(codex)
    claude = bin_dir / "claude"
    claude.write_text("#!/bin/sh\ntouch launched\n")
    claude.chmod(0o700)
    status = runner.invoke(app, ["doctor", "--require-runtime", "codex", "--json"])
    assert status.exit_code == 2, status.output
    info = json.loads(status.output)["runtime_inventory"]
    assert info["codex"]["status"] == "version_mismatch"
    assert info["codex"]["installation_version"] == "0.46.0"
    assert info["claude-code"]["status"] == "version_unverified"

    candidate = tmp_path / "Cellar/codex/0.175.0/bin/codex"
    candidate.parent.mkdir(parents=True)
    candidate.write_bytes(codex.read_bytes())
    candidate.chmod(0o700)
    launcher = bin_dir / "codex"
    launcher.unlink()
    launcher.symlink_to(candidate)
    required = runner.invoke(app, ["doctor", "--require-runtime", "codex", "--json"])
    assert required.exit_code == 2, required.output
    status = json.loads(required.output)["runtime_inventory"]["codex"]
    assert status["installation_version"] == "0.175.0"
    assert status["status"] == "enforcement_unverified"
    assert status["execution_available"] is False
    assert "approvals" in status["unsupported_capabilities"]
    assert not (tmp_path / "launched").exists()


def test_setup_diff_matches_preview_and_creates_no_files(tmp_path: Path) -> None:
    manifest = tmp_path / "project.json"
    manifest.write_text(
        '{"schema_version":1,"project":{"id":"fixture","kind":"standalone","roots":["."]}}'
    )
    args = ["--config", str(manifest), "--root", str(tmp_path), "--json"]
    runner = CliRunner()
    shown = runner.invoke(app, ["diff", *args])
    assert shown.exit_code == 0, shown.output
    preview = runner.invoke(app, ["setup", *args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert json.loads(shown.output) == json.loads(preview.output)
    assert not (tmp_path / ".alveo").exists()
