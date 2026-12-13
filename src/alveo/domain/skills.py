"""Agent Skills metadata and ALVEO Power manifest contracts."""

from typing import Annotated, Literal, Self
from unicodedata import normalize

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from alveo.config.models import ConfigModel, ManifestModel, StableId

from .roles import DefinitionRef, Items, PermissionRequest, SchemaV1, Text


def _skill_name(name: str) -> str:
    name = normalize("NFKC", name)
    if (
        len(name) > 64
        or name != name.lower()
        or not all(part.isalnum() for part in name.split("-"))
    ):
        raise ValueError("Expected lowercase alphanumeric Skill name segments separated by hyphens")
    return name


type SkillName = Annotated[str, AfterValidator(_skill_name)]
type Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
type ComponentKind = Literal[
    "skill", "steering", "role-extension", "workflow", "mcp", "tool", "policy", "eval", "hook"
]


class SkillMetadata(ManifestModel):
    name: SkillName
    description: Annotated[Description, Field(max_length=1024)]
    license: Text | None = None
    compatibility: Annotated[Description, Field(max_length=500)] | None = None
    metadata: Annotated[dict[str, str], Field(max_length=64)] = Field(default_factory=dict)
    allowed_tools: Annotated[Text | None, Field(alias="allowed-tools")] = None


class PowerComponent(ConfigModel):
    kind: ComponentKind
    ref: DefinitionRef
    required: bool = True
    permissions: Items[PermissionRequest] = ()
    capabilities: Items[StableId] = ()


class PowerResources(ConfigModel):
    max_memory_mib: Annotated[int, Field(ge=1, le=65536)] | None = None
    max_wall_seconds: Annotated[int, Field(ge=1, le=86400)] | None = None
    max_parallel_agents: Annotated[int, Field(ge=1, le=64)] | None = None


class PowerManifest(ManifestModel):
    schema_version: SchemaV1
    plugin_api: SchemaV1
    identity: DefinitionRef
    summary: Text
    dependencies: Items[DefinitionRef] = ()
    components: Items[PowerComponent] = ()
    capabilities: Items[StableId] = ()
    permissions: Items[PermissionRequest] = ()
    resources: PowerResources = Field(default_factory=PowerResources)
    trust: Literal["untrusted", "review-required"] = "untrusted"

    @model_validator(mode="after")
    def check_unique_declarations(self) -> Self:
        if self.identity in self.dependencies:
            raise ValueError("Power dependency cycle includes itself")
        if len(set(self.dependencies)) != len(self.dependencies):
            raise ValueError("Power dependencies must be distinct")
        if len({(entry.kind, entry.ref) for entry in self.components}) != len(self.components):
            raise ValueError("Power components must be distinct")
        if len(set(self.permissions)) != len(self.permissions):
            raise ValueError("Power permission requests must be distinct")
        return self
