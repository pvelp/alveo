import json
from pathlib import Path

import pytest

from alveo.config import ManifestError
from alveo.config.workspace import WorkspaceManifest, load_workspace_manifest


def declaration() -> dict:
    return {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "organization": "example",
        "departments": ["engineering", "marketing"],
        "roots": {"app": "repository", "notes": "vault", "research": "knowledge"},
        "projects": {
            "product": {
                "kind": "hybrid",
                "repositories": ["app"],
                "sources": ["notes"],
                "department": "marketing",
                "canonical_sources": {
                    "vision": {"root": "notes", "path": "Продукт/Наше видение.md"},
                    "business-backlog": {"root": "app", "path": "docs/business.markdown"},
                },
            },
            "marketing": {"kind": "business", "sources": ["research"]},
        },
    }


def test_organization_departments_and_sources_round_trip_without_physical_paths(tmp_path: Path):
    document = tmp_path / "workspace.json"
    document.write_text(json.dumps(declaration()))
    manifest = load_workspace_manifest(document)
    project = manifest.projects["product"]
    assert manifest.organization == "example"
    assert manifest.departments == ("engineering", "marketing")
    assert project.department == "marketing"
    assert project.canonical_sources["vision"].root == "notes"
    assert project.canonical_sources["business-backlog"].path == "docs/business.markdown"
    assert WorkspaceManifest.model_validate_json(manifest.model_dump_json()) == manifest


@pytest.mark.parametrize("explicit_defaults", [False, True])
def test_original_manifest_wire_bytes_survive_optional_fields(explicit_defaults: bool):
    legacy = {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "local-v1",
        "roots": {"notes": "knowledge"},
        "projects": {"work": {"kind": "business", "repositories": [], "sources": ["notes"]}},
    }
    expected = json.dumps(legacy, ensure_ascii=False, sort_keys=True, indent=2)
    if explicit_defaults:
        legacy.update(organization=None, departments=[])
        legacy["projects"]["work"].update(department=None, canonical_sources={})
    manifest = WorkspaceManifest.model_validate(legacy)
    assert (
        json.dumps(manifest.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, indent=2)
        == expected
    )


@pytest.mark.parametrize(
    "change", ["no-org", "orphan-department", "duplicate", "other-root", "engineering"]
)
def test_scoped_references_reject_undeclared_ownership(tmp_path: Path, change: str):
    data = declaration()
    project = data["projects"]["product"]
    if change == "no-org":
        del data["organization"]
    elif change == "orphan-department":
        project["department"] = "other"
    elif change == "duplicate":
        data["departments"] = ["marketing", "marketing"]
    elif change == "other-root":
        project["canonical_sources"]["vision"]["root"] = "research"
    else:
        project["canonical_sources"]["requirements"] = project["canonical_sources"]["vision"]
    document = tmp_path / "workspace.json"
    document.write_text(json.dumps(data))
    with pytest.raises(ManifestError):
        load_workspace_manifest(document)


@pytest.mark.parametrize(
    "path",
    [
        "/workspace/product.md",
        "../outside.md",
        "doc/../plan.md",
        ".git/info.md",
        "specs/001-private/spec.md",
        "OpenSpec/changes/product.md",
        ".kiro/steering/rules.md",
        ".specify/memory/constitution.md",
        "aidlc-docs/plans/notes.md",
        "docs/.private.md",
        "C:/users/plan.md",
        "docs\\plan.md",
        "docs//plan.md",
        "docs/./plan.md",
        "https://example.invalid/roadmap.md",
        "README.md:extra",
        "~/plan.md",
        "work\tplan.md",
        "docs/con.md",
        "notes /plan.md",
        "plans. /plan.md",
        "todo?.md",
        "plain.txt",
    ],
)
def test_business_sources_require_visible_portable_markdown_paths(tmp_path: Path, path: str):
    data = declaration()
    data["projects"]["product"]["canonical_sources"]["vision"]["path"] = path
    document = tmp_path / "workspace.json"
    document.write_text(json.dumps(data))
    with pytest.raises(ManifestError):
        load_workspace_manifest(document)
