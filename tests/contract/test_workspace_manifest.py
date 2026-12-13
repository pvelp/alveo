import json
from pathlib import Path

import pytest

from alveo.config import ManifestError

PORTABLE = """\
schema_version: 1
workspace_id: design
policy_revision: policy-v1
roots:
  notes: vault
  research: knowledge
  api: repository
  ui: repository
projects:
  product:
    kind: hybrid
    repositories: [api, ui]
    sources: [notes, research]
  marketing:
    kind: business
    sources: [notes]
  library:
    kind: software
    repositories: [api]
"""


def test_portable_yaml_and_json_support_shared_roots_and_repository_free_projects(
    tmp_path: Path,
) -> None:
    from alveo.config.workspace import load_workspace_manifest

    path = tmp_path / "workspace.yaml"
    path.write_text(PORTABLE, encoding="utf-8")
    manifest = load_workspace_manifest(path)

    assert manifest.workspace_id == "design"
    assert manifest.policy_revision == "policy-v1"
    assert manifest.projects["marketing"].repositories == ()
    assert manifest.projects["library"].sources == ()
    assert manifest.projects["product"].repositories == ("api", "ui")
    assert manifest.projects["product"].sources == ("notes", "research")
    exported = tmp_path / "elsewhere" / "portable.json"
    exported.parent.mkdir()
    exported.write_text(manifest.model_dump_json(), encoding="utf-8")
    assert load_workspace_manifest(exported) == manifest


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("schema_version: 1", "schema_version: true"),
        ("policy_revision: policy-v1", "policy_revision: ../private"),
        ("workspace_id: design", "workspace_id: /Volumes/private"),
        ("  notes: vault", "  /local/path: vault"),
        ("  notes: vault", "  notes: /local/path"),
        ("  product:", "  /local/path:"),
        ("kind: hybrid", "kind: research"),
        ("repositories: [api, ui]", "repositories: [api, missing]"),
        ("repositories: [api, ui]", "repositories: [api, api]"),
        ("repositories: [api, ui]", "repositories: [api, notes]"),
        ("sources: [notes, research]", "sources: [api]"),
        ("sources: [notes, research]", "sources: [missing]"),
        ("sources: [notes, research]", "sources: [notes, notes]"),
        ("  notes: vault", "  notes: vault\n  notes: knowledge"),
        ("kind: hybrid", "kind: hybrid\n    raw-instruction: PRIVATE-MARKER"),
        ("kind: hybrid", "kind: hybrid\n    grants: [publish]"),
        ("workspace_id: design", "workspace_id: design\nlocal_path: /PRIVATE-MARKER"),
    ],
)
def test_rejects_nonportable_or_ambiguous_workspace_input(
    tmp_path: Path, before: str, after: str
) -> None:
    from alveo.config.workspace import load_workspace_manifest

    path = tmp_path / "PRIVATE-MARKER.yaml"
    path.write_text(PORTABLE.replace(before, after), encoding="utf-8")
    with pytest.raises(ManifestError) as error:
        load_workspace_manifest(path)
    assert "PRIVATE-MARKER" not in str(error.value)


@pytest.mark.parametrize(
    ("field", "size"), [("roots", 0), ("roots", 65), ("projects", 0), ("projects", 65)]
)
def test_scope_and_project_counts_are_bounded(tmp_path: Path, field: str, size: int) -> None:
    from alveo.config.workspace import load_workspace_manifest

    path = tmp_path / "workspace.json"
    data = {
        "schema_version": 1,
        "workspace_id": "workspace",
        "policy_revision": "policy-v1",
        "roots": {"notes": "vault"},
        "projects": {"marketing": {"kind": "business"}},
    }
    value = "knowledge" if field == "roots" else {"kind": "business"}
    data[field] = {f"item-{i}": value for i in range(size)}
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ManifestError):
        load_workspace_manifest(path)


def test_generated_schema_constrains_logical_id_keys_and_unique_references() -> None:
    from alveo.config.workspace import WorkspaceManifest

    schema = WorkspaceManifest.model_json_schema()
    for field in ("roots", "projects"):
        collection = schema["properties"][field]
        assert collection["additionalProperties"] is False
        assert schema["properties"]["workspace_id"]["pattern"] in collection["patternProperties"]
    project_fields = schema["$defs"]["WorkspaceProject"]["properties"]
    assert project_fields["sources"]["uniqueItems"]
    assert project_fields["repositories"]["uniqueItems"]


def test_workspace_requires_a_knowledge_root_even_if_projects_only_reference_repos(
    tmp_path: Path,
) -> None:
    from alveo.config.workspace import load_workspace_manifest

    path = tmp_path / "workspace.json"
    document = {
        "schema_version": 1,
        "workspace_id": "studio",
        "policy_revision": "policy-v1",
        "roots": {"app": "repository"},
        "projects": {"product": {"kind": "software", "repositories": ["app"]}},
    }
    path.write_text(json.dumps(document))
    with pytest.raises(ManifestError):
        load_workspace_manifest(path)
    for kind in ("knowledge", "vault"):
        document["roots"]["notes"] = kind
        path.write_text(json.dumps(document))
        assert load_workspace_manifest(path).projects["product"].sources == ()


def test_portable_schema_requires_a_non_repository_root() -> None:
    from alveo.config.workspace import WorkspaceManifest

    roots = WorkspaceManifest.model_json_schema()["properties"]["roots"]
    assert roots["not"] == {"additionalProperties": {"const": "repository"}}


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("schema_version: 1", "PRIVATE-MARKER: 1"),
        ("  product:", "  /PRIVATE-MARKER:"),
        ("kind: hybrid", "kind: PRIVATE-MARKER"),
        ("  notes: vault", "  notes: [PRIVATE-MARKER"),
        ("  notes: vault", "  PRIVATE-MARKER: vault\n  PRIVATE-MARKER: repository"),
    ],
)
def test_diagnostics_do_not_repeat_untrusted_keys_values_or_yaml_errors(
    tmp_path: Path, before: str, after: str
) -> None:
    from alveo.config.workspace import load_workspace_manifest

    path = tmp_path / "PRIVATE-MARKER.yaml"
    path.write_text(PORTABLE.replace(before, after))
    with pytest.raises(ManifestError) as error:
        load_workspace_manifest(path)
    assert "PRIVATE-MARKER" not in str(error.value)
