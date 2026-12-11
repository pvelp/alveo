"""Read-only validation and deterministic preview of version-pinned Power dependencies."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from itertools import islice
from pathlib import Path

from alveo.domain.roles import DefinitionRef, PermissionRequest
from alveo.domain.skills import ComponentKind, PowerComponent, PowerManifest

from ._local import (
    MANIFEST_LIMIT,
    RegistryError,
    decode_definition,
    open_registry_file,
    open_registry_root,
    read_bounded,
    resource_path,
)

_MAX_POWERS = 128
type ComponentKey = tuple[ComponentKind, DefinitionRef]


@dataclass(frozen=True)
class PowerResolution:
    ordered: tuple[PowerManifest, ...]
    requested_permissions: tuple[PermissionRequest, ...]
    omitted_optional: tuple[PowerComponent, ...]
    component_inventory_checked: bool
    capability_inventory_checked: bool
    plugin_api: int
    permission_ceiling_checked: bool


def load_power_manifest(root: Path, path: str = "power.yaml") -> PowerManifest:
    name = resource_path(path)
    if name.suffix not in {".yaml", ".yml", ".json"}:
        raise RegistryError("Power manifest must be YAML or JSON.")
    with (
        open_registry_root(root) as root_fd,
        open_registry_file(root_fd, name, MANIFEST_LIMIT) as stream,
    ):
        data = read_bounded(stream, MANIFEST_LIMIT)
    return decode_definition(
        data, PowerManifest, label="Power manifest", as_json=name.suffix == ".json"
    )


def resolve_power_graph(
    root: DefinitionRef,
    manifests: Iterable[PowerManifest],
    *,
    host_plugin_apis: Collection[int] = (1,),
    permitted_permissions: Collection[PermissionRequest] | None = None,
    available_components: Collection[ComponentKey] | None = None,
    available_capabilities: Collection[str] | None = None,
) -> PowerResolution:
    """Validate a reachable exact-version graph and report requests without granting authority."""
    # This compiler understands v1. A newer-only host cannot interpret its plan.
    if len(host_plugin_apis) > 64 or not any(type(v) is int and v == 1 for v in host_plugin_apis):
        raise RegistryError("Host and compiler have no common Power plugin API version.")
    powers: dict[DefinitionRef, PowerManifest] = {}
    for manifest in islice(manifests, _MAX_POWERS + 1):
        if manifest.identity in powers:
            raise RegistryError("Duplicate Power definition revision.")
        powers[manifest.identity] = manifest
    if len(powers) > _MAX_POWERS:
        raise RegistryError("Power graph exceeds the definition limit.")

    graph: TopologicalSorter[DefinitionRef] = TopologicalSorter()
    versions: dict[tuple[str, str], str] = {}
    pending = [root]
    while pending:
        identity = pending.pop()
        key = identity.namespace, identity.id
        if key in versions:
            if versions[key] != identity.version:
                raise RegistryError(
                    f"Conflicting Power revisions for {identity.namespace}/{identity.id}."
                )
            continue
        if identity not in powers:
            raise RegistryError(
                f"Missing Power revision {identity.namespace}/{identity.id}@{identity.version}."
            )
        versions[key] = identity.version
        dependencies = sorted(powers[identity].dependencies, key=lambda ref: ref.key)
        graph.add(identity, *dependencies)
        pending.extend(reversed(dependencies))
    try:
        ordered = tuple(powers[identity] for identity in graph.static_order())
    except CycleError:
        raise RegistryError("Power dependency graph contains a cycle.") from None

    omitted: list[PowerComponent] = []
    requests: set[PermissionRequest] = set()
    for power in ordered:
        if available_capabilities is not None and not set(power.capabilities).issubset(
            available_capabilities
        ):
            raise RegistryError(f"Missing required capability for Power {power.identity.id}.")
        if permitted_permissions is not None and not set(power.permissions).issubset(
            permitted_permissions
        ):
            raise RegistryError(f"Denied required Power permission for {power.identity.id}.")
        requests.update(power.permissions)
        for component in power.components:
            exists = (
                available_components is None
                or (component.kind, component.ref) in available_components
            )
            compatible = available_capabilities is None or set(component.capabilities).issubset(
                available_capabilities
            )
            permitted = permitted_permissions is None or set(component.permissions).issubset(
                permitted_permissions
            )
            if exists and compatible and permitted:
                requests.update(component.permissions)
            else:
                if component.required:
                    raise RegistryError(
                        f"Missing or incompatible required Power component {component.ref.id}."
                    )
                omitted.append(component)
    return PowerResolution(
        ordered,
        tuple(sorted(requests, key=lambda item: (item.capability, item.operation, item.scope))),
        tuple(omitted),
        available_components is not None,
        available_capabilities is not None,
        1,
        permitted_permissions is not None,
    )
