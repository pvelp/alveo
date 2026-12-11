"""Compile inert role and team previews for both the CLI and agent callers."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, JsonValue, ValidationError

from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import AgentRole, DefinitionRef, Items, SchemaV1, TeamTemplate
from alveo.learning.sanitize import credential_shaped_text
from alveo.registry._local import (
    MANIFEST_LIMIT,
    RegistryError,
    decode_definition,
    open_registry_file,
    open_registry_root,
    read_bounded,
    resource_path,
)
from alveo.registry.catalog import load_builtin_catalog
from alveo.registry.resolution import (
    CatalogSource,
    Kind,
    RegistryAudience,
    RevisionPin,
    Visibility,
    resolve_local_registry,
)

type Definition = AgentRole | TeamTemplate
type AuthoringKind = Literal["role", "team"]
type DefinitionKey = tuple[Kind, DefinitionRef]
_RESERVED = {"identity", "schema_version"}
_ROLE_LISTS = frozenset(AgentRole.model_fields) - _RESERVED - {"mission"}
_TEAM_LISTS = frozenset({"collaboration", "review_gates"})


class DefinitionDraft(ConfigModel):
    kind: AuthoringKind
    identity: DefinitionRef
    extends: Items[DefinitionRef] = ()
    fields: Annotated[dict[str, JsonValue], Field(max_length=32)]


class AuthoringProposal(ConfigModel):
    schema_version: SchemaV1
    definitions: Annotated[Items[DefinitionDraft], Field(min_length=1)]


class AuthoringSource(ConfigModel):
    id: StableId
    namespace: StableId
    visibility: Visibility
    root: str
    tenant: StableId | None = None
    project: StableId | None = None
    user: StableId | None = None

    def to_catalog(self, root: Path) -> CatalogSource:
        return CatalogSource(
            **self.model_dump(exclude={"root"}), root=root.absolute() / resource_path(self.root)
        )


class AuthoringCatalog(ConfigModel):
    """Owner-selected source inventory supplied separately from draft input."""

    schema_version: SchemaV1
    audience: RegistryAudience
    sources: Items[AuthoringSource]
    pins: Annotated[tuple[RevisionPin, ...], Field(max_length=128, strict=False)]


def _hash(value: object) -> str:
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def _read(root: Path, file: str) -> bytes:
    path = resource_path(file)
    if path.suffix not in {".json", ".yaml", ".yml"}:
        raise RegistryError("Select a JSON or YAML authoring document.")
    with (
        open_registry_root(root) as directory,
        open_registry_file(directory, path, MANIFEST_LIMIT) as stream,
    ):
        return read_bounded(stream, MANIFEST_LIMIT)


def _load[T: ConfigModel](root: Path, file: str, model: type[T], label: str) -> T:
    return decode_definition(_read(root, file), model, label=label, as_json=file.endswith(".json"))


@dataclass(frozen=True, slots=True)
class _PreviewDefinition:
    kind: AuthoringKind
    definition: Definition
    extends: tuple[DefinitionRef, ...]
    missing_capabilities: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        content = self.definition.model_dump(mode="json")
        return {
            "kind": self.kind,
            "definition": content,
            "definition_sha256": _hash(content),
            "extends": [base.model_dump(mode="json") for base in self.extends],
            "missing_capabilities": list(self.missing_capabilities),
        }


@dataclass(frozen=True, slots=True)
class RegistryAuthoringPreview:
    definitions: tuple[_PreviewDefinition, ...]
    reviewed_dependencies: tuple[tuple[str, DefinitionRef, str, str], ...]
    local_resolutions: tuple[str, ...]

    @property
    def status(self) -> Literal["preview", "blocked"]:
        return (
            "blocked" if any(item.missing_capabilities for item in self.definitions) else "preview"
        )

    def _payload(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "status": self.status,
            "definitions": [item.to_dict() for item in self.definitions],
            "reviewed_dependencies": [
                {
                    "kind": kind,
                    "identity": ref.model_dump(mode="json"),
                    "source": source,
                    "sha256": digest,
                }
                for kind, ref, source, digest in self.reviewed_dependencies
            ],
            "local_resolutions": list(self.local_resolutions),
            "granted_permissions": [],
        }

    @property
    def digest(self) -> str:
        return _hash(self._payload())

    def to_dict(self) -> dict[str, object]:
        payload = self._payload()
        return {**payload, "digest": _hash(payload)}


def _ordered_unique(values: list[JsonValue]) -> list[JsonValue]:
    return list({_hash(item): item for item in values}.values())


def _contains_credentials(value: JsonValue) -> bool:
    if isinstance(value, str):
        return credential_shaped_text(value)
    if isinstance(value, list):
        return any(_contains_credentials(item) for item in value)
    if isinstance(value, dict):
        return any(_contains_credentials(item) for item in value.values())
    return False


def _inherit(draft: DefinitionDraft, parents: tuple[Definition, ...]) -> Definition:
    model = AgentRole if draft.kind == "role" else TeamTemplate
    unknown = draft.fields.keys() - (model.model_fields.keys() - _RESERVED)
    if unknown:
        raise RegistryError("The authoring proposal contains an unknown or protected field.")
    fields = dict(draft.fields)
    inherited = [parent.model_dump(mode="json", exclude=_RESERVED) for parent in parents]
    lists = _ROLE_LISTS if draft.kind == "role" else _TEAM_LISTS
    for name in sorted(model.model_fields.keys() - _RESERVED):
        if not inherited:
            break
        values = [parent[name] for parent in inherited]
        if name in lists:
            combined = _ordered_unique([value for parent in values for value in parent])
            if name in fields:
                supplied = fields[name]
                if name in {"prohibited_actions", "review_gates"} and (
                    not isinstance(supplied, list) or not all(item in supplied for item in combined)
                ):
                    raise RegistryError(
                        "An inherited prohibition or review gate cannot be removed."
                    )
            else:
                fields[name] = combined
        elif name in {"max_parallel_agents", "max_total_agents"}:
            limit = min(values)
            if name in fields and (type(fields[name]) is not int or fields[name] > limit):
                raise RegistryError("An inherited team concurrency or total limit cannot increase.")
            fields.setdefault(name, limit)
        elif name == "review_policy":
            if len(set(values)) != 1:
                raise RegistryError("The parents have incompatible review policies.")
            required = values[0]
            if fields.setdefault(name, required) != required:
                review = "human review" if required == "human" else "independent-agent review"
                raise RegistryError(f"The inherited {review} requirement cannot be replaced.")
        elif name == "mode":
            if len(set(values)) != 1:
                raise RegistryError("The parents have incompatible team modes.")
            if fields.setdefault(name, values[0]) != values[0]:
                raise RegistryError("The inherited team mode cannot be replaced.")
        elif name == "members":
            by_slot: dict[str, JsonValue] = {}
            for parent in values:
                for slot in parent:
                    if by_slot.setdefault(slot["id"], slot) != slot:
                        raise RegistryError("Conflicting inherited team slot definitions.")
            fields.setdefault(name, list(by_slot.values()))
        elif name not in fields:
            if any(value != values[0] for value in values):
                raise RegistryError(f"Conflicting inherited {name}. Select an explicit value.")
            fields[name] = values[0]
    try:
        return model.model_validate({"schema_version": 1, "identity": draft.identity, **fields})
    except ValidationError as exc:
        names = ", ".join(sorted({str(error["loc"][0]) for error in exc.errors() if error["loc"]}))
        suffix = f" ({names})" if names else ""
        raise RegistryError(
            f"The compiled {draft.kind} violates its definition constraints{suffix}."
        ) from None


class _Compiler:
    def __init__(self, root: Path, proposal: AuthoringProposal, catalog: AuthoringCatalog | None):
        self.drafts = {(draft.kind, draft.identity): draft for draft in proposal.definitions}
        if len(self.drafts) != len(proposal.definitions):
            raise RegistryError("Duplicate proposed definition revision.")
        if any(ref.namespace == "alveo" for _, ref in self.drafts):
            raise RegistryError("A proposal cannot use the packaged ALVEO namespace.")
        builtin = load_builtin_catalog()
        self.builtin: dict[DefinitionKey, Definition] = {
            **{("role", role.identity): role for role in builtin.roles},
            **{("team", team.identity): team for team in builtin.teams},
        }
        self.catalog = catalog
        self.sources = tuple(item.to_catalog(root) for item in catalog.sources) if catalog else ()
        self.origins = {source.id: source for source in self.sources}
        if any(source.namespace == "alveo" for source in self.sources):
            raise RegistryError("A local source cannot use the packaged ALVEO namespace.")
        self.resolved: dict[DefinitionKey, Definition] = {}
        self.active: set[DefinitionKey] = set()
        self.pins_used: dict[DefinitionKey, tuple[str, str]] = {}
        self.checked: dict[DefinitionKey, RevisionPin] = {}
        self.local_resolutions: set[str] = set()
        self.versions: dict[tuple[Kind, str, str], DefinitionRef] = {}

    def _select(self, key: DefinitionKey) -> None:
        kind, ref = key
        if self.versions.setdefault((kind, ref.namespace, ref.id), ref) != ref:
            raise RegistryError("Conflicting definition versions in the authoring graph.")

    def _pin(self, key: DefinitionKey) -> RevisionPin:
        if key in self.checked:
            return self.checked[key]
        if self.catalog is None:
            raise RegistryError("A referenced dependency needs an exact reviewed definition.")
        available = [
            pin
            for pin in self.catalog.pins
            if (pin.kind, pin.identity) == key
            and pin.source in self.origins
            and self.origins[pin.source].visible(self.catalog.audience)
        ]
        if len(available) != 1:
            raise RegistryError("A referenced dependency needs an unambiguous exact reviewed pin.")
        pin = available[0]
        resolved = resolve_local_registry(
            self.catalog.audience, self.sources, self.catalog.pins, root=pin
        )
        self.local_resolutions.add(resolved.digest)
        for item in resolved.ordered:
            target = (item.kind, item.identity)
            self._select(target)
            binding = (item.source, item.sha256)
            if target in self.drafts or self.pins_used.setdefault(target, binding) != binding:
                raise RegistryError(
                    "A draft cannot replace a reviewed immutable registry revision."
                )
        self.checked[key] = pin
        return pin

    def _checked_draft(self, key: DefinitionKey, draft: DefinitionDraft) -> Definition:
        if len(set(draft.extends)) != len(draft.extends):
            raise RegistryError("Duplicate inheritance references.")
        if self.catalog and any(
            (pin.kind, pin.identity) == key
            and pin.source in self.origins
            and self.origins[pin.source].visible(self.catalog.audience)
            for pin in self.catalog.pins
        ):
            raise RegistryError("A draft cannot replace a reviewed immutable registry revision.")
        parents = tuple(
            self.definition((draft.kind, ref))
            for ref in sorted(draft.extends, key=lambda ref: ref.key)
        )
        return _inherit(draft, parents)

    def definition(self, key: DefinitionKey) -> Definition:
        self._select(key)
        if key in self.resolved:
            return self.resolved[key]
        if key in self.active:
            raise RegistryError("The definition inheritance contains a cycle.")
        self.active.add(key)
        definition: Definition
        if key in self.drafts:
            definition = self._checked_draft(key, self.drafts[key])
        elif key in self.builtin:
            definition = self.builtin[key]
            self.pins_used[key] = (
                "packaged-alveo",
                _hash(definition.model_dump(mode="json")),
            )
        else:
            pin = self._pin(key)
            raw = _read(self.origins[pin.source].root, pin.path)
            if hashlib.sha256(raw).hexdigest() != pin.sha256:
                raise RegistryError("Local bytes differ from the selected immutable digest.")
            definition = (
                decode_definition(raw, AgentRole, label="role", as_json=pin.path.endswith(".json"))
                if key[0] == "role"
                else decode_definition(
                    raw, TeamTemplate, label="team", as_json=pin.path.endswith(".json")
                )
            )
        if isinstance(definition, AgentRole):
            for skill in definition.skills:
                self._pin(("skill", skill))
        else:
            for slot in definition.members:
                self.definition(("role", slot.role))
        self.active.remove(key)
        self.resolved[key] = definition
        return definition

    def preview(self, capabilities: frozenset[str]) -> RegistryAuthoringPreview:
        records = []
        for (kind, ref), draft in sorted(
            self.drafts.items(), key=lambda item: (item[0][0], item[0][1].key)
        ):
            definition = self.definition((kind, ref))
            if _contains_credentials(definition.model_dump(mode="json")):
                raise RegistryError("Remove credential-shaped values from the definition.")
            roles = (
                (definition,)
                if isinstance(definition, AgentRole)
                else tuple(self.definition(("role", slot.role)) for slot in definition.members)
            )
            needed = {
                capability
                for role in roles
                if isinstance(role, AgentRole)
                for capability in role.capabilities
            }
            records.append(
                _PreviewDefinition(
                    draft.kind,
                    definition,
                    tuple(sorted(draft.extends, key=lambda base: base.key)),
                    tuple(sorted(needed - capabilities)),
                )
            )
        dependencies = tuple(
            (kind, ref, source, digest)
            for (kind, ref), (source, digest) in sorted(
                self.pins_used.items(), key=lambda item: (item[0][0], item[0][1].key)
            )
        )
        return RegistryAuthoringPreview(
            tuple(records), dependencies, tuple(sorted(self.local_resolutions))
        )


def compile_registry_authoring(
    root: Path,
    proposal: AuthoringProposal,
    *,
    catalog: AuthoringCatalog | None = None,
    capabilities: tuple[str, ...] = (),
) -> RegistryAuthoringPreview:
    """Compile the exact declarative proposal using a separate owner catalog and host inventory."""
    return _Compiler(root, proposal, catalog).preview(frozenset(capabilities))


def load_authoring_catalog(root: Path, file: str) -> AuthoringCatalog:
    """Read the owner-selected pin inventory independently of the proposed definition."""
    return _load(root, file, AuthoringCatalog, "owner authoring catalog")


def preview_registry_authoring(
    root: Path,
    file: str,
    *,
    catalog: str | None = None,
    capabilities: tuple[str, ...] = (),
) -> RegistryAuthoringPreview:
    """Read bounded owner-selected documents and call the shared pure preview compiler."""
    origin = load_authoring_catalog(root, catalog) if catalog else None
    proposal = _load(root, file, AuthoringProposal, "registry authoring proposal")
    return compile_registry_authoring(root, proposal, catalog=origin, capabilities=capabilities)
