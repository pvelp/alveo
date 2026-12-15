"""Keep signed activation checks separate from offline installed-wheel discovery."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PROBE = Path(__file__).with_name("codex_skill_probe.py")


@pytest.mark.parametrize("provider", ["codex", "claude-code"])
def test_actual_scoped_activation(observed_profile, provider):
    result = observed_profile("skill-" + provider)
    assert {"scope-denial", "withdrawal", "activation", "host-negotiation"} <= result.checks.keys()


@pytest.mark.skipif(
    not os.environ.get("ALVEO_TEST_CODEX_SKILL_BINARY"),
    reason="No reviewed disposable Codex skill host selected.",
)
def test_offline_codex_skill_lifecycle(wheel_cli, installed_command):
    """Only the selected root may expose the projected Skill from the installed wheel."""
    python = wheel_cli.resolve(strict=True).with_name("python")
    binary = os.environ["ALVEO_TEST_CODEX_SKILL_BINARY"]
    report = json.loads(installed_command(python, "-I", PROBE, binary, timeout=120))
    assert report["version"] == "codex-cli 0.175.0"
    assert report["skill"] == "2befe7fc55bcadaa3d97dd9e8efeb633d2561c0ebe74c5a8b17c4d9e7e4520b3"
    assert report["lock"] == "8a808e2bca29d13defb895658d38078e511457df9fa2109cb5e941213eea2d88"
    assert report["visible"] == [
        [False, False],  # Empty repositories.
        [True, False],  # Only the selected root received the checked Skill.
        [False, False],  # Lock removed and projection withdrawn.
        [False, False],  # Restoring the lock alone must not restore host access.
    ]
    assert report["stale_after_rollback"]
    assert report["stale_refused"] and not report["model_invoked"]
    print(report)


def test_optimized_python_refuses_probe_before_touching_the_host(tmp_path):
    check = subprocess.run(
        [sys.executable, "-I", "-S", "-O", PROBE, "missing"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert check.returncode != 0 and "Probe requires enabled assertions" in check.stderr
    assert not list(tmp_path.iterdir())
