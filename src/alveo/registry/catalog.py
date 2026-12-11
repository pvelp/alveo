"""Verified role, team and Power definitions bundled with the ALVEO wheel."""

import hashlib
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from io import BytesIO

from pydantic import Field

from alveo.config.models import ConfigModel
from alveo.domain.roles import AgentRole, DefinitionRef, Items, SchemaV1, TeamTemplate, Text
from alveo.domain.skills import ComponentKind, PowerManifest
from alveo.orchestration.workflow import load_template

from ._local import MANIFEST_LIMIT, RegistryError, decode_definition, read_bounded
from .powers import ComponentKey, PowerResolution, resolve_power_graph
from .skills import _frontmatter

_PACKAGE_NAMESPACE = "alveo"
_BOOTSTRAP_SKILL = DefinitionRef(
    namespace=_PACKAGE_NAMESPACE, id="alveo-bootstrap", version="1.0.0"
)


class _Roles(ConfigModel):
    schema_version: SchemaV1
    roles: Items[AgentRole] = Field(min_length=1)


class _Teams(ConfigModel):
    schema_version: SchemaV1
    teams: Items[TeamTemplate] = Field(min_length=1)


class _RoleExtension(ConfigModel):
    schema_version: SchemaV1
    identity: DefinitionRef
    role: DefinitionRef
    guidance: Text


@dataclass(frozen=True)
class BuiltinCatalog:
    roles: tuple[AgentRole, ...]
    teams: tuple[TeamTemplate, ...]


@dataclass(frozen=True, slots=True)
class BuiltinPowerComponent:
    kind: ComponentKind
    ref: DefinitionRef
    path: str
    sha256: str
    base_role: DefinitionRef | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "ref": self.ref.model_dump(mode="json"),
            "path": self.path,
            "sha256": self.sha256,
            "base_role": self.base_role.model_dump(mode="json") if self.base_role else None,
        }


@dataclass(frozen=True, slots=True)
class BuiltinPowerCatalog:
    powers: tuple[PowerManifest, ...]
    components: tuple[BuiltinPowerComponent, ...]
    previews: tuple[PowerResolution, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "powers": [
                {
                    **power.model_dump(mode="json"),
                    "requested_permissions": [
                        permission.model_dump(mode="json")
                        for permission in preview.requested_permissions
                    ],
                }
                for power, preview in zip(self.powers, self.previews, strict=True)
            ],
            "power_components": [component.to_dict() for component in self.components],
        }


def load_builtin_catalog() -> BuiltinCatalog:
    """Load packaged definitions and check that every role slot is backed by an exact revision."""
    root = files("alveo") / "catalog"
    with (root / "agents" / "core.json").open("rb") as stream:
        roles = decode_definition(
            read_bounded(stream, MANIFEST_LIMIT), _Roles, label="built-in roles", as_json=True
        ).roles
    with (root / "teams" / "core.json").open("rb") as stream:
        teams = decode_definition(
            read_bounded(stream, MANIFEST_LIMIT), _Teams, label="built-in teams", as_json=True
        ).teams

    role_refs = {role.identity for role in roles}
    if len(role_refs) != len(roles) or len({team.identity for team in teams}) != len(teams):
        raise RegistryError("The built-in catalog contains duplicate revisions.")
    if any(member.role not in role_refs for team in teams for member in team.members):
        raise RegistryError("A built-in team references a missing role revision.")
    return BuiltinCatalog(roles, teams)


def _read_packaged(root: Traversable, path: str) -> bytes:
    try:
        with root.joinpath(*path.split("/")).open("rb") as stream:
            return read_bounded(stream, MANIFEST_LIMIT)
    except OSError:
        raise RegistryError(f"Missing packaged Power resource {path}.") from None


def _verify_component(
    root: Traversable, key: ComponentKey, roles: set[DefinitionRef]
) -> BuiltinPowerComponent:
    kind, ref = key
    if ref.namespace != _PACKAGE_NAMESPACE:
        raise RegistryError("Packaged Power components must use the ALVEO namespace.")
    if kind == "workflow":
        workflow = load_template(ref.id)
        if ref.version != f"{workflow.revision}.0.0":
            raise RegistryError(f"Packaged workflow revision differs for {ref.id}.")
        path = f"catalog/workflows/{ref.id}.json"
        return BuiltinPowerComponent(kind, ref, path, workflow.source_digest)
    if kind == "role-extension":
        path = f"catalog/powers/role-extensions/{ref.id}.json"
        raw = _read_packaged(root, path)
        extension = decode_definition(
            raw, _RoleExtension, label="built-in role extension", as_json=True
        )
        if extension.identity != ref or extension.role not in roles:
            raise RegistryError(f"Packaged role extension has a mismatched revision for {ref.id}.")
        return BuiltinPowerComponent(
            kind, ref, path, hashlib.sha256(raw).hexdigest(), extension.role
        )
    if kind == "skill" and ref == _BOOTSTRAP_SKILL:
        path = f"catalog/skills/{ref.id}/SKILL.md"
        raw = _read_packaged(root, path)
        _frontmatter(BytesIO(raw), ref.id)
        return BuiltinPowerComponent(kind, ref, path, hashlib.sha256(raw).hexdigest())
    raise RegistryError(f"Unsupported packaged Power component {kind}/{ref.id}.")


def load_builtin_power_catalog() -> BuiltinPowerCatalog:
    """Validate the bundled Power graph and exact packaged components for inspection."""
    root = files("alveo")
    directory = root.joinpath("catalog", "powers")
    entries = sorted(item.name for item in directory.iterdir() if item.name.endswith(".json"))
    if not 1 <= len(entries) <= 64:
        raise RegistryError("The bundled Power inventory is empty or exceeds its size limit.")
    powers = []
    for name in entries:
        path = f"catalog/powers/{name}"
        power = decode_definition(
            _read_packaged(root, path), PowerManifest, label="built-in Power manifest", as_json=True
        )
        if (
            power.identity.namespace != _PACKAGE_NAMESPACE
            or name != f"{power.identity.id}.json"
            or power.trust != "review-required"
        ):
            raise RegistryError(f"Packaged Power identity or trust does not match {name}.")
        powers.append(power)
    keys = {(component.kind, component.ref) for power in powers for component in power.components}
    roles = {role.identity for role in load_builtin_catalog().roles}
    components = tuple(
        _verify_component(root, key, roles)
        for key in sorted(keys, key=lambda member: (member[0], member[1].key))
    )
    previews = tuple(
        resolve_power_graph(power.identity, powers, available_components=keys) for power in powers
    )
    return BuiltinPowerCatalog(tuple(powers), components, previews)
