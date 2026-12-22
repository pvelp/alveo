"""Verified role, team and Power definitions bundled with the ALVEO wheel."""

import hashlib
import json
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from io import BytesIO

from pydantic import Field

from alveo.config.models import ConfigModel, TeamConfig
from alveo.domain.roles import AgentRole, DefinitionRef, Items, SchemaV1, TeamTemplate, Text
from alveo.domain.skills import ComponentKind, PowerManifest
from alveo.orchestration.workflow import load_template

from ._local import MANIFEST_LIMIT, RegistryError, decode_definition, read_bounded
from .powers import ComponentKey, PowerResolution, resolve_power_graph
from .skills import _frontmatter

_PACKAGE_NAMESPACE = "alveo"
_BOOTSTRAP_SKILL = DefinitionRef(
    namespace=_PACKAGE_NAMESPACE, id="alveo-bootstrap", version="1.0.1"
)

# Exact portable views exercised in tests/integration/test_team_library.py, including
# the shared setup Skill. Requalify changed presets before updating their pins.
_TESTED_TEAMS = {
    "software-engineering": "82f527ec3b885b908af0a67a81fd8817e267b1759d1dc3f3245cdc035c38f601",
    "secure-engineering": "fc71c23fa36776ba60e3840b80412e28b3c01ac6a985f8f43ee998eb32f97000",
    "security-research": "c8d2e6156e8915b7219c0efde969d8507d13d794bfb5d93f4889f14fa5b6123f",
    "content-production": "e40cc0f1df39643ae8480c1bf55fdb81acdaa5880b09b0a4ba09c2be8c1a6a50",
    "business-product-research": "721ff50aa8cd2fe4ff9e4af9d5c888e0c634813da2b0767161aa5b61cebd4241",
    "personal-finance-solo": "56163de223fbd609660e84808457f9a6598651f4f3b1317aba9477dc1bb72498",
}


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

    def library_team(self, name: str) -> dict[str, object]:
        """Only offer tested presets. The current set needs no additional role Skills."""
        view = self.portable_team(name)
        view["setup_skill"] = _setup_skill()
        encoded = json.dumps(view, sort_keys=True, separators=(",", ":")).encode()
        digest = hashlib.sha256(encoded).hexdigest()
        if digest != _TESTED_TEAMS.get(name):
            raise RegistryError("This team or its prerequisites differ from the tested revision.")
        return {**view, "configuration_sha256": digest}

    def library(self, query: str) -> dict[str, object]:
        """Filter installed package metadata without inspecting the caller's project."""
        matches = []
        for team in self.teams:
            name = team.identity.id
            roles = [member.role.id for member in team.members]
            if name not in _TESTED_TEAMS or not any(
                query.casefold() in field.casefold() for field in (name, team.mission, *roles)
            ):
                continue
            view = self.library_team(name)
            matches.append(
                {
                    "template": view["template"],
                    "mission": team.mission,
                    "roles": roles,
                    "configuration_sha256": view["configuration_sha256"],
                }
            )
        return {"source": "alveo-cli", "setup_skill": _setup_skill(), "teams": matches}

    def portable_team(self, name: str) -> dict[str, object]:
        """Return a bootstrap team fragment and its packaged prerequisites."""
        # Bootstrap also loads this catalog when it previews a project.
        from alveo.bootstrap.team import _packaged_team, definition_digest

        team = _packaged_team(self, name)
        if team is None:
            raise RegistryError("Unknown packaged team. Choose an ID from alveo registry catalog.")
        settings = TeamConfig(
            template=team.identity.id,
            mode=team.mode,
            max_parallel_agents=team.max_parallel_agents,
            max_total_agents=team.max_total_agents,
        )
        roles = {role.identity: role for role in self.roles}
        members = []
        for member in team.members:
            role = roles[member.role]
            members.append(
                {
                    **member.model_dump(mode="json"),
                    "role_sha256": definition_digest(role),
                    "skills": [skill.model_dump(mode="json") for skill in role.skills],
                    "prerequisites": role.model_dump(
                        mode="json", include={"inputs", "capabilities"}
                    ),
                }
            )
        return {
            "team": settings.model_dump(mode="json", exclude_unset=True),
            "template": team.identity.model_dump(mode="json"),
            "template_sha256": definition_digest(team),
            "mission": team.mission,
            "review_policy": team.review_policy,
            "review_gates": team.review_gates,
            "members": members,
            "workflow": load_template(team.default_workflow).to_dict(),
            "granted_permissions": [],
        }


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
        role_bytes = read_bounded(stream, MANIFEST_LIMIT)
    with (root / "teams" / "core.json").open("rb") as stream:
        team_bytes = read_bounded(stream, MANIFEST_LIMIT)
    # Keep Pydantic's mutable field sets private, even for frozen definitions.
    return deepcopy(_decode_catalog(role_bytes, team_bytes))


@lru_cache(maxsize=1)
def _decode_catalog(role_bytes: bytes, team_bytes: bytes) -> BuiltinCatalog:
    """Reuse only decoding of identical package bytes. Never cache project policy."""
    roles = decode_definition(role_bytes, _Roles, label="built-in roles", as_json=True).roles
    teams = decode_definition(team_bytes, _Teams, label="built-in teams", as_json=True).teams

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


def _setup_skill() -> dict[str, object]:
    return _verify_component(files("alveo"), ("skill", _BOOTSTRAP_SKILL), set()).to_dict()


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
