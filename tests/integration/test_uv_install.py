import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def pinned_source(root: Path) -> tuple[str, str]:
    """Make an isolated Git origin, with a different default branch tip from the target."""
    root.mkdir()
    env = {"HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1", "PATH": os.environ["PATH"]}

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            env=env,
            cwd=root,
            text=True,
            timeout=30,
        ).strip()

    for path in ("README.md", "README.ru.md", "LICENSE", "pyproject.toml", "uv.lock"):
        shutil.copyfile(ROOT / path, root / path)
    shutil.copytree(ROOT / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__"))
    git("init", "-q")
    git("add", ".")
    revision = git("commit-tree", git("write-tree"), "-m", "Pinned package")
    (root / "pyproject.toml").write_text("invalid")
    git("add", "pyproject.toml")
    git("update-ref", "HEAD", git("commit-tree", git("write-tree"), "-p", revision, "-m", "Tip"))
    return f"git+{root.as_uri()}@{revision}", revision


@pytest.mark.parametrize("source", ["checkout", "git", "wheel", "sdist"])
def test_clean_uv_tool_store(
    source, tmp_path, distribution, clean_install, wheel_cli, installed_command
):
    if source == "git":
        url, revision = pinned_source(tmp_path.resolve() / "origin")
        command = clean_install(url)
        metadata = next(
            command.resolve()
            .parents[1]
            .glob("lib/python*/site-packages/alveo_cli-*.dist-info/direct_url.json")
        )
        assert json.loads(metadata.read_bytes())["vcs_info"]["commit_id"] == revision
    elif source == "wheel":
        command = wheel_cli
    elif source == "checkout":
        command = clean_install(ROOT)
    else:
        command = clean_install(next(distribution.glob("*.tar.gz")))
    report = json.loads(installed_command(command, "doctor", "--json"))
    assert not report["service_required"]
    assert report["tool_discovery"]["codex"]["status"] == "missing"
    assert report["capabilities"]["runtime_execution"]["status"] == "unavailable"
    assert installed_command(command, "--version").strip() == f"alveo {report['alveo']}"
    assert "setup" in installed_command(command, "--help")
    for shell in ("bash", "fish", "zsh"):
        assert f"_ALVEO_COMPLETE=complete_{shell}" in installed_command(
            command, "completion", shell
        )
    assert not (tmp_path / ".alveo").exists()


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


def test_cli_help_puts_the_daily_workflow_before_specialized_tools(tmp_path, monkeypatch):
    # Typer forces ANSI styling under Actions even for a captured pipe.
    for name in ("GITHUB_ACTIONS", "FORCE_COLOR", "PY_COLORS"):
        monkeypatch.delenv(name, raising=False)
    result = run_cli(tmp_path, "--help")
    assert result.returncode == 0, result.stderr
    everyday, _, specialized = result.stdout.partition("Project configuration")
    assert specialized
    for name in ("doctor", "setup", "status", "project", "run"):
        assert f"│ {name} " in everyday
    assert "Agent and workflow tools" in specialized
    assert "Administration and integrations" in specialized
    for name in ("init", "attach", "workflow", "registry", "sidecar", "audit"):
        assert f"│ {name} " in specialized

    runs = run_cli(tmp_path, "run", "--help")
    assert runs.returncode == 0, runs.stderr
    daily_runs, _, packages = runs.stdout.partition("Work package tools")
    assert "│ plan " in daily_runs and "│ enqueue " in daily_runs
    assert "│ package " in packages and "│ check-package " in packages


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
