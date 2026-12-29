"""Release PR normalization and owner-signed Core publication boundaries."""

import hashlib
import json
import shutil
import tomllib
from pathlib import Path

import pytest
import yaml
from pydantic import TypeAdapter

from alveo.quality.release import ReleaseVersion

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def release(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import core_publication

    return core_publication


def test_core_release_policy(release):
    settings = json.loads((ROOT / "release-please-config.json").read_text())
    project = settings["packages"]["."]
    assert settings["draft-pull-request"] is True
    semver, _ = release.version(ROOT)
    assert project["release-type"] == "python"
    assert project["versioning"] == "default" and project["prerelease"] is False
    assert "prerelease-type" not in project
    if semver == "0.1.0-beta.1":
        assert project["release-as"] == "1.0.0"
    else:
        assert "-" not in semver
        assert int(semver.split(".")[0]) >= 1
        if "release-as" in project:
            assert project["release-as"] == semver == "1.0.0"
    workflow = yaml.safe_load((ROOT / ".github/workflows/release-please.yml").read_text())
    step = workflow["jobs"]["propose"]["steps"][0]
    assert step["with"]["skip-github-release"] is True
    package = release.package_version("0.1.0-beta.1")
    assert TypeAdapter(ReleaseVersion).validate_python(package) == "0.1.0b1"


def test_alpha_is_a_release_version():
    assert TypeAdapter(ReleaseVersion).validate_python("0.1.0a1") == "0.1.0a1"


@pytest.mark.parametrize(
    ("semver", "package"),
    [
        ("0.1.0-alpha.1", "0.1.0a1"),
        ("0.1.0-beta.1", "0.1.0b1"),
        ("1.2.3-beta.2", "1.2.3b2"),
        ("1.0.0-rc.3", "1.0.0rc3"),
        ("1.0.0", "1.0.0"),
        ("2.0.0", "2.0.0"),
    ],
)
def test_pr_updates_only_our_project_and_lock(release, tmp_path, semver, package):
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    manifest = tmp_path / ".release-please-manifest.json"
    manifest.write_text(json.dumps({".": semver}))
    pyproject = tmp_path / "pyproject.toml"
    before = tomllib.loads(pyproject.read_text())["project"]["version"]

    def updated(text, new):
        marker = f'name = "alveo-cli"\nversion = "{before}"'
        assert text.count(marker) == 1
        return text.replace(marker, f'name = "alveo-cli"\nversion = "{new}"')

    pyproject.write_text(updated(pyproject.read_text(), semver))
    lock = tmp_path / "uv.lock"
    original = lock.read_text()
    release.normalize(tmp_path)
    release.normalize(tmp_path)
    assert release.version(tmp_path) == (semver, package)
    assert lock.read_text() == updated(original, package)
    lock.write_text(original.replace('name = "alveo-cli"', 'name = "unrelated"'))
    with pytest.raises(ValueError):
        release.version(tmp_path)


@pytest.mark.parametrize(
    "bad", ["v1.0.0", "0.1.0.dev0", "1.0.0-alpha.02", "1.0.0+build", "1.2.3\n"]
)
def test_invalid_manifest_is_not_a_release(release, bad):
    with pytest.raises(ValueError):
        release.package_version(bad)


@pytest.mark.parametrize("version", ["0.1.0a1", "1.0.0"])
def test_real_signature_binds_destination_revision_and_bytes(release, version):
    signing = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    from alveo.quality.evidence import Approval, signing_bytes

    key = signing.Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw().hex()
    receipt = hashlib.sha256(b"prepared private record").hexdigest()
    args = ["github", version, "1" * 40, "2" * 64, "1234"]
    subject = release.subject(*args)
    signature = key.sign(signing_bytes("publish", receipt, subject, "reviewed")).hex()
    intent = Approval(purpose="publish", subject=subject, reason="reviewed", signature=signature)
    release.authorize(public, receipt, intent, *args)
    for index, changed in enumerate(["pypi", "0.1.0a2", "3" * 40, "4" * 64, "2345"]):
        copy = list(args)
        copy[index] = changed
        with pytest.raises(ValueError):
            release.authorize(public, receipt, intent, *copy)
    with pytest.raises(ValueError):
        release.authorize(public, "0" * 64, intent, *args)


def test_publisher_is_manual_and_separates_authorities():
    workflow = yaml.safe_load((ROOT / ".github/workflows/publish.yml").read_text())
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert workflow["permissions"] == {"contents": "read"}
    for destination in ("github", "pypi"):
        job = workflow["jobs"][destination]
        assert job["environment"] == destination
        assert "verify" in job["needs"]
        assert job["permissions"].get("id-token", "none") == (
            "write" if destination == "pypi" else "none"
        )
        assert job["permissions"].get("contents") == (
            "write" if destination == "github" else "read"
        )
        assert not any("checkout@" in step.get("uses", "") for step in job["steps"])
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if "uses" in step:
                digest = step["uses"].split("@")[1]
                assert len(digest) == 40 and int(digest, 16)


def test_upgrade_rehearsal_selects_only_reviewed_bases(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tests/acceptance"))
    import benchmark_upgrade as probe

    assert probe.BASES[probe.ALPHA4] == "0.1.0a4"
    assert (
        probe.BASES["c20853199bf4000fc0a2e08ff41745a17cb4ce68824e442264a0d67be295af78"] == "0.1.0b1"
    )
    assert "0" * 64 not in probe.BASES
