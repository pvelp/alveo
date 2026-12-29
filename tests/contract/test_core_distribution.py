"""Verify the independently built ALVEO Core distribution."""

import hashlib
import json
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def core(tmp_path_factory):
    output = tmp_path_factory.mktemp("core")
    subprocess.run(
        ["sh", "scripts/build_distribution.sh", output, "--core"],
        cwd=ROOT,
        check=True,
        timeout=120,
    )
    return output


def run_verifier(directory, operation, *args):
    return subprocess.run(
        [sys.executable, "scripts/verify_distribution.py", operation, directory, "--core", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_core_contains_exactly_the_base_lock_closure_and_universal_code(core):
    packages = {p["name"]: p for p in tomllib.loads((ROOT / "uv.lock").read_text())["package"]}
    pending = ["alveo-cli"]
    expected = {}
    while pending:
        name = pending.pop()
        if name not in expected:
            expected[name] = packages[name]["version"]
            pending.extend(dep["name"] for dep in packages[name].get("dependencies", []))
    project_version = expected.pop("alveo-cli")
    assert not expected.keys() & {"fastapi", "ag-ui-protocol", "uvicorn", "mcp", "cryptography"}
    sbom = json.loads((core / "sbom.cdx.json").read_bytes())
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["metadata"]["component"]["version"] == project_version
    assert {item["name"]: item["version"] for item in sbom["components"]} == expected
    constraints = (core / "constraints.txt").read_text().splitlines()
    assert (
        dict(
            line.split(";")[0].strip().split("==")
            for line in constraints
            if line.strip() and not line.lstrip().startswith("#")
        )
        == expected
    )
    with zipfile.ZipFile(next(core.glob("*.whl"))) as wheel:
        assert "alveo/server/app.py" in wheel.namelist()
        assert "alveo/providers/runtimes/claude.py" in wheel.namelist()


def test_core_manifest_is_exhaustive_and_requires_an_independent_pin(core):
    inventory = sorted(
        [
            next(core.glob("*.whl")),
            next(core.glob("*.tar.gz")),
            core / "sbom.cdx.json",
            core / "constraints.txt",
        ]
    )
    assert set(core.iterdir()) == {*inventory, core / "SHA256SUMS"}
    manifest = "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in inventory
    ).encode()
    assert (core / "SHA256SUMS").read_bytes() == manifest
    pin = hashlib.sha256(manifest).hexdigest()
    checked = run_verifier(core, "verify", "--manifest-sha256", pin)
    assert checked.returncode == 0, checked.stderr
    assert run_verifier(core, "verify").returncode == 2
    assert run_verifier(core, "verify", "--manifest-sha256", "0" * 64).returncode == 2


@pytest.mark.parametrize("extra", ["sidecar-requirements.txt", "sidecar.oci.tar", "other.txt"])
def test_core_refuses_unlisted_files_even_with_unchanged_reviewed_manifest(core, tmp_path, extra):
    shutil.copytree(core, tmp_path, dirs_exist_ok=True)
    pin = hashlib.sha256((tmp_path / "SHA256SUMS").read_bytes()).hexdigest()
    (tmp_path / extra).touch()
    result = run_verifier(tmp_path, "checksums")
    assert result.returncode == 2 and "Core inventory" in result.stderr
    assert run_verifier(tmp_path, "verify", "--manifest-sha256", pin).returncode == 2


def test_core_requires_regular_constraints_and_checks_them_before_smoke(core, tmp_path):
    shutil.copytree(core, tmp_path, dirs_exist_ok=True)
    constraints = tmp_path / "constraints.txt"
    constraints.unlink()
    assert run_verifier(tmp_path, "checksums").returncode == 2
    constraints.symlink_to(core / "constraints.txt")
    assert run_verifier(tmp_path, "checksums").returncode == 2
    constraints.unlink()
    constraints.write_bytes(b"changed")
    result = run_verifier(tmp_path, "smoke", "--constraints", constraints, "--require-wal")
    assert result.returncode == 2 and "SHA256SUMS" in result.stderr


def test_core_smoke_reads_constraints_inside_a_spaced_path(core, tmp_path):
    """uv must read the actual constraint, even when the path contains spaces."""
    bundle = tmp_path / "Core release"
    shutil.copytree(core, bundle)
    constraints = bundle / "constraints.txt"
    # A real, incompatible constraint stops uv before the installed CLI runs.
    constraints.write_text("typer==0.0.0+localguard\n")
    inventory = run_verifier(bundle, "checksums")
    assert inventory.returncode == 0
    (bundle / "SHA256SUMS").write_text(inventory.stdout)
    pin = hashlib.sha256((bundle / "SHA256SUMS").read_bytes()).hexdigest()
    result = run_verifier(bundle, "smoke", "--constraints", constraints, "--manifest-sha256", pin)
    assert result.returncode == 2
    assert "0.0.0+localguard" in result.stderr


@pytest.mark.parametrize("script", ["build_distribution.sh", "check_distribution.sh"])
def test_core_does_not_fall_back_to_full_verification_for_mixed_modes(script, tmp_path):
    output = tmp_path / "dist"
    result = subprocess.run(
        ["sh", ROOT / "scripts" / script, output, "--core", "--wsl2-tests"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 2 and "Usage" in result.stderr
    assert not output.exists()
