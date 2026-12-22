"""A real uv tool store and a project-local Skill with one reviewed decision."""

import hashlib
import json
import subprocess

from rich.text import Text
from test_local_update import private_installer, uv_path  # noqa: F401
from typer.testing import CliRunner

from alveo.bootstrap.agent import chat_skill
from alveo.cli import app


def test_install_command_exposes_offline_preview():
    output = CliRunner().invoke(app, ["install", "--help"])
    assert output.exit_code == 0
    assert "--sha256" in Text.from_ansi(output.stdout).plain


def test_install_from_wheel_and_recover_missing_skill(
    tmp_path, distribution, monkeypatch, assert_precompiled
):
    root = tmp_path / "existing project"
    root.mkdir()
    slot = tmp_path / "cli"
    (wheel,) = distribution.glob("*.whl")
    pin = hashlib.sha256(wheel.read_bytes()).hexdigest()
    args = [
        "install",
        str(wheel),
        "--sha256",
        pin,
        "--destination",
        str(slot),
        "--root",
        str(root),
        "--uv",
        str(uv_path()),
        "--cache-dir",
        subprocess.check_output(["uv", "cache", "dir"], text=True).strip(),
    ]
    runner = CliRunner()
    assert runner.invoke(app, [*args, "--interactive"], input="y\n").exit_code == 2
    for option in ("--uv", "--cache-dir"):
        bad = args.copy()
        bad[bad.index(option) + 1] = str(root / "uv")
        denied = runner.invoke(app, bad)
        assert denied.exit_code == 2 and "outside the project" in denied.output
    skill = root / ".agents/skills/alveo/SKILL.md"
    preview = runner.invoke(app, args)
    assert preview.exit_code == 0, (preview.output, preview.exception)
    plan = json.loads(preview.stdout)
    assert plan["skill"]["operation"] == "create" and not slot.exists() and not skill.exists()
    assert runner.invoke(app, [*args, "--approve-plan", "0" * 64]).exit_code == 2
    assert runner.invoke(app, [*args[:3], "a" * 64, *args[4:]]).exit_code == 2
    assert not slot.exists() and not skill.exists()
    install = runner.invoke(app, [*args, "--approve-plan", plan["digest"]])
    assert install.exit_code == 0, (install.output, install.exception)
    command = slot / "bin/alveo"
    assert_precompiled(command)
    assert subprocess.check_output([command, "--version"], text=True).startswith("alveo ")
    assert skill.read_bytes() == chat_skill()
    identity = command.lstat().st_ino
    repeated = json.loads(runner.invoke(app, args).stdout)
    assert repeated["operation"] == "reuse" and repeated["skill"]["operation"] == "unchanged"
    assert runner.invoke(app, [*args, "--approve-plan", plan["digest"]]).exit_code == 2
    skill.unlink()
    monkeypatch.setattr("alveo.cli.start._interactive", lambda: True)
    declined = runner.invoke(app, [*args, "--interactive"], input="n\n")
    assert declined.exit_code == 0 and not skill.exists()
    assert pin in declined.stdout and "SKILL.md" in declined.stdout and len(declined.stdout) < 2048
    restored = runner.invoke(app, [*args, "--interactive"], input="y\n")
    assert restored.exit_code == 0, (restored.output, restored.exception)
    assert command.lstat().st_ino == identity and skill.read_bytes() == chat_skill()
    skill.write_bytes(b"keep this")
    assert runner.invoke(app, args).exit_code == 2 and skill.read_bytes() == b"keep this"
    skill.unlink()
    (slot / wheel.name).write_bytes(b"drift")
    assert runner.invoke(app, args).exit_code == 2 and not skill.exists()
