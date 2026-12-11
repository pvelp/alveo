import hashlib
import json
import os
from pathlib import Path

import pytest

from alveo.providers.specs import AlternateProviderError, read_alternate_context


def put(root: Path, relative: str, data: str | bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def put_json(root: Path, relative: str, data: object) -> Path:
    return put(root, relative, json.dumps(data))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return tmp_path.resolve()


def test_openspec_distinguishes_current_delta_and_archive(project: Path) -> None:
    current = "openspec/specs/identity/session/spec.md"
    change_path = "openspec/changes/extend-session"
    archived_path = "openspec/changes/archive/2026-03-15-extend-session"
    put(project, "openspec/config.yaml", "schema: spec-driven\n")
    data = b"# Session\r\n\r\n## Requirements\r\n"
    put(project, current, data)
    put(project, "openspec/specs/build/spec.md", "# Build\n")
    put(project, f"{change_path}/.openspec.yaml", "schema: spec-driven\n")
    put(project, f"{change_path}/proposal.md", "# Proposal\n")
    put(project, f"{change_path}/design.md", "# Design\n")
    put(project, f"{change_path}/tasks.md", "- [ ] 1.1 Review retention\n")
    put(
        project,
        f"{change_path}/specs/identity/session/spec.md",
        "## MODIFIED Requirements\n\n### Requirement: Retention\n",
    )
    put(project, f"{archived_path}/proposal.md", "# Old proposal\n")
    put_json(
        project,
        "package-lock.json",
        {
            "lockfileVersion": 3,
            "packages": {"node_modules/@fission-ai/openspec": {"version": "2.3.0"}},
        },
    )
    initial = {
        path.relative_to(project): path.read_bytes()
        for path in project.rglob("*")
        if path.is_file()
    }

    result = read_alternate_context(project, "openspec", "extend-session")
    assert result.feature == change_path
    assert result.version == "2.3.0"
    assert result.version_source == "package-lock.json"
    assert result.to_dict()["version_basis"] == "npm-lock"
    assert result.reference_pin is not None and result.reference_pin.license == "MIT"
    refs = {item.path: item for item in result.artifacts}
    assert refs[current].authority == "current"
    assert refs[current].sha256 == hashlib.sha256(data).hexdigest()
    assert refs["openspec/specs/build/spec.md"].authority == "current"
    delta = refs[f"{change_path}/specs/identity/session/spec.md"]
    assert (delta.kind, delta.authority) == ("delta-spec", "change")
    assert f"{archived_path}/proposal.md" not in refs
    assert {item.state for item in result.catalog} >= {"current", "active", "archived"}

    archived = read_alternate_context(project, "openspec", "archive/2026-03-15-extend-session")
    assert archived.feature == archived_path
    assert next(item for item in archived.artifacts if item.kind == "proposal").authority == (
        "historical"
    )
    assert {
        path.relative_to(project): path.read_bytes()
        for path in project.rglob("*")
        if path.is_file()
    } == initial


def test_openspec_custom_schema_and_external_stores_fail_honestly(project: Path) -> None:
    put(project, "openspec/config.yaml", "schema: spec-driven\nreferences:\n  - id: shared\n")
    put(project, "openspec/schemas/spec-driven/schema.yaml", "name: spec-driven\n")
    put(project, "openspec/changes/custom/.openspec.yaml", "schema: spec-driven\n")
    put(project, "openspec/changes/custom/tasks.md", "- [x] A custom checklist\n")
    result = read_alternate_context(project, "openspec", "custom")
    assert "read-feature" not in result.capabilities.operations
    assert any("schema" in reason for reason in result.limitations)
    assert any("stores" in reason for reason in result.limitations)
    assert not any(item.kind == "tasks" for item in result.artifacts)
    assert result.version is None
    assert result.reference_pin is not None and result.reference_pin.version == "2.3.0"


def test_openspec_stage_file_is_observed_without_executor_claim(project: Path) -> None:
    put(project, "openspec/config.yaml", "schema: spec-driven\n")
    installed = ".agents/skills/openspec-propose/SKILL.md"
    put(project, installed, "---\nname: openspec-propose\ndescription: Propose a change.\n---\n")
    result = read_alternate_context(project, "openspec")
    assert result.capabilities.execution == "unsupported"
    propose = next(item for item in result.capabilities.native_surfaces if item.stage == "propose")
    assert propose.path == installed
    assert propose.invocation == "$openspec-propose"


def test_unsafe_optional_tooling_cannot_override_available_canon(project: Path) -> None:
    put(project, "openspec/specs/identity/spec.md", "# Identity\n")
    shared = project / "shared-agent-dir"
    shared.mkdir()
    (project / ".claude").symlink_to(shared, target_is_directory=True)
    put(project, "package-lock.json", "{incomplete lock")
    result = read_alternate_context(project, "openspec")
    assert result.version is None
    assert any(item.authority == "current" for item in result.artifacts)
    assert any("npm lock" in text for text in result.limitations)
    assert any("skill files" in text for text in result.limitations)


def test_npm_tag_is_not_version_evidence(project: Path) -> None:
    put(project, "openspec/specs/identity/spec.md", "# Identity\n")
    put_json(
        project,
        "package-lock.json",
        {"packages": {"node_modules/@fission-ai/openspec": {"version": "latest"}}},
    )
    result = read_alternate_context(project, "openspec")
    assert result.version is None
    assert any("unsupported version record" in text for text in result.limitations)
    assert result.reference_pin is not None and result.reference_pin.version == "2.3.0"


def cc_metadata(name: str = "invoices") -> dict[str, object]:
    return {
        "feature_name": name,
        "created_at": "2026-10-01T10:00:00Z",
        "updated_at": "2026-10-01T11:00:00Z",
        "language": "en",
        "phase": "requirements-generated",
        "approvals": {
            "requirements": {"generated": True, "approved": False},
            "design": {"generated": False, "approved": False},
            "tasks": {"generated": False, "approved": False},
        },
        "ready_for_implementation": False,
    }


def test_cc_sdd_custom_root_reads_steering_approvals_and_partial_feature(project: Path) -> None:
    root = "delivery/kiro"
    selected = f"{root}/specs/invoices"
    put_json(project, f"{selected}/spec.json", cc_metadata())
    put(project, f"{root}/steering/product.md", "# Product\n")
    put(project, f"{selected}/requirements.md", "# Requirements\n")
    put(project, f"{root}/specs/idea/brief.md", "# Early idea\n")
    put(project, ".kiro/steering/technology.md", "# Different Kiro root\n")
    result = read_alternate_context(project, "cc-sdd", "invoices", provider_root=root)

    assert result.feature == selected and result.provider_root == root
    assert result.version is None
    assert result.reference_pin is not None and result.reference_pin.version == "3.1.0"
    assert result.details["phase"] == "requirements-generated"
    assert result.details["approvals"] == cc_metadata()["approvals"]
    assert result.details["ready_for_implementation"] is False
    assert result.capabilities.execution == "unsupported"
    assert {item.path for item in result.artifacts if item.kind == "steering"} == {
        f"{root}/steering/product.md"
    }
    assert set(result.missing_artifacts) == {f"{selected}/design.md", f"{selected}/tasks.md"}
    assert next(item for item in result.catalog if item.id == "idea").state == "draft"


@pytest.mark.parametrize(
    "change",
    [{"feature_name": "different"}, {"approvals": {"requirements": {"approved": "yes"}}}],
)
def test_cc_sdd_does_not_infer_authority_from_inconsistent_metadata(
    project: Path, change: dict[str, object]
) -> None:
    put_json(project, ".kiro/specs/invoices/spec.json", cc_metadata() | change)
    with pytest.raises(AlternateProviderError, match="spec.json"):
        read_alternate_context(project, "cc-sdd", "invoices")


def test_native_manifest_only_references_existing_authority(project: Path) -> None:
    manifest = ".alveo/specification.json"
    put(project, "docs/principles.md", "# Policy\n")
    put(project, "requirements/invoices.md", "# Requirements\n")
    put_json(
        project,
        manifest,
        {
            "schema_version": 1,
            "project": {"constitution": "docs/principles.md"},
            "features": {"invoices": {"spec": "requirements/invoices.md", "plan": "docs/plan.md"}},
        },
    )
    before = {
        path.relative_to(project): path.read_bytes()
        for path in project.rglob("*")
        if path.is_file()
    }
    result = read_alternate_context(project, "native", "invoices")
    assert result.version == "1"
    assert result.version_source == manifest
    assert {item.path for item in result.artifacts} == {
        "docs/principles.md",
        "requirements/invoices.md",
        manifest,
    }
    assert result.missing_artifacts == ("docs/plan.md",)
    assert {
        path.relative_to(project): path.read_bytes()
        for path in project.rglob("*")
        if path.is_file()
    } == before


def test_native_refuses_duplicate_ownership_or_inline_requirements(project: Path) -> None:
    manifest = ".alveo/specification.json"
    put_json(
        project,
        manifest,
        {
            "schema_version": 1,
            "features": {"one": {"spec": "spec.md"}, "two": {"spec": "spec.md"}},
        },
    )
    with pytest.raises(AlternateProviderError, match="canonical path"):
        read_alternate_context(project, "native")
    put_json(
        project,
        manifest,
        {
            "schema_version": 1,
            "features": {"one": {"spec": "spec.md", "requirements": "Inline specification"}},
        },
    )
    with pytest.raises(AlternateProviderError, match="manifest"):
        read_alternate_context(project, "native")


def test_none_and_ambiguous_providers_do_not_guess_canon(project: Path) -> None:
    no_sdd = read_alternate_context(project, "none")
    assert not no_sdd.capabilities.sdd and no_sdd.artifacts == ()
    with pytest.raises(AlternateProviderError, match="required"):
        read_alternate_context(project, "none", required=True)
    with pytest.raises(AlternateProviderError, match="feature"):
        read_alternate_context(project, "none", "invoices")
    put(project, "openspec/config.yaml", "schema: spec-driven\n")
    put(project, ".kiro/steering/product.md", "# Scope\n")
    with pytest.raises(AlternateProviderError, match="multiple"):
        read_alternate_context(project)
    assert read_alternate_context(project, "cc-sdd").provider == "cc-sdd"


@pytest.mark.parametrize("kind", ["symlink", "oversize", "fifo", "directory"])
def test_canonical_reads_refuse_unsafe_artifacts(project: Path, kind: str) -> None:
    path = project / "openspec/specs/payment/spec.md"
    path.parent.mkdir(parents=True)
    if kind == "symlink":
        target = put(project, "private.txt", "external content")
        path.symlink_to(target)
    elif kind == "oversize":
        with path.open("wb") as stream:
            stream.truncate(1024 * 1024 + 1)
    elif kind == "directory":
        path.mkdir()
    else:
        os.mkfifo(path)
    with pytest.raises(AlternateProviderError, match="spec.md"):
        read_alternate_context(project, "openspec")


def test_no_follow_for_selected_feature_and_provider_root(project: Path) -> None:
    put(project, ".kiro/specs/demo/brief.md", "# Brief\n")
    (project / "alias").symlink_to(project / ".kiro", target_is_directory=True)
    with pytest.raises(AlternateProviderError, match="alias"):
        read_alternate_context(project, "cc-sdd", provider_root="alias")
    with pytest.raises(AlternateProviderError, match="feature"):
        read_alternate_context(project, "cc-sdd", "../elsewhere")
    with pytest.raises(AlternateProviderError, match="provider root"):
        read_alternate_context(project, "cc-sdd", provider_root="")
