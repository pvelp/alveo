import hashlib
import json
import os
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


def test_defaults_omit_blank_endpoint_and_channel_members_without_loading_env(
    tmp_path, monkeypatch
):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    monkeypatch.setenv("PICKED_URL", "https://not-read.invalid/")
    (root / "agents/optional.yml").write_text(
        "id: picked\nname: ${PICKED_NAME:-Your Bot}\ntitle: Bot\nrole_description: Support\n"
        "type: ${PICKED_KIND:-remote-ag-ui}\nendpoint: ${PICKED_URL:-}\n"
    )
    channel = root / "channels.yaml"
    channel.write_text(channel.read_text().replace("[dormant]", "[dormant, picked]"))
    inventory = package.export_package(release, root, "demo")
    assert inventory.agent_ids == ("dormant", "picked")
    assert inventory.conditional_endpoints == ("picked",)
    assert inventory.default_agent_ids == ()
    assert inventory.default_channel_agents == (("main", ()),)
    assert "not-read.invalid" not in repr(inventory)


@pytest.mark.parametrize(
    "endpoint",
    ["${REQUIRED_URL}", "${BAD-SYNTAX:-}", "${URL:-${OTHER}}", "https://user:pw@example.org"],
)
def test_unresolved_or_unsafe_endpoint_blocks_preview(tmp_path, monkeypatch, endpoint):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    agents = root / "agents.yaml"
    agents.write_text(agents.read_text().replace("''", repr(endpoint)))
    with pytest.raises(package.PackageError) as error:
        package.preview_agent(release, root, "demo", "reviewer")
    assert endpoint not in str(error.value)


def test_refuse_secret_like_role_and_invalid_upstream_skill_slug(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    with pytest.raises(package.PackageError):
        package.preview_agent(release, root, "demo", "sk-fakeexamplekey")
    (root / "skills.yaml").write_text(
        "skills: [{slug: bad-, title: Read, summary: Review, instructions: Inspect files}]"
    )
    with pytest.raises(package.PackageError):
        package.export_package(release, root, "demo")


@pytest.mark.parametrize("with_agents", [False, True])
def test_local_owner_apply_reconciles_exact_retry_without_adopting(
    tmp_path, monkeypatch, with_agents
):
    from typer.testing import CliRunner

    from alveo.cli import app

    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    if with_agents:
        (root / "agents/notes.yml").write_text(
            "id: notes\nname: Notes\ntitle: Helper\nrole_description: Assist\n"
            "type: built-in\nsystem_prompt: Help\nextra: keep # preserve comments\n"
        )
    else:
        (root / "agents").rmdir()
        (root / "skills.yaml").unlink()
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    args = [
        str(root),
        "--release-checkout",
        str(release),
        "--tenant",
        "demo",
        "--role",
        "reviewer",
        "--json",
    ]
    runner = CliRunner()
    result = runner.invoke(app, ["openbot", "preview", *args])
    assert result.exit_code == 0, result.output
    preview = json.loads(result.output)
    target = root / preview["path"]
    command = ["openbot", "apply", *args, "--confirm", preview["digest"]]
    assert runner.invoke(app, command[:-1] + ["0" * 64]).exit_code == 2
    assert (root / "agents").exists() == with_agents
    assert not target.exists()
    result = runner.invoke(app, command)
    assert result.exit_code == 0, result.output
    applied = json.loads(result.output)
    assert applied["status"] == "created"
    assert applied["receipt"]["inode"] == target.stat().st_ino
    assert target.read_bytes() == preview["contents"].encode()
    declaration = json.loads(target.read_bytes())
    assert declaration["type"] == "built-in"
    assert declaration["skills"] == []
    assert declaration["role_description"] and declaration["system_prompt"]
    again = runner.invoke(app, command)
    assert again.exit_code == 0, again.output
    assert json.loads(again.output)["status"] == "already-present"
    assert json.loads(again.output)["receipt"] is None
    assert applied["receipt"]["inode"] == target.stat().st_ino
    assert all(p.read_bytes() == data for p, data in before.items())
    target.write_bytes(target.read_bytes() + b"# owner edit")
    assert runner.invoke(app, command).exit_code == 2
    assert target.read_bytes().endswith(b"# owner edit")


def test_apply_rechecks_release_and_package_before_commit(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    plan = package.preview_agent(release, root, "demo", "reviewer")
    target = root / "agents/alveo-reviewer.yaml"
    source = root / "channels.yaml"
    sync = os.fsync

    def edit_after_staging(fd):
        sync(fd)
        source.write_bytes(source.read_bytes() + b"\n# owner change")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", edit_after_staging)
        with pytest.raises(package.PackageError):
            package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert not target.exists()
    updated = package.preview_agent(release, root, "demo", "reviewer")
    assert updated.digest != plan.digest
    (release / "LICENSE").write_text("different distribution")
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", updated.digest)
    assert not target.exists()


def test_no_replace_at_publish_and_safe_reconciliation(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    plan = package.preview_agent(release, root, "demo", "reviewer")
    target = root / "agents/alveo-reviewer.yaml"
    rename = package.rename_no_replace

    def concurrent_create(*args):
        target.write_bytes(b"owner file")
        rename(*args)

    monkeypatch.setattr(package, "rename_no_replace", concurrent_create)
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert target.read_bytes() == b"owner file"


@pytest.mark.parametrize("with_agents", [False, True])
def test_recover_after_interruption_after_publish(tmp_path, monkeypatch, with_agents):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    if not with_agents:
        (root / "agents").rmdir()
    plan = package.preview_agent(release, root, "demo", "reviewer")
    rename = package.rename_no_replace

    def interrupt(*args):
        rename(*args)
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(package, "rename_no_replace", interrupt)
        with pytest.raises(package.PackageError):
            package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert package.apply_agent(release, root, "demo", "reviewer", plan.digest) is None
    assert package.export_package(release, root, "demo").default_agent_ids == ("alveo-reviewer",)


def test_replaced_agents_directory_invalidates_preview(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    plan = package.preview_agent(release, root, "demo", "reviewer")
    (root / "agents").rename(root / "retained")
    (root / "agents").mkdir()
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert not list((root / "agents").iterdir())


def test_retry_if_first_stage_failed_after_creating_agents_directory(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    (root / "agents").rmdir()
    plan = package.preview_agent(release, root, "demo", "reviewer")

    def fail_before_rename(*args):
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(package, "rename_no_replace", fail_before_rename)
        with pytest.raises(package.PackageError):
            package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert not list(root.glob(".alveo-*.tmp"))
    assert not (root / "agents/alveo-reviewer.yaml").exists()
    receipt = package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert receipt and receipt.preview_digest == plan.digest
    inverse = package.inverse_artifact(release, root, plan, plan.digest, receipt)
    assert inverse.expected_identity == (receipt.device, receipt.inode)


def test_refuse_shared_directory_and_exact_user_file_is_never_adopted(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    plan = package.preview_agent(release, root, "demo", "reviewer")
    addition = package.merge_artifact(release, root, plan, plan.digest)
    (root / "agents").chmod(0o777)
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    target = root / addition.path
    assert not target.exists()
    (root / "agents").chmod(0o700)
    target.write_bytes(addition.contents)
    stat = target.stat()
    assert package.apply_agent(release, root, "demo", "reviewer", plan.digest) is None
    assert target.stat().st_ino == stat.st_ino
    (root / "brand.yaml").write_text("tenant: {id: demo, product_name: Changed}")
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", plan.digest)


def test_apply_rechecks_skill_grants_and_permits_conditional_inverse(tmp_path, monkeypatch):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    (root / "skills.yaml").write_text(
        "skills: [{slug: read-files, title: Read, summary: Review, "
        "instructions: Inspect selected files, tools: [drive/read]}]"
    )
    args = (release, root, "demo", "reviewer")
    grants = {"skills": ("read-files",), "granted_tools": ("drive/read",)}
    plan = package.preview_agent(*args, **grants)
    with pytest.raises(package.PackageError):
        package.apply_agent(*args, plan.digest, skills=("read-files",))
    receipt = package.apply_agent(*args, plan.digest, **grants)
    assert receipt is not None
    target = root / receipt.path
    assert json.loads(target.read_bytes())["skills"] == ["read-files"]
    inverse = package.inverse_artifact(release, root, plan, plan.digest, receipt)
    assert inverse.expected_sha256 == hashlib.sha256(target.read_bytes()).hexdigest()
    assert package.apply_agent(*args, plan.digest, **grants) is None


@pytest.mark.parametrize(
    "content", ["agents: []\nagents: []", "agents: &a [*a]", "agents: !bad []"]
)
def test_malformed_yaml_rejected_without_writes(tmp_path, monkeypatch, content):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    plan = package.preview_agent(release, root, "demo", "reviewer")
    (root / "agents/other.yml").write_text(content)
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert not (root / "agents/alveo-reviewer.yaml").exists()


@pytest.mark.parametrize("with_agents", [False, True])
def test_interfered_stage_is_preserved_for_owner_review(tmp_path, monkeypatch, with_agents):
    release, root = fixtures(tmp_path.resolve(), monkeypatch)
    if not with_agents:
        (root / "agents").rmdir()
    plan = package.preview_agent(release, root, "demo", "reviewer")
    changed = []

    def edit_stage(source_fd, source, target_fd, target):
        path = root / source
        if path.is_dir():
            path = path / "alveo-reviewer.yaml"
        path.write_bytes(b"edited by owner")
        changed.append(path)
        raise OSError("interrupted")

    monkeypatch.setattr(package, "rename_no_replace", edit_stage)
    with pytest.raises(package.PackageError):
        package.apply_agent(release, root, "demo", "reviewer", plan.digest)
    assert changed[0].read_bytes() == b"edited by owner"
    assert not (root / "agents/alveo-reviewer.yaml").exists()
