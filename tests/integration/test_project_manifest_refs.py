import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest


def put(root: Path, relative: str, data: bytes = b"# Existing document\n") -> Path:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def attach(root: Path, provider: str = "auto", **links: str) -> None:
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "example", "kind": "software", "roots": ["."]},
            "specification": {"provider": provider, "canonical_links": links},
        }
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))


def test_manifest_refs_are_canonical_and_resolve_again_after_restart(tmp_path: Path) -> None:
    custom = "requirements/custom release"
    put(tmp_path, ".specify/memory/constitution.md")
    put(tmp_path, ".specify/feature.json", json.dumps({"feature_directory": custom}).encode())
    put(tmp_path, f"{custom}/spec.md")
    backlog = put(tmp_path, "internal/approved.md", b"# Canonical backlog\r\n")
    put(tmp_path, "docs/project/backlog.md", b"# Separate existing document\n")
    adrs = put(tmp_path, "docs/project/adr.md")
    attach(tmp_path, backlog="internal/approved.md")

    args = ["project", "references", "--root", str(tmp_path)]
    first = CliRunner().invoke(app, args)
    assert first.exit_code == 0, first.output
    links = json.loads(first.stdout)
    assert links["feature"] == custom
    assert links["features"] == [custom]
    assert links["links"]["backlog"]["path"] == "internal/approved.md"
    assert links["links"]["backlog"]["sha256"] == hashlib.sha256(backlog.read_bytes()).hexdigest()
    assert links["links"]["adrs"]["path"] == "docs/project/adr.md"
    assert links["links"]["constitution"]["path"] == ".specify/memory/constitution.md"
    assert links["links"]["release_records"]["state"] == "missing"
    assert CliRunner().invoke(app, args).stdout == first.stdout
    adrs.write_bytes(b"# Revised ADR\n")
    updated = json.loads(CliRunner().invoke(app, args).stdout)
    assert updated["links"]["adrs"]["sha256"] != links["links"]["adrs"]["sha256"]
    assert updated["links"]["backlog"] == links["links"]["backlog"]
    assert not (tmp_path / "specs/_project").exists()


def test_manifest_refs_refuse_provider_override_and_unsafe_link(tmp_path: Path) -> None:
    put(tmp_path, ".specify/memory/constitution.md")
    put(tmp_path, "internal/constitution.md")
    with pytest.raises(ValueError, match="Spec Kit constitution"):
        attach(tmp_path, constitution="internal/constitution.md")
    assert not (tmp_path / ".alveo").exists()

    other = tmp_path / "other"
    other.mkdir()
    attach(other, architecture="design.md")
    (other / "design.md").symlink_to(tmp_path / "internal/constitution.md")
    result = CliRunner().invoke(app, ["project", "references", "--root", str(other)])
    assert result.exit_code == 2
    assert "Cannot safely read" in result.output


@pytest.mark.parametrize("provider", ["openspec", "cc-sdd", "native"])
def test_greenfield_provider_still_resolves_approved_local_refs(
    tmp_path: Path, provider: str
) -> None:
    put(tmp_path, "internal/decisions.md")
    attach(tmp_path, provider, adrs="internal/decisions.md")
    result = CliRunner().invoke(app, ["project", "references", "--root", str(tmp_path)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["provider"] == provider
    assert report["provider_context"] is None
    assert report["links"]["adrs"]["state"] == "current"


def test_unselected_numbered_features_are_listed_without_selecting_one(tmp_path: Path) -> None:
    put(tmp_path, ".specify/memory/constitution.md")
    put(tmp_path, "specs/001-verified/spec.md")
    put(tmp_path, "specs/_project/spec.md")
    put(tmp_path, "specs/002-incomplete/note.md")
    attach(tmp_path)
    result = CliRunner().invoke(app, ["project", "references", "--root", str(tmp_path)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["feature"] is None
    assert report["features"] == ["specs/001-verified"]


def test_unreadable_canonical_path_refused_before_registration(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="project-relative project link"):
        attach(tmp_path, architecture=".git/config")
    assert not (tmp_path / ".alveo").exists()
