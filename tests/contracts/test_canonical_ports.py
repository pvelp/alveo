import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.context.project import project_references
from alveo.domain.canonical import (
    ArtifactRef,
    BacklogOwnership,
    CanonicalArtifactRef,
    CanonicalManifest,
    CanonicalScope,
    ProviderCapabilities,
)
from alveo.domain.roles import ProjectScope
from alveo.providers.specs.speckit import ArtifactRef as SpecKitArtifactRef


def scope(root: Path, tenant: str = "local") -> CanonicalScope:
    return CanonicalScope(project=ProjectScope(project="demo", tenant=tenant), root=str(root))


def test_version_and_scope_require_exact_root_tenant_and_project(tmp_path: Path) -> None:
    expected = scope(tmp_path)
    report = ProviderCapabilities(
        provider="spec-kit", sdd=True, execution="unverified", operations=("project-context",)
    )
    manifest = CanonicalManifest(
        scope=expected,
        provider=report,
        artifacts=(ArtifactRef("spec", "specs/001/spec.md", "a" * 64),),
    )
    assert CanonicalManifest.model_validate_json(manifest.model_dump_json()) == manifest
    assert SpecKitArtifactRef is ArtifactRef
    for wrong in (
        scope(tmp_path / "other"),
        scope(tmp_path, "other"),
        CanonicalScope(project=ProjectScope(tenant="local", project="another"), root=str(tmp_path)),
    ):
        with pytest.raises(ValueError, match="scope"):
            manifest.require_scope(wrong)
    raw = manifest.model_dump(mode="json")
    for version in (True, 2, "1"):
        with pytest.raises(ValidationError, match="version"):
            CanonicalManifest.model_validate_json(json.dumps(raw | {"schema_version": version}))
    with pytest.raises(ValueError, match="relative"):
        ArtifactRef("spec", "specs/../outside.md", "a" * 64)
    with pytest.raises(ValueError, match="digest"):
        ArtifactRef("spec", "specs/001/spec.md", "invalid")


def test_field_owner_is_complete_unique_and_bound_to_scope(tmp_path: Path) -> None:
    base = BacklogOwnership.markdown(scope(tmp_path), "docs/project/backlog.md")
    assert BacklogOwnership.model_validate_json(base.model_dump_json()) == base
    assert [entry.field for entry in base.fields] == [
        "priority",
        "status",
        "references",
        "dependencies",
    ]
    assert all(
        entry.owner.kind == "markdown" and not entry.owner.writes_enabled for entry in base.fields
    )
    raw = base.model_dump(mode="json")
    fields = raw["fields"]
    fields[0] = {"field": "priority", "owner": {"kind": "jira", "project_key": "AF"}}
    fields[1] = {"field": "status", "owner": {"kind": "gitlab", "project_key": "teams/af"}}
    mixed = BacklogOwnership.model_validate_json(json.dumps(raw))
    assert [row.owner.kind for row in mixed.fields] == ["jira", "gitlab", "markdown", "markdown"]
    for invalid in (fields[:-1], [*fields, fields[0]]):
        with pytest.raises(ValidationError):
            BacklogOwnership.model_validate_json(json.dumps(raw | {"fields": invalid}))
    report = ProviderCapabilities(provider="spec-kit", sdd=True, execution="unverified")
    with pytest.raises(ValidationError, match="scope"):
        CanonicalManifest(scope=scope(tmp_path, "other"), provider=report, backlog=mixed)
    artifact = ArtifactRef("spec", "specs/001/spec.md", "a" * 64)
    with pytest.raises(ValidationError, match="authority"):
        CanonicalManifest(scope=scope(tmp_path), provider=report, artifacts=(artifact, artifact))


def test_registered_reference_view_uses_the_same_domain_contract(tmp_path: Path) -> None:
    constitution = tmp_path / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Rules\n")
    backlog = tmp_path / "backlog.md"
    backlog.write_text("# Pending work\n")
    bootstrap = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "demo", "kind": "software", "roots": ["."]},
            "specification": {"canonical_links": {"backlog": "backlog.md"}},
        }
    )
    plan = compile_plan(bootstrap, tmp_path)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    output = project_references(tmp_path)
    result = CliRunner().invoke(app, ["project", "references", "--root", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["canonical_contract"] == output["canonical_contract"]
    parsed = CanonicalManifest.model_validate_json(json.dumps(output["canonical_contract"]))
    parsed.require_scope(scope(tmp_path))
    assert parsed.provider.provider == output["provider"] == "spec-kit"
    assert parsed.artifacts[0].to_dict() == output["provider_context"]["artifacts"][0]
    assert parsed.backlog is not None
    assert all(
        item.owner.path == output["links"]["backlog"]["path"] for item in parsed.backlog.fields
    )


def test_historical_and_current_provider_authority_round_trip(tmp_path: Path) -> None:
    current = tmp_path / "openspec/specs/identity/spec.md"
    current.parent.mkdir(parents=True)
    current.write_text("# Current requirements\n")
    archived = tmp_path / "openspec/changes/archive/2026-03-15-change"
    archived.mkdir(parents=True)
    (archived / "proposal.md").write_text("# Historical proposal\n")
    bootstrap = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "demo", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(bootstrap, tmp_path)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    raw = project_references(tmp_path, "archive/2026-03-15-change")["canonical_contract"]
    parsed = CanonicalManifest.model_validate_json(json.dumps(raw))
    by_kind = {ref.kind: ref for ref in parsed.artifacts}
    assert (
        isinstance(by_kind["spec"], CanonicalArtifactRef) and by_kind["spec"].authority == "current"
    )
    assert isinstance(by_kind["proposal"], CanonicalArtifactRef)
    assert by_kind["proposal"].authority == "historical"
    raw["artifacts"][0]["authority"] = "shadow"
    with pytest.raises(ValidationError, match="authority"):
        CanonicalManifest.model_validate_json(json.dumps(raw))
