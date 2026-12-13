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
