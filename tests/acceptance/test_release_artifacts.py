"""Verify exact local inputs before attempting a package install."""

import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VERIFY = ROOT / "scripts/verify_distribution.py"


def verify(directory, *args):
    return subprocess.run(
        [sys.executable, VERIFY, "verify", directory, *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_verification_rejects_replaced_wheel_with_regenerated_local_manifest(tmp_path):
    for name in ("package.whl", "package.tar.gz", "sbom.cdx.json", "constraints.txt"):
        (tmp_path / name).write_bytes(b"fixture")

    def generate():
        manifest = subprocess.check_output([sys.executable, VERIFY, "checksums", tmp_path])
        (tmp_path / "SHA256SUMS").write_bytes(manifest)
        return hashlib.sha256(manifest).hexdigest()

    pin = generate()
    checked = verify(tmp_path, "--manifest-sha256", pin)
    assert checked.returncode == 0, checked.stderr
    (tmp_path / "package.whl").write_bytes(b"replacement")
    generate()
    assert verify(tmp_path, "--manifest-sha256", pin).returncode == 2
    assert verify(tmp_path).returncode == 2


@pytest.mark.parametrize(
    "pattern", ["*.whl", "*.tar.gz", "sbom.cdx.json", "constraints.txt", "sidecar-requirements.txt"]
)
def test_pinned_distribution_rejects_byte_drift(distribution, pattern, tmp_path):
    shutil.copytree(distribution, tmp_path, dirs_exist_ok=True)
    pin = hashlib.sha256((tmp_path / "SHA256SUMS").read_bytes()).hexdigest()
    assert verify(tmp_path, "--manifest-sha256", pin).returncode == 0
    with next(tmp_path.glob(pattern)).open("ab") as stream:
        stream.write(b"changed")
    assert verify(tmp_path, "--manifest-sha256", pin).returncode == 2


def test_sidecar_closure_uses_only_hashes_in_the_project_lock(distribution):
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    packages = {p["name"]: p for p in lock["package"]}
    requirements = (distribution / "sidecar-requirements.txt").read_text()
    selected = set()
    for line in requirements.replace("\\\n", "").splitlines():
        spec, *hashes = line.split("--hash=sha256:")
        name, version = spec.split(";")[0].strip().split("==")
        selected.add(name)
        package = packages[name]
        assert package["version"] == version
        allowed = {item["hash"] for item in package.get("wheels", [])}
        if "sdist" in package:
            allowed.add(package["sdist"]["hash"])
        assert hashes and all(f"sha256:{h.strip()}" in allowed for h in hashes)
    assert {"ag-ui-protocol", "uvicorn", "fastapi", "dulwich"} <= selected
    assert not selected.intersection({"mcp", "pytest", "alveo-cli"})


def test_detached_release_signature_needs_correct_key_and_current_bytes(distribution, tmp_path):
    ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    key = ed.Ed25519PrivateKey.generate()
    signature = tmp_path / "signature"
    signature.write_bytes(key.sign((distribution / "SHA256SUMS").read_bytes()))

    def check(signer):
        return verify(
            distribution,
            "--signature",
            signature,
            "--public-key",
            signer.public_key().public_bytes_raw().hex(),
        )

    assert check(key).returncode == 0
    assert check(ed.Ed25519PrivateKey.generate()).returncode == 2
    signature.write_bytes(bytes(64))
    assert check(key).returncode == 2


def test_optional_components_and_licenses_match_release_inputs(distribution):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    sbom = json.loads((distribution / "sbom.cdx.json").read_bytes())
    assert sbom["bomFormat"] == "CycloneDX"
    included = {item["name"]: item["version"] for item in sbom["components"]}
    assert {"pydantic", "fastapi", "mcp", "cryptography"} <= included.keys()
    assert "pytest" not in included
    with zipfile.ZipFile(next(distribution.glob("*.whl"))) as wheel:
        prefix = f"alveo_cli-{project['version']}.dist-info"
        assert wheel.read(f"{prefix}/licenses/LICENSE") == (ROOT / "LICENSE").read_bytes()
        for item in wheel.namelist():
            if item.startswith("alveo/") and not item.endswith("/"):
                assert wheel.read(item) == (ROOT / "src" / item).read_bytes()
    with tarfile.open(next(distribution.glob("*.tar.gz"))) as source:
        for name in ("README.md", "README.ru.md", "LICENSE", "pyproject.toml", "uv.lock"):
            member = source.extractfile(f"alveo_cli-{project['version']}/{name}")
            assert member and member.read() == (ROOT / name).read_bytes()
