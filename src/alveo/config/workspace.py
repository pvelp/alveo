"""Portable workspace declarations for binding logical sources on a selected machine."""

import re
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

import yaml
from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from alveo.domain.roles import DefinitionProvenance, DefinitionRef, Items, Text, Version

from .loader import ManifestError, _read_manifest, decode_document
from .models import ConfigModel, LocalRoot, ManifestModel, RuntimeId, StableId, _check_version

RootKind = Literal["vault", "repository", "knowledge"]
BusinessArtifact = Literal["vision", "strategy", "marketing", "roadmap", "business-backlog"]
_PROVIDER_DIRECTORIES = {"specs", "openspec", "aidlc-docs"}
_WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])")


def _unique_refs(refs: tuple[str, ...]) -> tuple[str, ...]:
    if len(set(refs)) != len(refs):
        raise ValueError("Logical references in a list must be distinct.")
    return refs


RootRefs = Annotated[
    tuple[StableId, ...],
    Field(max_length=64, strict=False, json_schema_extra={"uniqueItems": True}),
    AfterValidator(_unique_refs),
]


class WorkspaceSource(ConfigModel):
    root: StableId
    path: LocalRoot

    @field_validator("path")
    @classmethod
    def validate_document_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            path.as_posix() != value
            or path.is_absolute()
            or value.startswith("~")
            or not value.isprintable()
            or path.suffix.casefold() not in {".md", ".markdown"}
            or any(ch in value for ch in '<>"|?*')
        ):
            raise ValueError("Select an explicit portable Markdown document path.")
        for part in path.parts:
            if (
                part.startswith(".")
                or part.endswith((".", " "))
                or part.casefold() in _PROVIDER_DIRECTORIES
                or _WINDOWS_DEVICE.fullmatch(part.partition(".")[0].rstrip(" ").upper())
            ):
                raise ValueError("Select a visible business document outside provider directories.")
        return value


class ExperienceRef(DefinitionProvenance):
    """Provenance for owner-reviewed experience. Project history stays at its source."""

    approved_on: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    applicability: StableId

    @field_validator("approved_on")
    @classmethod
    def calendar_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value


class ProfessionalProfile(ConfigModel):
    source: StableId
    instructions: Annotated[Items[Text], Field(min_length=1)]
    quality_criteria: Annotated[Items[Text], Field(min_length=1)]
    skills: Items[DefinitionRef] = ()
    experience: Items[ExperienceRef] = ()

    @model_validator(mode="after")
    def portable(self) -> Self:
        from alveo.security.secrets import validate_task_text

        for line in (*self.instructions, *self.quality_criteria):
            validate_task_text(line)
            if not line.isprintable() or any(char in line for char in "`<>[]/\\"):
                raise ValueError("Use a single plain-text line for each professional instruction.")
        if len({(skill.namespace, skill.id) for skill in self.skills}) != len(self.skills):
            raise ValueError("Choose one exact revision per professional Skill.")
        return self


class WorkspaceEmployee(ConfigModel):
    professional: ProfessionalProfile | None = Field(default=None, exclude_if=lambda v: v is None)
    revision: Version
    role: DefinitionRef
    role_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    runtimes: Annotated[
        tuple[RuntimeId, ...],
        Field(min_length=1, max_length=4, strict=False, json_schema_extra={"uniqueItems": True}),
        AfterValidator(_unique_refs),
    ]
    department: StableId | None = Field(default=None, exclude_if=lambda value: value is None)


class WorkspaceAssignment(ConfigModel):
    employee: StableId
    runtime: RuntimeId


class WorkspaceProject(ConfigModel):
    kind: Literal["business", "software", "hybrid"]
    repositories: RootRefs = ()
    sources: RootRefs = ()
    department: StableId | None = Field(default=None, exclude_if=lambda value: value is None)
    assignments: dict[StableId, WorkspaceAssignment] = Field(
        default_factory=dict,
        max_length=64,
        exclude_if=lambda value: not value,
        json_schema_extra={"additionalProperties": False},
    )
    canonical_sources: dict[BusinessArtifact, WorkspaceSource] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def check_source_membership(self) -> Self:
        members = set(self.sources) | set(self.repositories)
        if any(source.root not in members for source in self.canonical_sources.values()):
            raise ValueError("Each canonical source must reference a root of its project.")
        return self


class WorkspaceManifest(ManifestModel):
    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)]
    workspace_id: StableId
    policy_revision: StableId
    organization: StableId | None = Field(default=None, exclude_if=lambda value: value is None)
    departments: RootRefs = Field(default=(), exclude_if=lambda value: not value)
    roots: Annotated[
        dict[StableId, RootKind],
        Field(
            min_length=1,
            max_length=64,
            json_schema_extra={
                "additionalProperties": False,
                "not": {"additionalProperties": {"const": "repository"}},
            },
        ),
    ]
    projects: Annotated[
        dict[StableId, WorkspaceProject],
        Field(min_length=1, max_length=64, json_schema_extra={"additionalProperties": False}),
    ]

    employees: dict[StableId, WorkspaceEmployee] = Field(
        default_factory=dict,
        max_length=64,
        exclude_if=lambda value: not value,
        json_schema_extra={"additionalProperties": False},
    )

    @field_validator("roots")
    @classmethod
    def require_knowledge_root(cls, roots: dict[str, RootKind]) -> dict[str, RootKind]:
        if not any(kind in {"vault", "knowledge"} for kind in roots.values()):
            raise ValueError("A workspace needs at least one Vault or knowledge root.")
        return roots

    @model_validator(mode="after")
    def check_root_refs(self) -> Self:
        if self.departments and self.organization is None:
            raise ValueError("Declared departments require an organization.")
        for employee in self.employees.values():
            if employee.department is not None and employee.department not in self.departments:
                raise ValueError("Employee departments must be declared in this workspace.")
        for project in self.projects.values():
            assigned = set()
            for assignment in project.assignments.values():
                profile = self.employees.get(assignment.employee)
                if profile is None:
                    raise ValueError("Select an employee declared in this workspace.")
                if assignment.runtime not in profile.runtimes:
                    raise ValueError("Select a compatible runtime for the assigned employee.")
                if assignment.employee in assigned:
                    raise ValueError("An employee may occupy only one slot per project.")
                assigned.add(assignment.employee)
            if project.department is not None and project.department not in self.departments:
                raise ValueError("Project departments must be declared in this workspace.")
            if any(self.roots.get(ref) != "repository" for ref in project.repositories):
                raise ValueError("Project repositories must reference declared repository roots.")
            if any(self.roots.get(ref) not in {"vault", "knowledge"} for ref in project.sources):
                raise ValueError(
                    "Project sources must reference declared Vault or knowledge roots."
                )
        return self


def load_workspace_manifest(path: Path) -> WorkspaceManifest:
    """Read an explicitly supplied JSON or YAML declaration with safe diagnostics."""
    try:
        data = decode_document(_read_manifest(path), as_json=path.suffix.lower() == ".json")
        return WorkspaceManifest.model_validate(data)
    except ValidationError as invalid:
        issue = invalid.errors(include_url=False, include_context=False, include_input=False)[0]
        location = issue["loc"]
        field = location[0] if location else None
        if field == "roots":
            error = (
                "Invalid workspace roots. Declare logical root IDs and include at least "
                "one Vault or knowledge root."
            )
        elif field in WorkspaceManifest.model_fields:
            error = f"Invalid workspace manifest field '{field}'."
        elif not location and issue["type"] == "value_error":
            # Cross-field validators use fixed diagnostics without interpolating input.
            error = issue["msg"].removeprefix("Value error, ")
        elif not location:
            error = "Expected a workspace manifest object."
        else:
            error = "Unknown workspace manifest field."
    except ManifestError:
        raise
    except (OSError, ValueError, RecursionError, yaml.YAMLError):
        error = "Unreadable or malformed UTF-8 workspace manifest."
    raise ManifestError(error)


def workspace_schema() -> dict[str, object]:
    """Generate an editable example from the same models used for Workspace binding."""
    example = WorkspaceManifest(
        schema_version=1,
        workspace_id="studio",
        policy_revision="local-v1",
        roots={"notes": "knowledge"},
        employees={
            "alex": WorkspaceEmployee(
                revision="1.0.0",
                role=DefinitionRef(namespace="alveo", id="architect", version="1.0.0"),
                runtimes=("codex", "claude-code"),
            )
        },
        projects={
            "product": WorkspaceProject(
                kind="software",
                sources=("notes",),
                assignments={"design": WorkspaceAssignment(employee="alex", runtime="codex")},
            )
        },
    )
    return {**WorkspaceManifest.model_json_schema(), "examples": [example.model_dump(mode="json")]}
