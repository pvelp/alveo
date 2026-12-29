"""One approval for offline wheel staging and reversible uv activation."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from test_package_recovery import installation
from typer.testing import CliRunner

from alveo.cli import app


def uv_path():
    return Path(shutil.which("uv")).resolve(strict=True)


@pytest.fixture(scope="module", autouse=True)
def private_installer(tmp_path_factory):
    # Hosted runners can put uv in a group-writable tool directory.
    directory = tmp_path_factory.mktemp("installer").resolve()
    binary = directory / "uv"
    shutil.copyfile(uv_path(), binary)
    binary.chmod(0o700)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PATH", str(directory), prepend=os.pathsep)
        yield


def arguments(base, slot, wheel):
    return [
        str(slot),
        "--installation",
        str(base),
        "--wheel",
        str(wheel),
        "--sha256",
        hashlib.sha256(wheel.read_bytes()).hexdigest(),
        "--uv",
        str(uv_path()),
        "--cache-dir",
        subprocess.check_output(["uv", "cache", "dir"], text=True).strip(),
    ]


def invoke(*args, denied=False):
    result = CliRunner().invoke(app, ["update", *args])
    assert result.exit_code == (2 if denied else 0), result.output
    if denied:
        assert "No such option" not in result.output
        return result.output
    return json.loads(result.stdout)


def test_installed_wheel_update_and_separately_approved_rollback(
    tmp_path, distribution, assert_precompiled
):
    (wheel,) = distribution.glob("*.whl")
    base = tmp_path / "old"
    slot = tmp_path / "new slot"
    base.mkdir(mode=0o700)
    subprocess.run(
        [
            uv_path(),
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
    launcher = base / "bin/alveo"
    original = launcher.resolve(strict=True)
    env = {
        "HOME": str(tmp_path),
        "PATH": "",
        "UV_TOOL_DIR": str(base / "tools"),
        "UV_TOOL_BIN_DIR": str(base / "bin"),
        "UV_CONSTRAINT": "nonexistent-file",
    }

    def run(*args):
        return json.loads(
            subprocess.check_output(
                [launcher, *args], env=env, text=True, cwd=tmp_path, timeout=100
            )
        )

    opts = ["update", str(slot), *arguments(base, slot, wheel)[3:]]
    plan = run(*opts)
    assert not slot.exists() and launcher.resolve(strict=True) == original
    assert plan["wheel"]["sha256"] == hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert plan["uv"]["sha256"] == hashlib.sha256(uv_path().read_bytes()).hexdigest()
    assert plan["installation"]["path"] == str(base)
    assert plan["destination"]["path"] == str(slot)
    result = run(*opts, "--approve-plan", plan["digest"])
    assert result["changed"] and result["digest"] == plan["digest"]
    assert slot.stat().st_mode & 0o777 == 0o700
    assert launcher.resolve(strict=True) == slot / "tools/alveo-cli/bin/alveo"
    assert_precompiled(launcher)
    assert run("doctor", "--json")["alveo"] == plan["wheel"]["version"]
    undo = result["rollback_preview"][1:]
    preview = run(*undo)
    assert preview["operation"] == "rollback" and preview["digest"] != plan["digest"]
    assert run(*undo, "--approve-plan", preview["digest"])["changed"]
    assert launcher.resolve(strict=True) == original


def build_candidate(base, wheel, *, version="2.0", service=False, drift=False):
    code = f"""import json, sys
from pathlib import Path

def main():
    if "--version" in sys.argv:
        print("alveo {version}")
    else:
        if {drift}:
            (Path(sys.prefix) / "changed").write_text("changed")
        print(json.dumps({{"alveo": "2.0", "service_required": {service}}}))
"""
    with zipfile.ZipFile(next(base.glob("*.whl"))) as source, zipfile.ZipFile(wheel, "w") as target:
        for name in source.namelist():
            body = source.read(name)
            if name == "alveo/cli.py":
                body = code.encode()
            elif name.endswith(("METADATA", "RECORD")):
                body = body.replace(b"1.0", b"2.0")
            target.writestr(name.replace("1.0", "2.0"), body)


@pytest.fixture
def prepared(tmp_path):
    base = tmp_path / "old"
    installation(base, "1.0")
    wheel = tmp_path / "alveo_cli-2.0-py3-none-any.whl"
    build_candidate(base, wheel)
    return base, tmp_path / "new", wheel


def test_reject_stale_update_inputs_before_creating_slot(prepared, tmp_path):
    base, slot, wheel = prepared
    args = arguments(base, slot, wheel)
    plan = invoke(*args)
    invoke(*args, "--approve-plan", "a" * 64, denied=True)
    invoke(*args, "--rollback", plan["digest"], denied=True)
    wrong = args.copy()
    wrong[wrong.index("--sha256") + 1] = "0" * 64
    invoke(*wrong, denied=True)
    approved = [*args, "--approve-plan", plan["digest"]]
    other = tmp_path / "unapproved"
    invoke(str(other), *approved[1:], denied=True)
    assert not other.exists()
    alternate = tmp_path / "uv"
    shutil.copy(uv_path(), alternate)
    changed = approved.copy()
    changed[changed.index("--uv") + 1] = str(alternate)
    invoke(*changed, denied=True)
    (base / "tools/alveo-cli/pyvenv.cfg").write_text("changed")
    invoke(*approved, denied=True)
    assert not slot.exists() and (base / "bin/alveo").exists()


def test_reject_changed_wheel_and_unowned_paths(prepared, tmp_path):
    base, slot, wheel = prepared
    args = arguments(base, slot, wheel)
    plan = invoke(*args)
    wheel.chmod(0o666)
    invoke(*args, denied=True)
    wheel.chmod(0o600)
    wheel.rename(tmp_path / "other.whl")
    wheel.symlink_to(tmp_path / "other.whl")
    invoke(*args, denied=True)
    wheel.unlink()
    wheel.write_bytes(b"changed")
    invoke(*args, "--approve-plan", plan["digest"], denied=True)
    assert not slot.exists() and (base / "bin/alveo").exists()


def test_refuse_occupied_slot_preserving_user_tool(prepared):
    base, slot, wheel = prepared
    args = arguments(base, slot, wheel)
    plan = invoke(*args)
    slot.mkdir()
    (slot / "owner").write_text("mine")
    invoke(*args, "--approve-plan", plan["digest"], denied=True)
    assert list(slot.iterdir()) == [slot / "owner"]
    assert (slot / "owner").read_text() == "mine"


@pytest.mark.parametrize("reason", ["version", "doctor", "install", "activation"])
def test_failed_staging_keeps_previous_launcher(prepared, reason):
    base, slot, wheel = prepared
    if reason == "doctor":
        build_candidate(base, wheel, service=True)
    elif reason == "version":
        build_candidate(base, wheel, version="1.0")
    elif reason == "activation":
        build_candidate(base, wheel, drift=True)
    else:
        wheel.write_bytes(b"invalid archive")
    args = arguments(base, slot, wheel)
    plan = invoke(*args)
    error = invoke(*args, "--approve-plan", plan["digest"], denied=True)
    assert reason in error.lower()
    assert subprocess.check_output([base / "bin/alveo"], text=True).strip() == "1.0"
    assert not (base / ".alveo-installation").exists()


def test_untrusted_installer_directory_and_linked_cache_marker_are_refused(prepared, tmp_path):
    base, slot, wheel = prepared
    args = arguments(base, slot, wheel)
    installers = tmp_path / "installers"
    installers.mkdir()
    installer = installers / "uv"
    shutil.copy(uv_path(), installer)
    args[args.index("--uv") + 1] = str(installer)
    plan = invoke(*args)
    installers.chmod(0o777)
    invoke(*args, denied=True)
    installers.chmod(0o700)
    installer.write_text("#!/bin/sh\nexit 0\n")
    invoke(*args, "--approve-plan", plan["digest"], denied=True)
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "CACHEDIR.TAG").symlink_to(Path(args[-1]) / "CACHEDIR.TAG")
    args[-1] = str(cache)
    invoke(*args, denied=True)
    assert not slot.exists()


def test_interrupted_activation_reports_reproducible_rollback(prepared, monkeypatch):
    from alveo.storage import backup

    base, slot, wheel = prepared
    args = arguments(base, slot, wheel)
    plan = invoke(*args)
    move = backup.rename_no_replace

    def stop_after_move(*values):
        move(*values)
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(backup, "rename_no_replace", stop_after_move)
        error = invoke(*args, "--approve-plan", plan["digest"], denied=True)
    assert not (base / "bin/alveo").exists()
    undo = json.loads(error[error.index("[") :])[2:]
    preview = invoke(*undo)
    assert preview["operation"] == "rollback"
    invoke(*undo, "--approve-plan", preview["digest"])
    assert subprocess.check_output([base / "bin/alveo"], text=True).strip() == "1.0"


def test_missing_cached_dependencies_do_not_fall_back(prepared, distribution, tmp_path):
    base, slot, _ = prepared
    (wheel,) = distribution.glob("*.whl")
    args = arguments(base, slot, wheel)
    cache = tmp_path / "empty-cache"
    cache.mkdir()
    shutil.copy(Path(args[-1]) / "CACHEDIR.TAG", cache)
    args[-1] = str(cache)
    plan = invoke(*args)
    error = invoke(*args, "--approve-plan", plan["digest"], denied=True)
    assert "Offline install failed" in error
    assert subprocess.check_output([base / "bin/alveo"], text=True).strip() == "1.0"


def test_reject_shared_tool_store_before_writing(prepared):
    base, slot, wheel = prepared
    args = arguments(base, slot, wheel)
    plan = invoke(*args)
    (base / "tools/unrelated-tool").mkdir()
    (base / "bin/unrelated").write_text("leave intact")
    invoke(*args, "--approve-plan", plan["digest"], denied=True)
    assert not slot.exists()
    assert (base / "bin/unrelated").read_text() == "leave intact"
    assert subprocess.check_output([base / "bin/alveo"], text=True).strip() == "1.0"
