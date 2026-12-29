"""Protect the native beta-to-stable recovery gate and its pinned inputs."""

import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_upgrade_precedes_provenance_on_every_install_host():
    jobs = yaml.safe_load((ROOT / ".github/workflows/core-candidate.yml").read_text())["jobs"]
    install = jobs["install"]
    assert set(install["strategy"]["matrix"]["host"]) == {
        "macos-15",
        "ubuntu-24.04-arm",
        "ubuntu-24.04",
    }
    assert "install" in jobs["provenance"]["needs"]
    assert not install.get("continue-on-error")
    steps = install["steps"]
    (probe,) = [step for step in steps if "verify_core_upgrade.sh" in step.get("run", "")]
    (version,) = [step for step in steps if step.get("id") == "metadata"]
    assert "scripts/core_publication.py version" in version["run"]
    assert steps.index(version) < steps.index(probe)
    assert probe["if"] == "steps.metadata.outputs.version == '1.0.0'"
    assert not probe.get("continue-on-error")
    assert jobs["build"]["outputs"]["manifest"] == "${{ steps.inventory.outputs.manifest }}"
    (smoke,) = [step for step in steps if "verify_distribution.py smoke" in step.get("run", "")]
    assert steps.index(smoke) < steps.index(probe)
    assert '--manifest-sha256 "$CORE_MANIFEST"' in smoke["run"]
    for step in (smoke, probe):
        assert step["env"]["CORE_MANIFEST"] == "${{ needs.build.outputs.manifest }}"
    assert '"$CORE_MANIFEST"' in probe["run"]
    assert "/v0.1.0-beta.1/alveo_cli-0.1.0b1-py3-none-any.whl" in probe["run"]
    assert "verify_core_upgrade.sh" in probe["run"] and "> upgrade.json" in probe["run"]
    (receipt,) = [step for step in steps if step.get("with", {}).get("path") == "upgrade.json"]
    assert steps.index(probe) < steps.index(receipt)
    assert receipt["if"] == probe["if"]
    assert receipt["with"]["name"] == "upgrade-${{ matrix.host }}"
    assert receipt["with"]["if-no-files-found"] == "error"


def test_reject_unverified_beta_before_invoking_uv(tmp_path):
    beta = tmp_path / "alveo_cli-0.1.0b1-py3-none-any.whl"
    beta.write_bytes(b"not the release")
    result = subprocess.run(
        ["bash", "scripts/verify_core_upgrade.sh", str(beta), str(tmp_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode and "beta checksum" in result.stderr and not result.stdout
