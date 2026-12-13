"""Provider handoff changes only ALVEO's registration. No source body is exported."""

import hashlib
import json

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan, registered_manifest
from alveo.config import BootstrapManifest
from alveo.context.project import project_references

SOURCE = "specs/001-work"
TARGET = ".alveo/specification.json"
REG = ".alveo/project.json"


@pytest.fixture
def project(tmp_path):
    from alveo.bootstrap import provider_migration as migration

    docs = {
        ".specify/memory/constitution.md": "# Approved",
        "docs/project/index.md": "# Product",
        "docs/project/backlog.md": "[Work](../../specs/001-work/spec.md)",
        f"{SOURCE}/spec.md": "- **FR-001-001** User requirement",
        f"{SOURCE}/plan.md": "# Plan",
        f"{SOURCE}/tasks.md": "- [X] T001 [P] [US1] Done\r\n- [ ] T002 Pending\r\n",
    }
    for path, text in docs.items():
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(text.encode())
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "specification": {"provider": "spec-kit"},
        }
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    native = {
        "schema_version": 1,
        "project": {
            "constitution": ".specify/memory/constitution.md",
            "overview": "docs/project/index.md",
            "backlog": "docs/project/backlog.md",
        },
        "features": {"work": {kind: f"{SOURCE}/{kind}.md" for kind in ("spec", "plan", "tasks")}},
    }
    (tmp_path / TARGET).write_text(json.dumps(native))
    return migration, docs


def test_only_separate_approval_after_verified_backup_commits_and_rolls_back(project, tmp_path):
    migration, docs = project
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    plan = migration.preview(tmp_path)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    (feature,) = plan.features
    assert (feature.source, feature.target) == (SOURCE, "work")
    assert feature.requirements == ("FR-001-001",)
    assert feature.tasks == (("T001", True), ("T002", False))
    with pytest.raises(ValueError):
        migration.backup(plan, "0" * 64)
    with pytest.raises(ValueError):
        migration.apply(plan, plan.approval)
    migration.backup(plan, plan.digest)
    assert migration.load(tmp_path, plan.digest) == plan
    assert registered_manifest(tmp_path)[1] == "spec-kit"
    with pytest.raises(ValueError):
        migration.apply(plan, plan.digest)
    assert migration.apply(plan, plan.approval)
    assert not migration.apply(plan, plan.approval)
    view = project_references(tmp_path, "work")
    assert view["provider"] == "native"
    assert view["links"]["backlog"]["path"] == "docs/project/backlog.md"
    assert all((tmp_path / path).read_bytes() == text.encode() for path, text in docs.items())
    rollback = migration.rollback_digest(plan)
    with pytest.raises(ValueError):
        migration.rollback(plan, plan.approval)
    migration.rollback(plan, rollback)
    assert (tmp_path / REG).read_bytes() == before[tmp_path / REG]
    assert registered_manifest(tmp_path)[1] == "spec-kit"


@pytest.mark.parametrize("case", ["drop", "path", "backlog", "extra", "duplicate"])
def test_mapping_rejects_lossy_or_ambiguous_handoffs(project, tmp_path, case):
    migration, _ = project
    data = json.loads((tmp_path / TARGET).read_bytes())
    if case == "drop":
        data["features"]["work"].pop("tasks")
    if case == "path":
        (tmp_path / "other.md").write_bytes((tmp_path / SOURCE / "spec.md").read_bytes())
        data["features"]["work"]["spec"] = "other.md"
    if case == "backlog":
        data["project"].pop("backlog")
    if case == "extra":
        other = tmp_path / "specs/002-extra"
        other.mkdir()
        (other / "spec.md").write_text("extra")
    if case == "duplicate":
        (tmp_path / SOURCE / "tasks.md").write_text("- [ ] T001 Pending\n- [ ] T001 Duplicate")
    (tmp_path / TARGET).write_text(json.dumps(data))
    with pytest.raises(ValueError):
        migration.preview(tmp_path)
    assert registered_manifest(tmp_path)[1] == "spec-kit"


@pytest.mark.parametrize("case", ["backup", "source", "native", "registration"])
def test_stale_inputs_and_corrupt_backup_preserve_source(project, tmp_path, case):
    migration, _ = project
    plan = migration.preview(tmp_path)
    migration.backup(plan, plan.digest)
    if case == "registration":
        (tmp_path / REG).write_bytes((tmp_path / REG).read_bytes())
    else:
        path = {
            "backup": f".alveo/{plan.archive}",
            "source": f"{SOURCE}/tasks.md",
            "native": TARGET,
        }[case]
        with (tmp_path / path).open("ab") as stream:
            stream.write(b"  ")
    with pytest.raises(ValueError):
        migration.apply(plan, plan.approval)
    assert registered_manifest(tmp_path)[1] == "spec-kit"


@pytest.mark.parametrize("after", [False, True])
def test_failure_at_publication_is_recoverable_after_restart(project, tmp_path, monkeypatch, after):
    migration, _ = project
    plan = migration.preview(tmp_path)
    migration.backup(plan, plan.digest)
    publish = migration.os.replace

    def interrupt(*args, **kwargs):
        if after:
            publish(*args, **kwargs)
        raise OSError("interruption")

    with monkeypatch.context() as patch:
        patch.setattr(migration.os, "replace", interrupt)
        with pytest.raises(OSError):
            migration.apply(plan, plan.approval)
    recovered = migration.load(tmp_path, plan.digest)
    assert registered_manifest(tmp_path)[1] == ("native" if after else "spec-kit")
    assert migration.apply(recovered, recovered.approval) is not after
    migration.rollback(recovered, migration.rollback_digest(recovered))
    assert hashlib.sha256((tmp_path / REG).read_bytes()).hexdigest() == plan.before


def test_unresolved_declared_backlog_link_cannot_be_dropped(tmp_path):
    from alveo.bootstrap import provider_migration as migration

    canon = tmp_path / ".specify/memory/constitution.md"
    canon.parent.mkdir(parents=True)
    canon.write_text("Rules")
    feature = tmp_path / SOURCE
    feature.mkdir(parents=True)
    (feature / "spec.md").write_text("Intent")
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "delivery", "kind": "software", "roots": ["."]},
            "specification": {"provider": "spec-kit", "canonical_links": {"backlog": "custom.md"}},
        }
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    (tmp_path / TARGET).write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": {"constitution": ".specify/memory/constitution.md"},
                "features": {"work": {"spec": f"{SOURCE}/spec.md"}},
            }
        )
    )
    with pytest.raises(ValueError, match="links"):
        migration.preview(tmp_path)


def test_interrupted_backup_restarts_before_authority_changes(project, tmp_path, monkeypatch):
    migration, _ = project
    plan = migration.preview(tmp_path)
    publish = migration._publish_registration

    def interrupt(*args, **kwargs):
        if kwargs["name"].endswith(".plan.json"):
            raise OSError("interruption")
        return publish(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(migration, "_publish_registration", interrupt)
        with pytest.raises(OSError):
            migration.backup(plan, plan.digest)
    assert registered_manifest(tmp_path)[1] == "spec-kit"
    assert migration.preview(tmp_path) == plan
    migration.backup(plan, plan.digest)
    assert migration.apply(plan, plan.approval)
    (tmp_path / SOURCE / "tasks.md").write_text("owner edits")
    with pytest.raises(ValueError, match="integrity"):
        migration.apply(plan, plan.approval)
    migration.rollback(plan, migration.rollback_digest(plan))
    assert (tmp_path / SOURCE / "tasks.md").read_text() == "owner edits"
