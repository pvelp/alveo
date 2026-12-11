import json
import subprocess
import sys
from pathlib import Path


def run_cli(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alveo", *args],
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def test_cli_can_report_version_outside_source_tree(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "--version")
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("alveo ")
    assert not list(tmp_path.iterdir())


def test_cli_help_lists_installed_local_commands(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "--help")
    assert result.returncode == 0, result.stderr
    for name in ("doctor", "config", "capabilities", "inspect", "setup"):
        assert name in result.stdout


def test_doctor_is_offline_and_reports_unconfigured_execution(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "doctor", "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["python"]["version"]
    assert report["sqlite"]["version"]
    assert report["service_required"] is False
    assert report["capabilities"]["runtime_execution"]["status"] == "unavailable"
    assert not list(tmp_path.iterdir())


def test_explicit_zsh_completion_works_without_shell_autodetection(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "completion", "zsh")
    assert result.returncode == 0, result.stderr
    assert "_ALVEO_COMPLETE=complete_zsh" in result.stdout
