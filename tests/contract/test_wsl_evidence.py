"""Release-host checks use real local kernel data and synthetic package inputs."""

import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import verify_wsl

    return verify_wsl


def test_wrong_kernel_stops_before_sync_or_artifact_creation(tmp_path):
    if "wsl2" in platform.release().lower():
        return
    result = subprocess.run(
        ["sh", SCRIPTS / "verify_release_host.sh", "wsl2"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2 and "WSL2" in result.stderr
    assert not list(tmp_path.iterdir())


def test_platform_requires_all_four_installs_and_artifact_verification(verifier):
    installs = "tests/integration/test_uv_install.py"
    artifacts = "tests/acceptance/test_release_artifacts.py"
    # Compare the explicit runner policy with the actual parametrized cases.
    collected = subprocess.check_output(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", installs, artifacts],
        cwd=SCRIPTS.parent,
        env={**os.environ, "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        text=True,
        timeout=30,
    )
    passed = {node: "pass" for node in collected.splitlines() if node.startswith("tests/")}
    assert len(passed) >= 18
    assert verifier.required_cases(passed) == sorted(passed)
    for node in passed:
        with pytest.raises(ValueError):
            verifier.required_cases({name: state for name, state in passed.items() if name != node})
        with pytest.raises(ValueError):
            verifier.required_cases({**passed, node: "skip"})
    skipped = [
        "tests/acceptance/test_aidlc_evolution.py::test_native_sensor",
        "tests/integration/sidecar/test_compose.py::test_real_compose_startup_and_ag_ui",
    ]
    report = verifier.PlatformReports()
    report.cases = {**passed, **dict.fromkeys(skipped, "skip")}
    assert report.summary()["passed"] == sorted(passed)
    assert report.summary()["skipped"] == skipped


def test_installed_receipts_must_match_local_artifacts_and_host(verifier, tmp_path):
    from verify_distribution import checksums

    rows = []
    for name in ("package.whl", "package.tar.gz"):
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        rows.append(
            {
                "artifact": name,
                "artifact_sha256": hashlib.sha256(data).hexdigest(),
                "platform": {"machine": platform.machine(), "system": platform.system()},
                "python": {"version": platform.python_version()},
                "sqlite": {"concurrent_wal_version_check": "pass"},
                "standalone_ledger": "pass",
                "project_references": "pass",
                "scoped_commands": "pass",
                "workspace_portability": "pass",
                "definition_authoring": "pass",
            }
        )
    for name in ("sbom.cdx.json", "constraints.txt", "sidecar-requirements.txt"):
        (tmp_path / name).write_bytes(b"fixture")
    manifest = checksums(tmp_path)
    (tmp_path / "SHA256SUMS").write_bytes(manifest)

    def verify(*items):
        raw = "".join(json.dumps(item) + "\n" for item in items).encode()
        (tmp_path / "installation.jsonl").write_bytes(raw)
        assert verifier.check_installations(tmp_path) == {
            "SHA256SUMS": hashlib.sha256(manifest).hexdigest(),
            "installation.jsonl": hashlib.sha256(raw).hexdigest(),
        }

    wheel, sdist = rows
    verify(wheel, sdist)
    for items in (
        (wheel,),
        (wheel, wheel),
        (wheel, sdist, wheel),
        (wheel, dict(sdist, artifact_sha256="0" * 64)),
        (wheel, dict(sdist, platform={})),
        (wheel, dict(sdist, standalone_ledger="not-run")),
    ):
        with pytest.raises(ValueError):
            verify(*items)
    (tmp_path / "constraints.txt").write_bytes(b"drift")
    with pytest.raises(ValueError):
        verify(wheel, sdist)
