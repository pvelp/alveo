import json
import os
import sqlite3
import stat

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.knowledge.index import KnowledgeIndex
from alveo.knowledge.journal import registered_owner_scope
from alveo.knowledge.provenance import ArtifactReader, ProvenanceError

FEATURE = "specs/001-accounts"


def project(root, title):
    constitution = root / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Owner project rules\n")
    feature = root / FEATURE
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text(f"- **FR-001-001** {title}\n")
    config = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "accounts", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(config, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return root


def test_real_fts_binds_registered_project_audience_and_cache(tmp_path):
    first = project(tmp_path / "first", "Ordinary ledger supports amber reconciliation.")
    second = project(tmp_path / "second", "Ordinary ledger supports blue reconciliation.")
    store = tmp_path / "shared"
    store.mkdir(mode=0o700)
    private = KnowledgeIndex(first, store)
    private.rebuild(feature=FEATURE)
    (first_file,) = store.glob("*.sqlite3")
    with sqlite3.connect(first_file) as database:
        schema = database.execute("SELECT sql FROM sqlite_schema WHERE name = 'terms'").fetchone()[
            0
        ]
        assert "USING fts5" in schema
    assert (
        private.search("ordinary amber", feature=FEATURE)["items"][0]["path"]
        == f"{FEATURE}/spec.md"
    )
    assert b"amber" not in first_file.read_bytes()
    other = KnowledgeIndex(second, store)
    assert other.search("amber", feature=FEATURE)["status"] == "unknown"
    other.rebuild(feature=FEATURE)
    assert other.search("blue", feature=FEATURE)["status"] == "found"
    assert other.search("amber", feature=FEATURE)["items"] == []
    (second_file,) = set(store.glob("*.sqlite3")) - {first_file}
    second_file.write_bytes(first_file.read_bytes())
    assert other.search("amber", feature=FEATURE)["items"] == []

    _, scope, _ = registered_owner_scope(first)
    external = KnowledgeIndex(
        first, store, reader=ArtifactReader(first, scope, "public", authorize=lambda _: True)
    )
    assert external.search("amber", feature=FEATURE)["items"] == []
    with pytest.raises(ProvenanceError, match="internal"):
        external.rebuild(feature=FEATURE)
    with pytest.raises(ProvenanceError, match="scope"):
        KnowledgeIndex(
            second,
            store,
            reader=ArtifactReader(second, scope, "internal", authorize=lambda _: True),
        )


def test_current_access_and_digests_are_required_again_before_rendering(tmp_path):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    _, scope, _ = registered_owner_scope(root)
    allowed = False
    reveal = ArtifactReader(root, scope, "internal", authorize=lambda _: allowed)
    scoped = KnowledgeIndex(root, store, reader=reveal)
    scoped.rebuild(feature=FEATURE)
    allowed = True
    assert scoped.search("durable", feature=FEATURE)["items"] == []
    scoped.rebuild(feature=FEATURE)
    assert scoped.search("durable", feature=FEATURE)["status"] == "found"
    allowed = False
    assert scoped.search("durable", feature=FEATURE)["items"] == []
    allowed = True
    path = root / FEATURE / "spec.md"
    path.write_text("- **FR-001-001** Inspect the revised ledger.\n")
    assert scoped.search("durable", feature=FEATURE)["items"] == []
    assert scoped.search("revised", feature=FEATURE)["items"] == []
    scoped.rebuild(feature=FEATURE)

    permits = 0

    def revoke_during_read(ref):
        nonlocal permits
        if ref.artifact.kind == "spec":
            permits += 1
        return permits < 3

    reader = ArtifactReader(root, scope, "internal", authorize=revoke_during_read)
    assert (
        KnowledgeIndex(root, store, reader=reader).search("revised", feature=FEATURE)["items"] == []
    )
    assert permits >= 3


def test_cli_search_is_refs_only_and_excludes_sensitive_text_and_fts_syntax(tmp_path):
    root = project(tmp_path / "project", "Ordinary ledger keeps local balances.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    (root / FEATURE / "plan.md").write_text("# confidential orchid\napi_key: syntheticsecret\n")
    runner = CliRunner()
    common = ["--root", str(root), "--store", str(store), "--feature", FEATURE]
    configured = runner.invoke(app, ["knowledge", "index", *common])
    assert configured.exit_code == 0, configured.output
    found = runner.invoke(app, ["knowledge", "search", "LOCAL balances", *common])
    assert found.exit_code == 0, found.output
    assert json.loads(found.stdout)["items"][0]["path"] == f"{FEATURE}/spec.md"
    assert "keeps local balances" not in found.stdout and "snippet" not in found.stdout
    for query in ("orchid", "syntheticsecret"):
        absent = runner.invoke(app, ["knowledge", "search", query, *common])
        assert json.loads(absent.stdout)["status"] == "unknown"
    for query in ("ledger OR orchard", 'NEAR("ledger" "orchid")', "ledger*", "terms:ledger"):
        invalid = runner.invoke(app, ["knowledge", "search", query, *common])
        assert invalid.exit_code == 2, invalid.output
    (cache,) = store.glob("*.sqlite3")
    assert all(
        term not in cache.read_bytes() for term in (b"orchid", b"syntheticsecret", b"balances")
    )


def test_changed_provider_selection_drops_observed_hits(tmp_path):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    alternative = "specs/002-other"
    (root / alternative).mkdir()
    (root / alternative / "spec.md").write_text("- **FR-002-001** Review a separate feature.\n")
    marker = root / ".specify/feature.json"
    marker.write_text(json.dumps({"feature_directory": FEATURE}))
    KnowledgeIndex(root, store).rebuild()
    _, scope, _ = registered_owner_scope(root)

    def move_selection(ref):
        if ref.artifact.kind == "spec":
            marker.write_text(json.dumps({"feature_directory": alternative}))
        return True

    reader = ArtifactReader(root, scope, "internal", authorize=move_selection)
    assert KnowledgeIndex(root, store, reader=reader).search("durable")["items"] == []
    assert (root / FEATURE / "spec.md").is_file()


def test_rebuild_reuses_valid_exact_generation_and_preserves_a_user_collision(tmp_path):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    index = KnowledgeIndex(root, store)
    expected = index.rebuild(feature=FEATURE)
    (cache,) = store.glob("*.sqlite3")
    before = cache.read_bytes()
    inode = cache.stat().st_ino
    assert index.rebuild(feature=FEATURE) == expected
    assert cache.read_bytes() == before and cache.stat().st_ino == inode

    unowned = b"Private notes from the owner\n"
    cache.write_bytes(unowned)
    with pytest.raises(ProvenanceError, match="conflict"):
        index.rebuild(feature=FEATURE)
    assert cache.read_bytes() == unowned and cache.stat().st_ino == inode


def test_owner_file_created_during_staging_is_never_replaced(tmp_path, monkeypatch):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    index = KnowledgeIndex(root, store)
    index.rebuild(feature=FEATURE)
    (target,) = store.glob("*.sqlite3")
    target.unlink()
    fsync = os.fsync
    unowned = b"Owner file appeared while the cache was staged\n"

    def create_before_publish(fd):
        if stat.S_ISREG(os.fstat(fd).st_mode) and not target.exists():
            target.touch(mode=0o600, exist_ok=False)
            target.write_bytes(unowned)
        fsync(fd)

    monkeypatch.setattr(os, "fsync", create_before_publish)
    with pytest.raises(ProvenanceError, match="conflict"):
        index.rebuild(feature=FEATURE)
    assert target.read_bytes() == unowned
    assert list(store.iterdir()) == [target]


@pytest.mark.parametrize("change", ["access", "digest"])
def test_stale_rebuild_is_not_published_if_source_changes_during_staging(
    tmp_path, monkeypatch, change
):
    root = project(tmp_path / "project", "Inspect the durable ledger.")
    store = tmp_path / "private"
    store.mkdir(mode=0o700)
    _, scope, _ = registered_owner_scope(root)
    allowed = True
    index = KnowledgeIndex(
        root, store, reader=ArtifactReader(root, scope, "internal", authorize=lambda _: allowed)
    )
    fsync = os.fsync

    def change_before_publish(fd):
        nonlocal allowed
        if stat.S_ISREG(os.fstat(fd).st_mode):
            if change == "access":
                allowed = False
            else:
                (root / FEATURE / "spec.md").write_text("- **FR-001-001** A changed ledger.\n")
        fsync(fd)

    monkeypatch.setattr(os, "fsync", change_before_publish)
    with pytest.raises(ProvenanceError, match="context or access changed"):
        index.rebuild(feature=FEATURE)
    assert list(store.iterdir()) == []
