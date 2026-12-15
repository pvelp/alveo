"""Check the staged distribution at the Docker boundary, without a daemon."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def runner(tmp_path):
    # The Docker substitute reports exactly which files the container can see.
    docker = tmp_path / "docker"
    docker.write_text(
        """#!/bin/sh
set -eu
printf '%s\\n' "$@"
for arg do
    case "$arg" in
        *:/inputs:ro) cd "${arg%:/inputs:ro}"; find . -type f ;;
    esac
done
"""
    )
    docker.chmod(0o700)
    env = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "ALVEO_LINUX_CACHE": str(tmp_path),
    }

    def run(arch, package, pin, *args):
        return subprocess.run(
            ["sh", "scripts/verify_linux_install.sh", arch, package, pin, *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )

    return run


@pytest.mark.parametrize("arch", ["arm64", "amd64"])
def test_linux_mounts_only_the_pinned_build_and_trusted_runner(
    runner, tmp_path, distribution, arch
):
    (tmp_path / arch).mkdir()
    (tmp_path / arch / "cache.tar").write_bytes(b"fixture")
    pin = hashlib.sha256((distribution / "SHA256SUMS").read_bytes()).hexdigest()
    result = runner(arch, distribution, pin)
    assert result.returncode == 0, result.stderr
    args = result.stdout.splitlines()
    assert {f"linux/{arch}", "--network=none", "--pull=never", "UV_OFFLINE=1", pin} <= set(args)
    mounts = [args[i + 1] for i, arg in enumerate(args) if arg == "-v"]
    assert len(mounts) == 2 and all(mount.endswith(":ro") for mount in mounts)
    assert {arg for arg in args if arg.startswith("./")} == {
        "./verify_distribution.py",
        "./verify_workspace.py",
        "./dist/SHA256SUMS",
        "./dist/sbom.cdx.json",
        "./dist/constraints.txt",
        "./dist/sidecar-requirements.txt",
        "./dist/" + next(distribution.glob("*.whl")).name,
        "./dist/" + next(distribution.glob("*.tar.gz")).name,
    }


def test_linux_refuses_wrong_pin_or_missing_cache_before_docker(runner, tmp_path, distribution):
    pin = hashlib.sha256((distribution / "SHA256SUMS").read_bytes()).hexdigest()
    (tmp_path / "arm64").mkdir()
    (tmp_path / "arm64/cache.tar").write_bytes(b"fixture")
    for args in [
        ("arm64", distribution, "0" * 64),
        ("amd64", distribution, pin),
        ("arm64", distribution, pin, "--core"),
        ("other", distribution, pin),
    ]:
        result = runner(*args)
        assert result.returncode == 2, result.stderr
        assert not result.stdout


def test_linux_wont_label_core_artifacts_as_full(runner, tmp_path):
    package = tmp_path / "core"
    subprocess.run(
        ["sh", "scripts/build_distribution.sh", package, "--core"],
        cwd=ROOT,
        check=True,
        timeout=120,
    )
    (tmp_path / "arm64").mkdir()
    (tmp_path / "arm64/cache.tar").write_bytes(b"fixture")
    pin = hashlib.sha256((package / "SHA256SUMS").read_bytes()).hexdigest()
    result = runner("arm64", package, pin)
    assert result.returncode == 2, result.stderr
    assert not result.stdout
    core = runner("arm64", package, pin, "--core")
    assert core.returncode == 0, core.stderr
    assert "--core" in core.stdout.splitlines()
    assert "./dist/sidecar-requirements.txt" not in core.stdout.splitlines()
