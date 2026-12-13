"""Resolve reviewed local definition pins for one authenticated registry audience.

The caller supplies trusted source bindings and expected hashes independently of packages.
Resolution reads only the selected declaration and its pinned dependency closure. It never
selects a newer version, installs a package, returns file contents or confers runtime rights.
"""

import hashlib
import json
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self
from unicodedata import normalize

from pydantic import StringConstraints, model_validator

from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import AgentRole, DefinitionRef, Items, TeamTemplate
from alveo.domain.skills import ComponentKind, PowerManifest

from ._local import (
    MANIFEST_LIMIT,
    RegistryError,
    decode_definition,
    open_registry_file,
    open_registry_root,
    read_bounded,
    resource_path,
)
from .powers import PowerResolution, resolve_power_graph
from .skills import _frontmatter, referenced_resources

type Visibility = Literal["public", "organization", "user", "project"]
type Kind = Literal["role", "team", "power"] | ComponentKind
type Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class RegistryAudience(ConfigModel):
    tenant: StableId
    project: StableId
    user: StableId


class CatalogScope(ConfigModel):
    id: StableId
    namespace: StableId
    visibility: Visibility
    tenant: StableId | None = None
    project: StableId | None = None
    user: StableId | None = None

    @model_validator(mode="after")
    def check_origin(self) -> Self:
        if (
            (self.visibility != "public") != (self.tenant is not None)
            or (self.visibility == "project") != (self.project is not None)
            or (self.visibility == "user") != (self.user is not None)
        ):
            raise ValueError("Catalog ownership fields must exactly match its visibility.")
        return self

    def visible(self, audience: RegistryAudience) -> bool:
        return (
            self.tenant in (None, audience.tenant)
            and self.project in (None, audience.project)
            and self.user in (None, audience.user)
        )


class CatalogSource(CatalogScope):
    root: Path

    @model_validator(mode="after")
    def check_root(self) -> Self:
        if not self.root.is_absolute() or ".." in self.root.parts or self.root == self.root.parent:
            raise ValueError("A local catalog requires an explicit absolute root.")
        return self


class ResourcePin(ConfigModel):
    path: str
    sha256: Digest


class RevisionPin(ResourcePin):
    source: StableId
    kind: Kind
    identity: DefinitionRef
    resources: Items[ResourcePin] = ()

    @model_validator(mode="after")
    def check_resources(self) -> Self:
        resource_path(self.path)
        paths = [resource_path(r.path) for r in self.resources]
        if self.resources and self.kind != "skill":
            raise ValueError("Companion resources require an Agent Skill package.")
        if len(set(paths)) != len(paths) or PurePosixPath("SKILL.md") in paths:
            raise ValueError("A Skill resource requires its own distinct package path.")
        object.__setattr__(self, "resources", tuple(sorted(self.resources, key=lambda r: r.path)))
        return self


@dataclass(frozen=True)
class RegistryResolution:
    audience: RegistryAudience
    ordered: tuple[RevisionPin, ...]
    omitted_optional: tuple[tuple[str, DefinitionRef], ...]
    digest: str
    power: PowerResolution | None = None


@dataclass(frozen=True)
class _Edge:
    kind: Kind
    identity: DefinitionRef
    required: bool = True


class _Reader:
    def __init__(self) -> None:
        self.remaining = 16 * 1024 * 1024

    def read(self, fd: int, path: PurePosixPath, digest: str, limit: int) -> bytes:
        with open_registry_file(fd, path, min(limit, self.remaining)) as stream:
            raw = read_bounded(stream, min(limit, self.remaining))
        self.remaining -= len(raw)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise RegistryError("Local bytes differ from the selected immutable digest.")
        return raw

    def dependencies(
        self, origin: CatalogSource, pin: RevisionPin
    ) -> tuple[list[_Edge], PowerManifest | None]:
        path = resource_path(pin.path)
        with open_registry_root(origin.root) as fd:
            raw = self.read(fd, path, pin.sha256, MANIFEST_LIMIT)
            if pin.kind == "skill":
                if path.name != "SKILL.md" or path.parent.name != pin.identity.id:
                    raise RegistryError(
                        "A pinned Skill must name its exact directory and SKILL.md."
                    )
                buffer = BytesIO(raw)
                _frontmatter(buffer, pin.identity.id)
                try:
                    referenced = set(referenced_resources(buffer.read().decode("utf-8")))
                except UnicodeError:
                    raise RegistryError("Skill instructions must be valid UTF-8.") from None
                if not referenced <= {resource_path(r.path) for r in pin.resources}:
                    raise RegistryError("A Skill references a resource with no reviewed pin.")
                for item in pin.resources:
                    self.read(
                        fd, path.parent / resource_path(item.path), item.sha256, 2 * 1024 * 1024
                    )
                return [], None
        if pin.kind not in ("role", "team", "power"):
            # Opaque Power components are byte-identified declarations only.
            return [], None
        if path.suffix not in (".yaml", ".yml", ".json"):
            raise RegistryError("Unsupported definition format.")
        is_json = path.suffix == ".json"
        definition: AgentRole | TeamTemplate | PowerManifest
        if pin.kind == "role":
            definition = decode_definition(raw, AgentRole, label="role", as_json=is_json)
            edges = [_Edge("skill", ref) for ref in definition.skills]
        elif pin.kind == "team":
            definition = decode_definition(raw, TeamTemplate, label="team", as_json=is_json)
            edges = [_Edge("role", slot.role) for slot in definition.members]
        else:
            definition = decode_definition(raw, PowerManifest, label="Power", as_json=is_json)
            edges = [_Edge("power", ref) for ref in definition.dependencies]
            edges.extend(_Edge(c.kind, c.ref, c.required) for c in definition.components)
        if definition.identity != pin.identity:
            raise RegistryError("Definition identity differs from its reviewed source revision.")
        return edges, definition if isinstance(definition, PowerManifest) else None


# A shared source cannot acquire a narrower dependency from the requesting user's workspace.
_ALLOWED_SOURCES: dict[Visibility, frozenset[str]] = {
    "public": frozenset({"public"}),
    "organization": frozenset({"public", "organization"}),
    "user": frozenset({"public", "organization", "user"}),
    "project": frozenset({"public", "organization", "user", "project"}),
}


def resolve_local_registry(
    audience: RegistryAudience,
    sources: tuple[CatalogSource, ...],
    pins: tuple[RevisionPin, ...],
    *,
    root: RevisionPin,
) -> RegistryResolution:
    """Resolve the explicit root under exact source, namespace, scope, revision and byte pins."""
    if len(sources) > 64 or len(pins) > 128:
        raise RegistryError("The reviewed source or revision inventory exceeds its bound.")
    origins = {s.id: s for s in sources}
    if len(origins) != len(sources):
        raise RegistryError("Duplicate registry source identity.")
    # Compare visible names portably without opening a different tenant's directories.
    # No selected file open follows links. One source cannot include another source tree.
    roots: list[PurePosixPath] = []
    for source in sources:
        name = PurePosixPath(normalize("NFC", source.root.as_posix()).casefold())
        if any(name.is_relative_to(prior) or prior.is_relative_to(name) for prior in roots):
            raise RegistryError("Catalog source roots overlap; select disjoint local sources.")
        roots.append(name)
    if root not in pins:
        raise RegistryError("The root requires an exact reviewed revision pin.")
    candidates: dict[tuple[Kind, DefinitionRef], list[RevisionPin]] = {}
    for pin in pins:
        origin = origins.get(pin.source)
        if origin is None or not origin.visible(audience):
            continue
        if origin.namespace != pin.identity.namespace:
            raise RegistryError("Definition namespace differs from its approved source.")
        candidates.setdefault((pin.kind, pin.identity), []).append(pin)
    reader = _Reader()
    ordered: list[RevisionPin] = []
    visited: set[RevisionPin] = set()
    active: set[RevisionPin] = set()
    versions: dict[tuple[Kind, str, str], RevisionPin] = {}
    powers: list[PowerManifest] = []
    omitted: set[tuple[str, DefinitionRef]] = set()

    def visit(pin: RevisionPin) -> None:
        origin = origins.get(pin.source)
        if origin is None or not origin.visible(audience):
            raise RegistryError("The revision is absent from the authorized registry scope.")
        if pin in visited:
            return
        if pin in active:
            raise RegistryError("The selected definitions contain a dependency cycle.")
        key = (pin.kind, pin.identity.namespace, pin.identity.id)
        if versions.setdefault(key, pin) != pin:
            raise RegistryError("Conflicting sources or versions in the resolved dependency graph.")
        active.add(pin)
        edges, manifest = reader.dependencies(origin, pin)
        if manifest is not None:
            powers.append(manifest)
        for edge in sorted(edges, key=lambda e: (e.kind, e.identity.key)):
            matches = candidates.get((edge.kind, edge.identity), [])
            if not matches and not edge.required:
                omitted.add((edge.kind, edge.identity))
                continue
            if len(matches) != 1:
                raise RegistryError("A dependency needs one unambiguous exact source pin.")
            child = matches[0]
            child_source = origins[child.source]
            if child_source.visibility not in _ALLOWED_SOURCES[origin.visibility] or (
                child.identity.namespace == pin.identity.namespace and pin.source != child.source
            ):
                raise RegistryError(
                    "Dependency source scope cannot override the selected namespace."
                )
            visit(child)
        active.remove(pin)
        visited.add(pin)
        ordered.append(pin)

    visit(root)
    power = None
    if root.kind == "power":
        power = resolve_power_graph(
            root.identity,
            powers,
            available_components={
                (c.kind, c.ref)
                for p in powers
                for c in p.components
                if (c.kind, c.ref) not in omitted
            },
        )
    payload = {
        "audience": audience.model_dump(),
        "sources": [
            origins[name].model_dump(exclude={"root"})
            for name in sorted({p.source for p in ordered})
        ],
        "ordered": [p.model_dump(mode="json") for p in ordered],
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return RegistryResolution(
        audience,
        tuple(ordered),
        tuple(sorted(omitted, key=lambda k: (k[0], k[1].key))),
        digest,
        power,
    )
