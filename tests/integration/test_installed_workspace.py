"""Reproduce the Workspace smoke journey with the selected ALVEO entry point."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_installed_workspace_journey(tmp_path: Path) -> None:
    command = shutil.which("alveo", path=str(Path(sys.executable).parent))
    assert command
    script = Path(__file__).resolve().parents[2] / "scripts" / "verify_workspace.py"
    result = subprocess.run(
        [sys.executable, str(script), command],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if not k.startswith("ALVEO_")},
        timeout=90,
    )
    assert result.returncode == 0, result.stderr
    assert "Workspace verification passed" in result.stdout
