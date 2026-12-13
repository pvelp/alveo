import json
import os

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def invoke(*args):
    return CliRunner().invoke(app, ["workspace", *map(str, args)])


def bind(store, roots, config, manifest):
    config.write_text(json.dumps(manifest), encoding="utf-8")
    args = ["bind", "--config", config, "--store", store, "--json"]
    for key, path in roots.items():
        args.extend(["--root", f"{key}={path}"])
    preview = invoke(*args)
    assert preview.exit_code == 0, preview.output
    digest = json.loads(preview.stdout)["digest"]
    result = invoke(*args, "--approve", digest)
    assert result.exit_code == 0, result.output
    return digest


@pytest.fixture
def configured(tmp_path):
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    notes = tmp_path / "notes"
    docs = notes / "Product"
    docs.mkdir(parents=True)
    (docs / "Видение.md").write_text("private-body")
    research = tmp_path / "research"
    research.mkdir()
    roots = {"notes": notes, "market": research}
    manifest = {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "organization": "company",
        "departments": ["delivery"],
        "roots": {"notes": "knowledge", "market": "knowledge"},
        "projects": {
            "product": {
                "kind": "business",
                "sources": ["notes"],
                "department": "delivery",
                "canonical_sources": {"vision": {"root": "notes", "path": "Product/Видение.md"}},
            },
            "other": {"kind": "business", "sources": ["market"]},
        },
    }
    config = tmp_path / "manifest.json"
    digest = bind(store, roots, config, manifest)
    return store, roots, config, manifest, digest


def show(store, project="product", artifact="vision"):
    return invoke(
        "show", "studio", "--project", project, "--artifact", artifact, "--store", store, "--json"
    )


def test_lookup_returns_only_the_selected_document_metadata(configured):
    store, roots, _, _, digest = configured
    roots["market"].rename(roots["market"].with_name("offline"))
    result = show(store)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "workspace_id": "studio",
        "project_id": "product",
        "artifact": "vision",
        "root": "notes",
        "path": "Product/Видение.md",
        "local_path": str(roots["notes"] / "Product/Видение.md"),
        "binding_digest": digest,
    }
    assert "private-body" not in result.output


@pytest.mark.parametrize(
    ("project", "artifact"),
    [
        ("other", "vision"),
        ("missing", "vision"),
        ("product", "backlog"),
        ("product", "roadmap"),
    ],
)
def test_lookup_refuses_unassigned_or_engineering_artifacts(configured, project, artifact):
    store, *_ = configured
    result = show(store, project, artifact)
    assert result.exit_code != 0
    assert "Видение" not in result.output


@pytest.mark.parametrize(
    "change", ["leaf-link", "parent-link", "hardlink", "missing", "folder", "root-swap"]
)
def test_lookup_refuses_stale_or_unsafe_local_sources(configured, change):
    store, roots, *_ = configured
    root = roots["notes"]
    target = root / "Product" / "Видение.md"
    if change == "root-swap":
        root.rename(root.with_name("old"))
        target.parent.mkdir(parents=True)
        target.touch()
    elif change == "parent-link":
        target.parent.rename(root / "hidden")
        target.parent.symlink_to(root / "hidden", target_is_directory=True)
    else:
        target.unlink()
        if change == "leaf-link":
            target.symlink_to(store / "missing")
        elif change == "hardlink":
            original = root / "private.txt"
            original.touch()
            os.link(original, target)
        elif change == "folder":
            target.mkdir()
    assert show(store).exit_code != 0


def test_reassigning_a_source_changes_approval_and_portable_export(configured):
    store, roots, config, manifest, old_digest = configured
    manifest["projects"]["product"]["canonical_sources"]["vision"]["path"] = "Product/New.md"
    config.write_text(json.dumps(manifest), encoding="utf-8")
    args = ["bind", "--config", config, "--store", store]
    for key, path in roots.items():
        args.extend(["--root", f"{key}={path}"])
    assert invoke(*args, "--approve", old_digest).exit_code != 0
    assert json.loads(show(store).stdout)["path"] == "Product/Видение.md"
    (roots["notes"] / "Product/New.md").touch()
    new_digest = bind(store, roots, config, manifest)
    assert json.loads(show(store).stdout)["binding_digest"] == new_digest != old_digest
    exported = invoke("export", "studio", "--store", store)
    assert exported.exit_code == 0
    assert json.loads(exported.stdout)["projects"]["product"]["canonical_sources"] == {
        "vision": {"root": "notes", "path": "Product/New.md"}
    }
    assert str(roots["notes"]) not in exported.stdout


def test_lookup_uses_directory_metadata_without_opening_the_document(configured, monkeypatch):
    from alveo.bootstrap.workspace import workspace_artifact_source

    store, *_ = configured
    original = os.open

    def check_open(path, flags, *args, **kwargs):
        assert "Видение.md" not in os.fsdecode(path)
        return original(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", check_open)
    assert workspace_artifact_source(store, "studio", "product", "vision")["root"] == "notes"


@pytest.mark.parametrize("selection", [["--project", "product"], ["--artifact", "vision"]])
def test_lookup_requires_both_selectors(configured, selection):
    store, *_ = configured
    result = invoke("show", "studio", "--store", store, *selection)
    assert result.exit_code == 2
    assert "--project" in result.output and "--artifact" in result.output


@pytest.mark.parametrize("replaced", ["directory", "root", "file"])
def test_lookup_rechecks_path_identity_before_returning(configured, monkeypatch, replaced):
    from alveo.bootstrap import workspace

    store, roots, *_ = configured
    path = roots["notes"] / "Product/Видение.md"
    original_stat = os.stat
    checked = False

    def replace_after_stat(name, *args, **kwargs):
        nonlocal checked
        result = original_stat(name, *args, **kwargs)
        if name == path.name and "dir_fd" in kwargs and not checked:
            checked = True
            if replaced == "file":
                path.rename(path.with_suffix(".old"))
                path.touch()
            else:
                parent = roots["notes"] if replaced == "root" else path.parent
                parent.rename(parent.with_name("previous"))
                path.parent.mkdir(parents=True)
                path.touch()
        return result

    monkeypatch.setattr(os, "stat", replace_after_stat)
    with pytest.raises(ValueError):
        workspace.workspace_artifact_source(store, "studio", "product", "vision")
    assert checked


def test_existing_v1_owner_binding_retains_its_approval(tmp_path):
    import hashlib

    from alveo.bootstrap.workspace import bind_workspace, export_workspace, show_workspace
    from alveo.config.workspace import WorkspaceManifest

    store = tmp_path / "store"
    notes = tmp_path / "notes"
    store.mkdir(mode=0o700)
    notes.mkdir()

    def directory(path):
        info = path.stat()
        return {"device": info.st_dev, "inode": info.st_ino, "path": str(path)}

    manifest = {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "roots": {"notes": "knowledge"},
        "projects": {"studio": {"kind": "business", "sources": ["notes"], "repositories": []}},
    }
    legacy = {
        "manifest": manifest,
        "store": directory(store),
        "previous_digest": None,
        "bindings": {"notes": {**directory(notes), "registration": None}},
    }
    body = (json.dumps(legacy, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    digest = hashlib.sha256(body).hexdigest()
    packet = f"ALVEO-WORKSPACE/1 studio {digest}\n".encode() + body
    state = store / "workspace-studio.binding"
    state.write_bytes(packet)
    state.chmod(0o600)
    assert show_workspace(store, "studio")["digest"] == digest
    assert export_workspace(store, "studio") == manifest
    retried = bind_workspace(
        WorkspaceManifest.model_validate(manifest), store, {"notes": notes}, approval=digest
    )
    assert retried["digest"] == digest
    assert state.read_bytes() == packet
