import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def test_runtime_inventory_discloses_qualification_without_launching_tools(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    tool = bin_dir / "codex"
    tool.write_text("#!/bin/sh\ntouch launched\n")
    tool.chmod(0o700)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", str(bin_dir))

    result = CliRunner().invoke(app, ["runtime", "profiles", "--json"])

    assert result.exit_code == 0, result.output
    reports = json.loads(result.output)["profiles"]
    assert len(reports) == 6
    assert {report["provider"] for report in reports} == {"codex", "claude-code"}
    assert all(report["execution_available"] is False for report in reports)
    assert not (tmp_path / "launched").exists()
