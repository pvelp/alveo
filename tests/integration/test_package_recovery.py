import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def installation(base: Path, version: str) -> None:
    base.mkdir(mode=0o700)
    wheel = base / f"alveo_cli-{version}-py3-none-any.whl"
    prefix = f"alveo_cli-{version}.dist-info/"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("alveo/cli.py", f"def main(): print('{version}')")
        archive.writestr(
            prefix + "METADATA", f"Metadata-Version: 2.1\nName: alveo-cli\nVersion: {version}\n"
        )
        archive.writestr(
            prefix + "WHEEL",
            "Wheel-Version: 1.0\nGenerator: fixture\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        archive.writestr(prefix + "entry_points.txt", "[console_scripts]\nalveo = alveo.cli:main\n")
        archive.writestr(prefix + "RECORD", "".join(f"{name},,\n" for name in archive.namelist()))
    subprocess.run(
        [
            "uv",
            "--offline",
            "--no-config",
            "--no-cache",
            "tool",
            "install",
            "--python",
            sys.executable,
            "--no-python-downloads",
            "--no-build",
            "--compile-bytecode",
            "--link-mode",
            "copy",
            str(wheel),
        ],
        check=True,
        env={
            **os.environ,
            "UV_TOOL_DIR": str(base / "tools"),
            "UV_TOOL_BIN_DIR": str(base / "bin"),
        },
    )


def invoke(*args: str, ok: bool = True):
    result = CliRunner().invoke(app, ["bootstrap", "package", *args])
    assert result.exit_code == (0 if ok else 2), result.output
    if ok:
        return json.loads(result.stdout)


@pytest.mark.parametrize("action", ["upgrade", "uninstall"])
def test_real_uv_recovery_after_retiring_installation(tmp_path: Path, action: str) -> None:
    base = tmp_path / "previous"
    next_base = tmp_path / "new"
    installation(base, "1.0")
    args = [action, "--installation", str(base)]
    if action == "upgrade":
        installation(next_base, "2.0")
        args += ["--replacement", str(next_base)]
    launcher = base / "bin/alveo"

    def command():
        return subprocess.check_output([launcher], text=True).strip()

    assert command() == "1.0"
    digest = invoke(*args)["digest"]
    invoke(*args, "--approve-plan", "wrong", ok=False)
    assert command() == "1.0"
    with pytest.MonkeyPatch.context() as patch:
        from alveo.storage import backup

        rename = backup.rename_no_replace

        def interrupted(*values):
            rename(*values)
            raise OSError("power loss")

        patch.setattr(backup, "rename_no_replace", interrupted)
        invoke(*args, "--approve-plan", digest, ok=False)
    assert not launcher.exists()
    invoke(*args, "--approve-plan", digest)
    assert not invoke(*args, "--approve-plan", digest)["changed"]
    assert not (base / "tools/alveo-cli").exists()
    if action == "upgrade":
        assert command() == "2.0"
    else:
        assert not launcher.exists()
    undo = [*args, "--rollback", digest]
    rollback = invoke(*undo)["digest"]
    assert rollback != digest
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(backup, "rename_no_replace", interrupted)
        invoke(*undo, "--approve-plan", rollback, ok=False)
    invoke(*undo, "--approve-plan", rollback)
    assert not invoke(*undo, "--approve-plan", rollback)["changed"]
    assert command() == "1.0"


def test_recovery_rejects_modified_package_and_unowned_launchers(tmp_path: Path) -> None:
    base = tmp_path / "previous"
    installation(base, "1.0")
    args = ["uninstall", "--installation", str(base)]
    digest = invoke(*args)["digest"]
    (base / "tools/alveo-cli/pyvenv.cfg").write_text("edited")
    invoke(*args, "--approve-plan", digest, ok=False)
    launcher = base / "bin/alveo"
    assert launcher.exists()
    launcher.unlink()
    launcher.write_text("owner edits")
    invoke(*args, ok=False)
    assert launcher.read_text() == "owner edits"


def test_daily_update_infers_dedicated_base_and_restores(tmp_path, monkeypatch):
    base = tmp_path / "previous"
    replacement = tmp_path / "replacement"
    installation(base, "1.0")
    installation(replacement, "2.0")
    launcher = base / "bin/alveo"
    monkeypatch.setattr(sys, "argv", [str(launcher)])

    def command(*args, denied=False):
        result = CliRunner().invoke(app, ["update", str(replacement), *args])
        if denied:
            assert result.exit_code == 2 and "No such command" not in result.output
            return
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)

    def version():
        return subprocess.check_output([launcher], text=True).strip()

    plan = command()
    assert plan["installation"]["path"] == str(base)
    assert plan["replacement"]["path"] == str(replacement)
    assert version() == "1.0"
    command("--approve-plan", "f" * 64, denied=True)
    assert version() == "1.0"
    assert command("--approve-plan", plan["digest"])["changed"]
    assert version() == "2.0"
    undo = command("--rollback", plan["digest"])
    assert undo["operation"] == "rollback"
    assert command("--rollback", plan["digest"], "--approve-plan", undo["digest"])["changed"]
    assert version() == "1.0"


def test_update_rejects_unmanaged_base_and_changed_slot(tmp_path, monkeypatch):
    base = tmp_path / "previous"
    replacement = tmp_path / "replacement"
    installation(base, "1.0")
    installation(replacement, "2.0")
    monkeypatch.setattr(sys, "argv", ["alveo"])
    args = ["update", str(replacement)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 2 and "dedicated" in result.output
    args += ["--installation", str(base)]
    preview = CliRunner().invoke(app, args)
    assert preview.exit_code == 0
    digest = json.loads(preview.stdout)["digest"]
    (replacement / "tools/alveo-cli/extra").write_text("different")
    denied = CliRunner().invoke(app, args + ["--approve-plan", digest])
    assert denied.exit_code == 2
    assert subprocess.check_output([base / "bin/alveo"], text=True).strip() == "1.0"


def test_installed_update_preserves_info_and_rollback(tmp_path, distribution):
    (wheel,) = distribution.glob("*.whl")
    previous, staged = tmp_path / "previous", tmp_path / "staged"
    for base in (previous, staged):
        base.mkdir(mode=0o700)
        subprocess.run(
            [
                "uv",
                "--offline",
                "--no-config",
                "tool",
                "install",
                "--no-python-downloads",
                "--python",
                sys.executable,
                "--no-build",
                "--link-mode",
                "copy",
                "--compile-bytecode",
                "--constraints",
                (distribution / "constraints.txt").resolve().as_uri(),
                wheel,
            ],
            check=True,
            cwd=base,
            env={
                **os.environ,
                "HOME": str(base),
                "UV_CACHE_DIR": subprocess.check_output(["uv", "cache", "dir"], text=True).strip(),
                "UV_TOOL_BIN_DIR": str(base / "bin"),
                "UV_TOOL_DIR": str(base / "tools"),
            },
            timeout=90,
        )
    launcher = previous / "bin/alveo"

    def run(*args):
        return json.loads(
            subprocess.check_output([launcher, *args], text=True, cwd=tmp_path, timeout=60)
        )

    forward = run("update", staged)
    undo_args = forward["rollback_preview"][1:]
    assert launcher.resolve().is_relative_to(previous)
    assert run("update", staged, "--approve-plan", forward["digest"])["changed"]
    assert launcher.resolve().is_relative_to(staged)
    assert run("doctor", "--json")["service_required"] is False
    undo = run(*undo_args)
    assert run(*undo_args, "--approve-plan", undo["digest"])["changed"]
    assert launcher.resolve().is_relative_to(previous)
