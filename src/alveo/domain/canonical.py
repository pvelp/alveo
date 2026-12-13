"""Versioned read-side contracts for canonical project and backlog authority."""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from alveo.config.models import ConfigModel, ManifestModel
from alveo.domain.roles import ProjectScope, SchemaV1

type ProviderId = Literal["spec-kit", "openspec", "cc-sdd", "native", "none"]
type BacklogField = Literal["priority", "status", "references", "dependencies"]
type Authority = Literal["current", "change", "historical", "project", "tooling"]
type BoundedLabel = Annotated[str, StringConstraints(min_length=1, max_length=128)]
_FIELDS: tuple[BacklogField, ...] = ("priority", "status", "references", "dependencies")
_SHA256 = re.compile(r"[a-f0-9]{64}")


def _relative(value: str) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 4096
        or not value.isprintable()
        or "\\" in value
        or ":" in value
        or any(part.lower() in {"", ".", "..", ".git"} for part in value.split("/"))
    ):
        raise ValueError("An explicit project-relative reference is required.")
    return value


@dataclass(frozen=True)
class ArtifactRef:
    """An exact-byte artifact reference whose scope is supplied by its read snapshot."""

    kind: str
    path: str
    sha256: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.kind, str)
            or not 1 <= len(self.kind) <= 128
            or not self.kind.isprintable()
        ):
            raise ValueError("A bounded canonical artifact kind is required.")
        _relative(self.path)
        if not isinstance(self.sha256, str) or _SHA256.fullmatch(self.sha256) is None:
            raise ValueError("A lowercase SHA-256 digest is required.")

    def to_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "path": self.path, "sha256": self.sha256}


@dataclass(frozen=True)
class CanonicalArtifactRef(ArtifactRef):
    authority: Authority

    def to_dict(self) -> dict[str, str]:
        return {**super().to_dict(), "authority": self.authority}


class CanonicalScope(ConfigModel):
    project: ProjectScope
    root: Annotated[str, StringConstraints(min_length=1, max_length=4096)]

    @field_validator("root")
    @classmethod
    def validate_root(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            not path.is_absolute()
            or value.startswith("//")
            or str(path) != value
            or ".." in path.parts
            or not value.isprintable()
        ):
            raise ValueError("Canonical scope requires a normalized absolute workspace root.")
        return value


class ProviderCapabilities(ConfigModel):
    schema_version: SchemaV1 = 1
    provider: ProviderId
    provider_root: Annotated[str, StringConstraints(max_length=4096)] | None = None
    version: BoundedLabel | None = None
    version_source: Annotated[str, StringConstraints(max_length=4096)] | None = None
    sdd: bool
    operations: Annotated[tuple[BoundedLabel, ...], Field(max_length=32)] = ()
    execution: Literal["unverified", "unsupported"]

    @model_validator(mode="after")
    def check_capabilities(self) -> Self:
        if self.provider_root is not None and self.provider_root != ".":
            _relative(self.provider_root)
        if self.version_source is not None:
            _relative(self.version_source)
            if self.version is None:
                raise ValueError("A provider version source requires a recorded version.")
        if len(set(self.operations)) != len(self.operations):
            raise ValueError("Provider capabilities must be distinct.")
        if self.provider == "none" and (self.sdd or self.operations or self.version is not None):
            raise ValueError("The none provider has no SDD capabilities.")
        return self


class MarkdownBacklogOwner(ConfigModel):
    kind: Literal["markdown"] = "markdown"
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    writes_enabled: Literal[False] = False

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        return _relative(value)


class TrackerBacklogOwner(ConfigModel):
    kind: Literal["jira", "gitlab"]
    project_key: Annotated[
        str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$", max_length=256)
    ]
    writes_enabled: Literal[False] = False


class BacklogFieldOwner(ConfigModel):
    field: BacklogField
    owner: MarkdownBacklogOwner | TrackerBacklogOwner


class BacklogOwnership(ConfigModel):
    """One read-side authority for each declared field. Writes need a separate approved effect."""

    schema_version: SchemaV1 = 1
    scope: CanonicalScope
    fields: Annotated[tuple[BacklogFieldOwner, ...], Field(min_length=4, max_length=4)]

    @model_validator(mode="after")
    def check_owners(self) -> Self:
        if {entry.field for entry in self.fields} != set(_FIELDS):
            raise ValueError("Each tracked backlog field must have exactly one authority.")
        return self

    @classmethod
    def markdown(cls, scope: CanonicalScope, path: str) -> Self:
        owner = MarkdownBacklogOwner(path=path)
        return cls(
            scope=scope,
            fields=tuple(BacklogFieldOwner(field=field, owner=owner) for field in _FIELDS),
        )


class CanonicalManifest(ManifestModel):
    """Typed read projection derived from scoped project and provider authority."""

    schema_version: SchemaV1 = 1
    scope: CanonicalScope
    provider: ProviderCapabilities
    artifacts: tuple[CanonicalArtifactRef | ArtifactRef, ...] = ()
    backlog: BacklogOwnership | None = None

    @model_validator(mode="after")
    def check_authority(self) -> Self:
        if self.backlog is not None:
            self.require_scope(self.backlog.scope)
        if len({artifact.path for artifact in self.artifacts}) != len(self.artifacts):
            raise ValueError("Each canonical artifact path must have exactly one authority.")
        return self

    def require_scope(self, expected: CanonicalScope) -> None:
        if self.scope != expected:
            raise ValueError("Canonical root, tenant and project must match the requested scope.")
