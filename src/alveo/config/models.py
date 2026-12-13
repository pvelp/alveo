"""Bootstrap manifest v1 input models and generated JSON Schema."""

import re
from datetime import datetime
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self
from unicodedata import normalize

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from alveo.domain.runtime import RuntimeMode

StableId = Annotated[
    str, StringConstraints(pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$", max_length=64)
]
RuntimeId = Literal["codex", "claude-code", "openbot", "generic"]
SpecProviderId = Literal["auto", "spec-kit", "openspec", "cc-sdd", "native", "none"]
CanonicalLinkKind = Literal[
    "constitution",
    "overview",
    "architecture",
    "adrs",
    "backlog",
    "release_records",
    "evidence",
    "instructions",
]
SPEC_KIT_CONSTITUTION = ".specify/memory/constitution.md"
NATIVE_PROJECT_LINKS = frozenset({"constitution", "overview", "architecture", "backlog"})
LocalRoot = Annotated[
    str,
    StringConstraints(min_length=1, max_length=4096, pattern=r"^[^:\\\x00-\x1f\x7f]+$"),
]
PositiveCount = Annotated[int, Field(gt=0)]


def _check_version(value: object) -> object:
    if type(value) is not int or value != 1:
        raise ValueError("Expected integer schema version 1")
    return value


def _require_true(value: object) -> object:
    if value is not True:
        raise ValueError("Expected true")
    return value


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


def _check_manifest_values(data: object, key: str = "") -> None:
    if isinstance(data, dict):
        for name, value in data.items():
            if key == "metadata" and re.search(
                r"(?i)(?:api[-_ ]?key|private[-_ ]?key|password|passphrase|authorization|"
                r"credentials?|token|secret(?:[-_ ]?key)?)$",
                normalize("NFKC", name).strip(),
            ):
                raise ValueError("Skill metadata must not contain credentials.")
            _check_manifest_values(name)
            _check_manifest_values(value, name)
    elif isinstance(data, list):
        for value in data:
            _check_manifest_values(value)
    elif isinstance(data, str):
        from alveo.learning.sanitize import credential_shaped_text

        if key in {"sha256", "role_sha256"} and re.fullmatch(r"[a-f0-9]{64}", data):
            return
        if credential_shaped_text(data):
            raise ValueError("Manifest values must not contain credentials.")


class ManifestModel(ConfigModel):
    """Portable manifest with credential screening independent of input format."""

    @model_validator(mode="after")
    def screen_values(self) -> Self:
        _check_manifest_values(self.model_dump(mode="json", by_alias=True))
        return self


class SourceExtension(ConfigModel):
    """A namespace-owned provenance record. It confers no runtime permissions."""

    source: StableId
    revision: StableId
    sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    created_at: Annotated[
        str,
        StringConstraints(
            pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?Z$"
        ),
    ]

    @field_validator("created_at")
    @classmethod
    def utc_timestamp(cls, value: str) -> str:
        datetime.fromisoformat(value)
        return value


type Namespace = Annotated[
    str,
    StringConstraints(
        pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*(?:\.[a-z][a-z0-9]*(?:-[a-z0-9]+)*)+$",
        max_length=128,
    ),
]


class ProjectConfig(ConfigModel):
    id: StableId
    kind: Literal["software", "standalone"]
    roots: Annotated[tuple[LocalRoot, ...], Field(min_length=1, max_length=64, strict=False)]
    description: Annotated[str, StringConstraints(max_length=1024)] | None = None

    @field_validator("roots")
    @classmethod
    def validate_roots(cls, roots: tuple[str, ...]) -> tuple[str, ...]:
        paths = {PurePosixPath(root) for root in roots}
        if len(paths) != len(roots):
            raise ValueError("Project roots must be distinct")
        for root in roots:
            if (
                not root.strip()
                or root != root.strip()
                or root.startswith(("//", "~"))
                or ".." in PurePosixPath(root).parts
            ):
                raise ValueError("Expected an explicit local root without parent traversal")
        return roots


class CredentialRef(ConfigModel):
    """Opaque entry in a native or scoped store, resolved by the broker at use time."""

    store: Literal["native", "keychain", "vault"]
    id: StableId


class RuntimeOverride(ConfigModel):
    mode: RuntimeMode | None = None
    credential_ref: CredentialRef | None = None


class RuntimeSettings(ConfigModel):
    overrides: dict[RuntimeId, RuntimeOverride] = Field(default_factory=dict)


class RuntimeConfig(RuntimeSettings):
    default: RuntimeId


class RuntimeEnvironment(RuntimeSettings):
    default: RuntimeId | None = None


class EnvironmentConfig(ConfigModel):
    runtime: RuntimeEnvironment


class TeamConfig(ConfigModel):
    mode: Literal["solo", "fixed", "elastic"] = "solo"
    template: StableId | None = None
    scaling: Literal["disabled", "recommend"] = "disabled"
    max_parallel_agents: PositiveCount | None = None
    max_total_agents: PositiveCount | None = None

    @model_validator(mode="after")
    def check_limits(self) -> Self:
        if (
            self.max_parallel_agents is not None
            and self.max_total_agents is not None
            and self.max_parallel_agents > self.max_total_agents
        ):
            raise ValueError("The parallel agent limit must not exceed the total limit")
        return self


class SpecificationConfig(ConfigModel):
    provider: SpecProviderId = "auto"
    required: bool = True
    canonical: Literal["provider"] = "provider"
    backlog: Literal["project-manifest"] = "project-manifest"
    preserve_existing: bool = True
    canonical_links: dict[CanonicalLinkKind, LocalRoot] | None = None

    @field_validator("canonical_links")
    @classmethod
    def check_canonical_links(
        cls, links: dict[CanonicalLinkKind, str] | None
    ) -> dict[CanonicalLinkKind, str] | None:
        if links is not None:
            for path in links.values():
                if path != path.strip() or any(part in {"", ".", ".."} for part in path.split("/")):
                    raise ValueError("Canonical links must use explicit project-relative paths")
        return links

    @model_validator(mode="after")
    def check_provider(self) -> Self:
        if self.provider == "none" and self.required:
            raise ValueError("A specification provider is required")
        self.check_canonical_owner(self.provider)
        return self

    def check_canonical_owner(self, provider: str) -> None:
        links = self.canonical_links or {}
        if provider == "spec-kit" and links.get("constitution", SPEC_KIT_CONSTITUTION) != (
            SPEC_KIT_CONSTITUTION
        ):
            raise ValueError("The Spec Kit constitution path is owned by Spec Kit.")
        if provider == "native" and NATIVE_PROJECT_LINKS.intersection(links):
            raise ValueError("Project links cannot override the native specification manifest.")


class WorkflowConfig(ConfigModel):
    default: Literal["ai-dlc", "spec-driven", "direct", "plan-execute"] = "ai-dlc"
    allow_direct: Annotated[
        tuple[Literal["read-only", "trivial-operations"], ...], Field(strict=False)
    ] = ()


class QualityConfig(ConfigModel):
    independent_review: Literal["required"] = "required"
    evidence_required: Annotated[Literal[True], BeforeValidator(_require_true)] = True
    max_repair_attempts: Annotated[int, Field(ge=0)] = 0


class LearningConfig(ConfigModel):
    enabled: bool = False
    promotion: Literal["reviewed"] = "reviewed"
    registry: Literal["private"] = "private"


class SecurityConfig(ConfigModel):
    tool_policy: Literal["deny-by-default"] = "deny-by-default"
    project_isolation: Annotated[Literal[True], BeforeValidator(_require_true)] = True
    network: Literal["deny", "allowlist"] = "deny"


class DispatchBudget(ConfigModel):
    """Optional hard ceilings for a single work package attempt."""

    max_steps: Annotated[int, Field(ge=0)] | None = None
    max_tokens: Annotated[int, Field(ge=0)] | None = None
    max_cost_micros: Annotated[int, Field(ge=0)] | None = None
    max_time_ms: Annotated[int, Field(ge=0)] | None = None


class BootstrapManifest(ManifestModel):
    """Input shared by human, AI and non-interactive bootstrap entry points."""

    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)]
    project: ProjectConfig
    runtime: RuntimeConfig | None = None
    team: TeamConfig = Field(default_factory=TeamConfig)
    specification: SpecificationConfig = Field(default_factory=SpecificationConfig)
    workflow: WorkflowConfig = Field(default_factory=WorkflowConfig)
    quality: QualityConfig | None = None
    learning: LearningConfig | None = None
    security: SecurityConfig | None = None
    dispatch_budget: DispatchBudget | None = Field(default=None, exclude_if=lambda v: v is None)
    environments: dict[StableId, EnvironmentConfig] = Field(default_factory=dict)
    extensions: dict[Namespace, SourceExtension] = Field(
        default_factory=dict,
        max_length=32,
        exclude_if=lambda value: not value,
        json_schema_extra={"additionalProperties": False},
    )

    @model_validator(mode="before")
    @classmethod
    def standalone_defaults(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        project = data.get("project")
        kind = project.get("kind") if isinstance(project, dict) else getattr(project, "kind", None)
        if kind != "standalone":
            return data

        standalone = data.copy()
        specification = standalone.setdefault("specification", {})
        if isinstance(specification, dict):
            standalone["specification"] = {"provider": "none", "required": False, **specification}
        workflow = standalone.setdefault("workflow", {})
        if isinstance(workflow, dict):
            standalone["workflow"] = {"default": "direct", **workflow}
        return standalone
