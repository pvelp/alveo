import hashlib
from pathlib import Path

import pytest

from alveo.providers.runtimes import openbot_package as package


def fixtures(tmp: Path, monkeypatch):
    release = tmp / "release"
    release.mkdir()
    # Synthetic distribution fingerprints exercise the verifier offline.
    pins = {}
    for name in package.RELEASE_FILES:
        data = name.encode()
        target = release / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        pins[name] = hashlib.sha256(data).hexdigest()
    monkeypatch.setattr(package, "RELEASE_FILES", pins)
    root = tmp / "tenant"
    root.mkdir()
    for name, body in {
        "brand": "tenant: {id: demo, product_name: Example}\nunknown: untouched\n",
        "agents": "agents: [{id: dormant, name: Dormant, title: Agent, role_description: Help, "
        "type: remote-ag-ui, endpoint: ''}]",
        "channels": "channels: [{id: main, name: Main, description: Notes, "
        "permitted_agents: [dormant], allowed_groups: [all]}]",
        "model": "model: {provider: openai, credential_secret_ref: owner-ref, default_model: m}",
        "knowledge": "sources: []",
        "skills": "skills: []",
    }.items():
        (root / f"{name}.yaml").write_text(body)
    (root / "agents").mkdir()
    return release, root


def test_additive_package_artifact_and_conditional_inverse(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    before = {p: p.read_bytes() for p in root.glob("*.yaml")}
    inventory = package.export_package(release, root, "demo")
    assert inventory.empty_endpoints == ("dormant",)
    assert "owner-ref" not in repr(inventory)
    preview = package.preview_agent(release, root, "demo", "reviewer")
    assert preview == package.preview_agent(release, root, "demo", "reviewer")
    addition = package.merge_artifact(release, root, preview, preview.digest)
    assert addition.path == "agents/alveo-reviewer.yaml"
    assert addition.contents is not None
    target = root / addition.path
    assert not target.exists()
    target.write_bytes(addition.contents)
    info = target.stat()
    receipt = package.CreatedDeclaration(preview.digest, addition.path, info.st_dev, info.st_ino)
    inverse = package.inverse_artifact(release, root, preview, preview.digest, receipt)
    with pytest.raises(package.PackageError):
        package.inverse_artifact(
            release,
            root,
            preview,
            preview.digest,
            package.CreatedDeclaration(preview.digest, addition.path, info.st_dev, info.st_ino + 1),
        )
    assert inverse.path == addition.path and inverse.contents is None
    assert all(p.read_bytes() == data for p, data in before.items())
    target.write_bytes(addition.contents + b"# owner edit")
    with pytest.raises(package.PackageError):
        package.inverse_artifact(release, root, preview, preview.digest, receipt)


def test_refuses_cross_tenant_preimage_drift_and_wrong_distribution(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    plan = package.preview_agent(release, root, "demo", "reviewer")
    with pytest.raises(package.PackageError):
        package.export_package(release, root, "other")
    with pytest.raises(package.PackageError):
        package.merge_artifact(release, root, plan, "unreviewed")
    (root / "brand.yaml").write_text("tenant: {id: demo, product_name: Edited}\n")
    with pytest.raises(package.PackageError):
        package.merge_artifact(release, root, plan, plan.digest)
    (release / "package.json").write_text('{"name":"OpenBot","version":"0.87.0"}')
    with pytest.raises(package.PackageError):
        package.export_package(release, root, "demo")


def test_rejects_duplicate_rows_and_linked_resources(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    target = root / "agents/other.yml"
    target.write_text((root / "agents.yaml").read_text())
    with pytest.raises(package.PackageError):
        package.preview_agent(release, root, "demo", "reviewer")
    target.unlink()
    target.symlink_to(root / "agents.yaml")
    with pytest.raises(package.PackageError):
        package.export_package(release, root, "demo")


def test_selected_skill_requires_exact_explicit_connector_tool_grant(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    (root / "skills.yaml").write_text(
        "skills: [{slug: read-files, title: Read, summary: Review, "
        "instructions: Inspect selected files, tools: [drive/read]}]"
    )
    with pytest.raises(package.PackageError):
        package.preview_agent(release, root, "demo", "reviewer", skills=("read-files",))
    preview = package.preview_agent(
        release, root, "demo", "reviewer", skills=("read-files",), granted_tools=("drive/read",)
    )
    change = package.merge_artifact(release, root, preview, preview.digest)
    assert (
        change.contents
        and b'"read-files"' in change.contents
        and b"drive/read" not in change.contents
    )
