"""Generate offline examples and validate portable manifests without binding or executing them."""

import json
from pathlib import Path
from typing import Any, Literal

import yaml

from alveo.config.loader import ManifestError, _read_manifest, decode_document, load_manifest
from alveo.config.models import BootstrapManifest, ManifestModel
from alveo.config.workspace import WorkspaceManifest, load_workspace_manifest, workspace_schema
from alveo.domain.canonical import CanonicalManifest, CanonicalScope, ProviderCapabilities
from alveo.domain.roles import (
    AgentAssignment,
    AgentInstance,
    AgentRole,
    ProjectScope,
    TeamInstance,
    TeamTemplate,
)
from alveo.domain.skills import PowerManifest, SkillMetadata

ManifestType = Literal[
    "bootstrap",
    "workspace",
    "role",
    "team",
    "agent-instance",
    "team-instance",
    "skill",
    "power",
    "canonical",
]
_MODELS: dict[ManifestType, type[ManifestModel]] = {
    "bootstrap": BootstrapManifest,
    "workspace": WorkspaceManifest,
    "role": AgentRole,
    "team": TeamTemplate,
    "agent-instance": AgentInstance,
    "team-instance": TeamInstance,
    "skill": SkillMetadata,
    "power": PowerManifest,
    "canonical": CanonicalManifest,
}


def load_typed_manifest(path: Path, kind: ManifestType) -> ManifestModel:
    """Check only the structure and local invariants. Catalog and file checks happen at use."""
    if kind == "bootstrap":
        return load_manifest(path)
    if kind == "workspace":
        return load_workspace_manifest(path)
    try:
        parsed = decode_document(_read_manifest(path), as_json=path.suffix.lower() == ".json")
        # Use the JSON representation for immutable arrays and typed canonical references.
        return _MODELS[kind].model_validate_json(json.dumps(parsed, allow_nan=False))
    except (OSError, ValueError, RecursionError, yaml.YAMLError):
        pass
    raise ManifestError(f"Invalid {kind} document. Check its format and schema.")


def _example(kind: ManifestType) -> ManifestModel:
    if kind == "bootstrap":
        return BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "product", "kind": "software", "roots": ["."]},
                "runtime": {"default": "codex"},
            }
        )
    if kind == "skill":
        return SkillMetadata(name="review", description="Check approved changes against the plan.")
    scope = ProjectScope(tenant="studio", project="product")
    if kind == "canonical":
        return CanonicalManifest(
            scope=CanonicalScope(project=scope, root="/example/product"),
            provider=ProviderCapabilities(provider="none", sdd=False, execution="unsupported"),
        )
    from alveo.registry.catalog import load_builtin_catalog, load_builtin_power_catalog

    if kind == "power":
        return load_builtin_power_catalog().powers[0]
    catalog = load_builtin_catalog()
    team = catalog.teams[0]
    if kind == "team":
        return team
    if kind == "role":
        return catalog.roles[0]
    assignments = tuple(
        AgentAssignment(
            slot=member.id,
            agent=AgentInstance(
                schema_version=1, id=member.id, scope=scope, role=member.role, runtime="codex"
            ),
        )
        for member in team.members
    )
    if kind == "agent-instance":
        return assignments[0].agent
    instance = TeamInstance(
        schema_version=1,
        id="delivery",
        scope=scope,
        template=team.identity,
        assignments=assignments,
    )
    instance.check_against(team)
    return instance


def manifest_schema(kind: ManifestType) -> dict[str, Any]:
    """The properties, required fields and definitions form the machine-readable field reference."""
    if kind == "workspace":
        schema = workspace_schema()
    else:
        example = _example(kind)
        schema = {
            **_MODELS[kind].model_json_schema(),
            "examples": [example.model_dump(mode="json", by_alias=True)],
        }
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", **schema}
