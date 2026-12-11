"""Read canonical OpenSpec, cc-sdd and explicit lightweight provider artifacts."""

from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, TypeAdapter, ValidationError

from alveo.bootstrap.discovery import (
    DEFAULT_NATIVE_MANIFEST,
    LEGACY_NATIVE_MANIFEST,
    _directory,
    _root_path,
    discover_project,
)
from alveo.config.models import ConfigModel, StableId, _check_version
from alveo.domain.roles import Version

from ._inspection import (
    AlternateProviderError,
    Authority,
    CanonicalArtifactRef,
    LocalInspection,
    label_value,
    local_path,
    reference,
)

type AlternateProvider = Literal["openspec", "cc-sdd", "native", "none"]
type CatalogState = Literal["current", "active", "archived", "draft", "declared"]
_TOOL_LOCK_LIMIT = 2 * 1024 * 1024
_TOOL_VERSION = TypeAdapter(Version)
_UNAVAILABLE = (
    "run-stage",
    "validate-native",
    "write-task-status",
    "publish-or-archive",
)


@dataclass(frozen=True, slots=True)
class ProviderPin:
    version: str
    revision: str
    license: str
    source: str


_OPENSPEC_PIN = ProviderPin(
    "2.3.0",
    "1cd87c4e811dbfe6f3bd380fe111aafa2fee017e",
    "MIT",
    "https://github.com/Fission-AI/OpenSpec/releases/tag/v2.3.0",
)
_CC_SDD_PIN = ProviderPin(
    "3.1.0",
    "240740031f857b04322a29e0927c517ce3f71ea1",
    "MIT",
    "https://github.com/gotalab/cc-sdd/releases/tag/v3.1.0",
)


@dataclass(frozen=True, slots=True)
class ProviderCatalogItem:
    id: str
    state: CatalogState
    path: str


@dataclass(frozen=True, slots=True)
class NativeStageSurface:
    """An observed project instruction file and its documented host invocation."""

    stage: str
    host: str
    path: str
    sha256: str
    invocation: str


@dataclass(frozen=True, slots=True)
class AlternateProviderCapabilities:
    sdd: bool
    operations: tuple[str, ...]
    native_surfaces: tuple[NativeStageSurface, ...] = ()
    execution: Literal["unsupported"] = "unsupported"
    unsupported_operations: tuple[str, ...] = _UNAVAILABLE


@dataclass(frozen=True, slots=True)
class AlternateProviderContext:
    provider: AlternateProvider
    provider_root: str | None
    feature: str | None
    version: str | None
    version_source: str | None
    reference_pin: ProviderPin | None
    capabilities: AlternateProviderCapabilities
    artifacts: tuple[CanonicalArtifactRef, ...] = ()
    catalog: tuple[ProviderCatalogItem, ...] = ()
    missing_artifacts: tuple[str, ...] = ()
    details: dict[str, object] = field(default_factory=dict)
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "provider_root": self.provider_root,
            "feature": self.feature,
            "version": self.version,
            "version_source": self.version_source,
            "version_basis": (
                "manifest-schema"
                if self.provider == "native"
                else "npm-lock"
                if self.version_source is not None
                else None
            ),
            "reference_pin": asdict(self.reference_pin) if self.reference_pin else None,
            "capabilities": {
                "sdd": self.capabilities.sdd,
                "operations": list(self.capabilities.operations),
                "native_surfaces": [asdict(item) for item in self.capabilities.native_surfaces],
                "execution": self.capabilities.execution,
                "unsupported_operations": list(self.capabilities.unsupported_operations),
            },
            "artifacts": [item.to_dict() for item in self.artifacts],
            "catalog": [asdict(item) for item in self.catalog],
            "missing_artifacts": list(self.missing_artifacts),
            "details": dict(self.details),
            "limitations": list(self.limitations),
        }


class _Collected:
    def __init__(self, local: LocalInspection) -> None:
        self.local = local
        self.artifacts: list[CanonicalArtifactRef] = []
        self.missing: list[str] = []
        self.limitations: list[str] = []

    def add(
        self, path: PurePosixPath, kind: str, authority: Authority, *, expected: bool = False
    ) -> None:
        data = self.local.data(path)
        if data is not None:
            self.artifacts.append(reference(path, data, kind, authority))
        elif expected:
            self.missing.append(path.as_posix())

    def metadata(
        self, path: PurePosixPath, kind: str, authority: Authority
    ) -> dict[str, object] | None:
        observed = self.local.metadata(path)
        if observed is None:
            return None
        metadata, raw = observed
        self.artifacts.append(reference(path, raw, kind, authority))
        return metadata

    def version(self, package: str, pin: ProviderPin) -> tuple[str | None, str | None]:
        path = PurePosixPath("package-lock.json")
        try:
            observed = self.local.metadata(path, limit=_TOOL_LOCK_LIMIT)
        except AlternateProviderError:
            self.limitations.append("Cannot safely read the npm lock for version provenance.")
            return None, None
        if observed is None:
            return None, None
        lock, raw = observed
        packages, dependencies = lock.get("packages"), lock.get("dependencies")
        candidate = None
        if isinstance(packages, dict):
            candidate = packages.get(f"node_modules/{package}")
        elif isinstance(dependencies, dict):
            candidate = dependencies.get(package)
        if not isinstance(candidate, dict) or "version" not in candidate:
            return None, None
        try:
            version = _TOOL_VERSION.validate_python(candidate["version"], strict=True)
        except ValidationError:
            self.limitations.append("The npm lock contains an unsupported version record.")
            return None, None
        if version != pin.version:
            self.limitations.append("The npm lock version differs from the inspected upstream pin.")
        self.artifacts.append(reference(path, raw, "version-lock", "tooling"))
        return version, path.as_posix()


def _surfaces(
    collected: _Collected, stages: tuple[tuple[str, str], ...]
) -> tuple[NativeStageSurface, ...]:
    observed = []
    for host, directory, prefix in (
        ("codex", ".agents/skills", "$"),
        ("claude-code", ".claude/skills", "/"),
    ):
        has_unreadable = False
        for stage, name in stages:
            path = PurePosixPath(directory, name, "SKILL.md")
            try:
                raw = collected.local.data(path)
            except AlternateProviderError:
                has_unreadable = True
                continue
            if raw is not None:
                artifact = reference(path, raw, "stage-instructions", "tooling")
                observed.append(
                    NativeStageSurface(stage, host, artifact.path, artifact.sha256, prefix + name)
                )
        if has_unreadable:
            collected.limitations.append(
                f"Some {host} project skill files could not be read safely."
            )
    return tuple(observed)


def _select_item(
    value: str, catalog: list[ProviderCatalogItem], root: PurePosixPath, *, allow_archive: bool
) -> ProviderCatalogItem:
    selection = local_path(value, "feature")
    if len(selection.parts) == 1:
        selection = root / selection
    elif allow_archive and selection.parts[0] == "archive":
        selection = root / selection
    matches = [
        item for item in catalog if item.state != "current" and selection.as_posix() == item.path
    ]
    if len(matches) != 1:
        raise AlternateProviderError(
            "The selected feature is missing or ambiguous in this provider."
        )
    return matches[0]


_OPENSPEC_STAGES = (
    ("explore", "openspec-explore"),
    ("propose", "openspec-propose"),
    ("apply", "openspec-apply-change"),
    ("verify", "openspec-verify-change"),
    ("archive", "openspec-archive-change"),
)
_OPENSPEC_ARTIFACTS = (
    ("proposal.md", "proposal"),
    ("design.md", "design"),
    ("tasks.md", "tasks"),
)


def _openspec_changes(
    local: LocalInspection, root: PurePosixPath, state: Literal["active", "archived"]
) -> list[ProviderCatalogItem]:
    markers = tuple(name for name, _ in _OPENSPEC_ARTIFACTS) + (".openspec.yaml", "specs")
    return [
        ProviderCatalogItem(path.name, state, path.as_posix())
        for path in local.folders(root, skip="archive" if state == "active" else None)
        if any(local.exists(path / marker) for marker in markers)
    ]


def _openspec(local: LocalInspection, feature: str | None) -> AlternateProviderContext:
    root = PurePosixPath("openspec")
    local.require_directory(root)
    collected = _Collected(local)
    specs = root / "specs"
    changes = root / "changes"
    config_path = root / "config.yaml"
    config = collected.metadata(config_path, "provider-config", "project") or {}
    schema = label_value(config.get("schema", "spec-driven"), config_path)
    if config.get("references"):
        collected.limitations.append(
            "Referenced OpenSpec stores need independent, authorized inspection."
        )
    catalog = []
    for path in local.matching_files(specs, name="spec.md"):
        capability = path.parent.relative_to(specs).as_posix()
        if capability != ".":
            collected.add(path, "spec", "current", expected=True)
            catalog.append(ProviderCatalogItem(capability, "current", path.as_posix()))
    catalog += _openspec_changes(local, changes, "active")
    catalog += _openspec_changes(local, changes / "archive", "archived")

    selection = None
    if feature is not None:
        selection = _select_item(feature, catalog, changes, allow_archive=True)
        change = PurePosixPath(selection.path)
        authority: Authority = "historical" if selection.state == "archived" else "change"
        meta_path = change / ".openspec.yaml"
        meta = collected.metadata(meta_path, "change-metadata", authority) or {}
        schema = label_value(meta.get("schema", schema), meta_path)

    schema_path = root / "schemas" / schema / "schema.yaml"
    builtin = schema == "spec-driven" and not local.exists(schema_path)
    if not builtin:
        collected.add(schema_path, "custom-schema", "project")
        collected.limitations.append(
            "Custom OpenSpec schema artifacts require an explicit adapter."
        )
    if selection is not None and builtin:
        for name, kind in _OPENSPEC_ARTIFACTS:
            collected.add(change / name, kind, authority, expected=True)
        for path in local.matching_files(change / "specs", name="spec.md"):
            if path.parent != change / "specs":
                collected.add(path, "delta-spec", authority, expected=True)

    version, source = collected.version("@fission-ai/openspec", _OPENSPEC_PIN)
    operations: tuple[str, ...] = (
        "project-context",
        "list-features",
        "read-current-specs",
        "list-archive",
    )
    if builtin:
        operations += ("read-feature", "read-archived-feature")
    return AlternateProviderContext(
        "openspec",
        root.as_posix(),
        selection.path if selection else None,
        version,
        source,
        _OPENSPEC_PIN,
        AlternateProviderCapabilities(True, operations, _surfaces(collected, _OPENSPEC_STAGES)),
        tuple(collected.artifacts),
        tuple(catalog),
        tuple(collected.missing),
        {"schema": schema, "selection_state": selection.state if selection else None},
        tuple(collected.limitations),
    )


_CC_STAGES = (
    ("steering", "kiro-steering"),
    ("initialize", "kiro-spec-init"),
    ("requirements", "kiro-spec-requirements"),
    ("design", "kiro-spec-design"),
    ("tasks", "kiro-spec-tasks"),
    ("implement", "kiro-impl"),
    ("review", "kiro-review"),
    ("verify", "kiro-validate-impl"),
)
_CC_ARTIFACTS = (
    ("brief.md", "brief"),
    ("research.md", "research"),
    ("requirements.md", "requirements"),
    ("design.md", "design"),
    ("tasks.md", "tasks"),
)


def _cc_details(
    metadata: dict[str, object], path: PurePosixPath, feature: str
) -> dict[str, object]:
    if metadata.get("feature_name") != feature:
        raise AlternateProviderError(
            f"Feature identity does not match provider metadata in {path}."
        )
    phase = label_value(metadata.get("phase"), path)
    result: dict[str, object] = {"phase": phase}
    if "ready_for_implementation" in metadata:
        ready = metadata["ready_for_implementation"]
        if type(ready) is not bool:
            raise AlternateProviderError(f"Invalid implementation state in {path}.")
        result["ready_for_implementation"] = ready
    if "approvals" in metadata:
        statuses = metadata["approvals"]
        if not isinstance(statuses, dict):
            raise AlternateProviderError(f"Invalid approval state in {path}.")
        approvals: dict[str, dict[str, bool]] = {}
        for stage in ("requirements", "design", "tasks"):
            if stage not in statuses:
                continue
            entry = statuses[stage]
            if (
                not isinstance(entry, dict)
                or type(entry.get("generated")) is not bool
                or type(entry.get("approved")) is not bool
            ):
                raise AlternateProviderError(f"Invalid approval state in {path}.")
            approvals[stage] = {"generated": entry["generated"], "approved": entry["approved"]}
        result["approvals"] = approvals
    return result


def _cc_sdd(
    local: LocalInspection, feature: str | None, provider_root: str | None
) -> AlternateProviderContext:
    root = local_path(".kiro" if provider_root is None else provider_root, "provider root")
    local.require_directory(root)
    collected = _Collected(local)
    for path in local.matching_files(root / "steering"):
        collected.add(path, "steering", "project", expected=True)
    specs = root / "specs"
    catalog = []
    for path in local.folders(specs):
        if local.exists(path / "spec.json"):
            catalog.append(ProviderCatalogItem(path.name, "active", path.as_posix()))
        elif local.exists(path / "brief.md"):
            catalog.append(ProviderCatalogItem(path.name, "draft", path.as_posix()))
    selection = None
    details: dict[str, object] = {}
    if feature is not None:
        selection = _select_item(feature, catalog, specs, allow_archive=False)
        path = PurePosixPath(selection.path)
        meta_path = path / "spec.json"
        metadata = collected.metadata(meta_path, "feature-metadata", "change")
        if metadata is not None:
            details = _cc_details(metadata, meta_path, selection.id)
        elif selection.state == "active":
            raise AlternateProviderError(f"Provider metadata disappeared from {meta_path}.")
        else:
            collected.missing.append(meta_path.as_posix())
        details["selection_state"] = selection.state
        for name, kind in _CC_ARTIFACTS:
            collected.add(
                path / name,
                kind,
                "change",
                expected=kind
                in {
                    "requirements",
                    "design",
                    "tasks",
                },
            )

    version, source = collected.version("cc-sdd", _CC_SDD_PIN)
    collected.limitations.append(
        "Recorded cc-sdd approvals and checkboxes do not verify review or authorize execution."
    )
    operations = ("project-context", "list-features", "read-feature", "read-recorded-phase")
    return AlternateProviderContext(
        "cc-sdd",
        root.as_posix(),
        selection.path if selection else None,
        version,
        source,
        _CC_SDD_PIN,
        AlternateProviderCapabilities(True, operations, _surfaces(collected, _CC_STAGES)),
        tuple(collected.artifacts),
        tuple(catalog),
        tuple(collected.missing),
        details,
        tuple(collected.limitations),
    )


class _NativeProject(ConfigModel):
    constitution: str | None = None
    overview: str | None = None
    architecture: str | None = None
    backlog: str | None = None


class _NativeFeature(ConfigModel):
    spec: str
    plan: str | None = None
    tasks: str | None = None


class _NativeManifest(ConfigModel):
    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)]
    project: _NativeProject = Field(default_factory=_NativeProject)
    features: Annotated[dict[StableId, _NativeFeature], Field(max_length=512)] = Field(
        default_factory=dict
    )


def _native(
    local: LocalInspection, feature: str | None, manifest: str | None
) -> AlternateProviderContext:
    collected = _Collected(local)
    if manifest is not None:
        path = local_path(manifest, "native manifest")
    else:
        current = PurePosixPath(DEFAULT_NATIVE_MANIFEST)
        legacy = PurePosixPath(LEGACY_NATIVE_MANIFEST)
        if local.exists(legacy):
            if local.exists(current):
                raise AlternateProviderError(
                    "Multiple native manifests exist. Select one explicitly."
                )
            path = legacy
        else:
            path = current
    data = collected.metadata(path, "canonical-manifest", "project")
    if data is None:
        raise AlternateProviderError(f"The native provider manifest is missing: {path}.")
    try:
        definition = _NativeManifest.model_validate(data)
    except ValidationError:
        raise AlternateProviderError(f"Invalid native provider manifest {path}.") from None

    project_files = {
        kind: local_path(value, "canonical artifact")
        for kind, value in definition.project.model_dump(exclude_none=True).items()
    }
    feature_files = {
        name: {
            kind: local_path(target, "canonical artifact")
            for kind, target in item.model_dump(exclude_none=True).items()
        }
        for name, item in sorted(definition.features.items())
    }
    paths = [path, *project_files.values()]
    paths.extend(value for item in feature_files.values() for value in item.values())
    if len(set(paths)) != len(paths):
        raise AlternateProviderError("A native canonical path has more than one declared owner.")
    for kind, target in project_files.items():
        collected.add(target, kind, "project", expected=True)
    if feature is not None:
        if feature not in feature_files:
            raise AlternateProviderError("The selected feature is not in the native manifest.")
        for kind, target in feature_files[feature].items():
            collected.add(target, kind, "change", expected=True)
        if feature_files[feature]["spec"].as_posix() in collected.missing:
            raise AlternateProviderError("The selected feature's canonical spec is missing.")
    operations = ("project-context", "list-features", "read-feature")
    return AlternateProviderContext(
        "native",
        ".",
        feature,
        "1",
        path.as_posix(),
        None,
        AlternateProviderCapabilities(True, operations),
        tuple(collected.artifacts),
        tuple(
            ProviderCatalogItem(name, "declared", item["spec"].as_posix())
            for name, item in feature_files.items()
        ),
        tuple(collected.missing),
    )


def _detect(root: Path) -> str:
    evidence = discover_project(root)
    providers = set(evidence.root_providers)
    if not evidence.provider_inventory_complete:
        raise AlternateProviderError(
            "Provider discovery is incomplete. Select an explicit provider."
        )
    if len(providers) > 1:
        raise AlternateProviderError("Found multiple canonical providers. Select one explicitly.")
    if not providers:
        raise AlternateProviderError("No alternate provider was discovered. Select one explicitly.")
    return providers.pop()


def read_alternate_context(
    root: Path,
    provider: str | None = None,
    feature: str | None = None,
    *,
    provider_root: str | None = None,
    native_manifest: str | None = None,
    required: bool = False,
) -> AlternateProviderContext:
    """Read one selected provider's filesystem authority without installing or dispatching it."""
    if provider == "none":
        if required:
            raise AlternateProviderError("A specification provider is required.")
        if feature is not None or provider_root is not None or native_manifest is not None:
            raise AlternateProviderError("The none provider has no feature or artifact root.")
        return AlternateProviderContext(
            "none",
            None,
            None,
            None,
            None,
            None,
            AlternateProviderCapabilities(False, ()),
            limitations=("Direct work remains subject to project policy. SDD is unavailable.",),
        )
    if provider_root is not None and provider != "cc-sdd":
        raise AlternateProviderError("A provider-root override requires explicit cc-sdd selection.")
    if native_manifest is not None and provider != "native":
        raise AlternateProviderError(
            "A native manifest override requires explicit native selection."
        )
    try:
        project = _root_path(root)
        with _directory(None, project.parts[1:]) as descriptor:
            local = LocalInspection(descriptor)
            selected = _detect(project) if provider in {None, "auto"} else provider
            if selected == "openspec":
                return _openspec(local, feature)
            if selected == "cc-sdd":
                return _cc_sdd(local, feature, provider_root)
            if selected == "native":
                return _native(local, feature, native_manifest)
    except AlternateProviderError:
        raise
    except (OSError, ValueError):
        raise AlternateProviderError(
            "Cannot safely open the project root for provider inspection."
        ) from None
    raise AlternateProviderError("This provider requires a different canonical context adapter.")
