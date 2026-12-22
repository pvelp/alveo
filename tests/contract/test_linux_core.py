"""Exercise the Linux runner up to the Docker boundary, without contacting a daemon."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def linux(tmp_path):
    docker = tmp_path / "docker"
    docker.write_text(
        """#!/bin/sh
set -eu
printf '%s\\n' "$@"
for arg do
    case "$arg" in
        *:/inputs:ro) cat "${arg%:/inputs:ro}/requirements.txt" ;;
        *:/source:ro) tar tf "${arg%:/source:ro}/source.tar" ;;
    esac
done
"""
    )
    docker.chmod(0o700)

    def run(*args, cached=True):
        env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
        if cached:
            env["ALVEO_LINUX_CACHE"] = str(tmp_path)
        else:
            env.pop("ALVEO_LINUX_CACHE", None)
        return subprocess.run(
            ["sh", "scripts/verify_linux.sh", *args],
            env=env,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )

    return run


@pytest.mark.parametrize("arch", ["arm64", "amd64"])
def test_core_reuses_local_packages_without_download_or_write_access(tmp_path, linux, arch):
    cache = tmp_path / arch
    (cache / "debs").mkdir(parents=True)
    (cache / "debs/git.deb").write_bytes(b"fixture")
    (cache / "cache.tar").write_bytes(b"fixture")
    result = linux(arch, "--core")
    assert result.returncode == 0, result.stderr
    args = result.stdout.splitlines()
    assert args.count("run") == 1
    assert {f"linux/{arch}", "--network=none", "--pull=never", "UV_OFFLINE=1"} <= set(args)
    mounts = [args[i + 1] for i, arg in enumerate(args) if arg == "-v"]
    assert mounts and all(mount.endswith(":ro") for mount in mounts)
    assert "tests/contract/test_core_distribution.py" in args
    assert "tests/acceptance/test_release_artifacts.py" not in args


@pytest.mark.parametrize("flags", [(), ("--core",)])
def test_download_container_only_receives_public_requirements_for_scope(linux, flags):
    result = linux("arm64", *flags, cached=False)
    assert result.returncode == 0, result.stderr
    _, prep, check = result.stdout.split("run\n--rm\n")
    assert ":/inputs:ro" in prep and ":/source" not in prep
    assert "pytest==" in prep and "--hash=sha256:" in prep and "alveo-cli" not in prep
    assert ("fastapi==" in prep) == (not flags)
    assert "--network=none" in check and ":/source:ro" in check
    assert ("tests/acceptance/test_release_artifacts.py" in check) == (not flags)


@pytest.mark.parametrize("flags", [("--cor",), ("--core", "--other")])
def test_invalid_scope_stops_before_docker(linux, flags):
    result = linux("arm64", *flags, cached=False)
    assert result.returncode == 2, result.stderr
    assert not result.stdout


def test_incomplete_cache_never_falls_back_to_downloads(tmp_path, linux):
    (tmp_path / "arm64/debs").mkdir(parents=True)
    (tmp_path / "arm64/cache.tar").write_bytes(b"fixture")
    result = linux("arm64", "--core")
    assert result.returncode == 2, result.stderr
    assert not result.stdout


def test_core_ci_keeps_the_compatibility_and_legacy_input_checks():
    script = (ROOT / "scripts/check_distribution.sh").read_text()
    core = script.split('if [ "${2:-}" = --core ]; then', 1)[1].split("exit 0", 1)[0]
    for name in ("test_public_surfaces.py", "test_schema.py"):
        assert f"tests/contract/{name}" in core.split()
