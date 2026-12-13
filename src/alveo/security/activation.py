"""Broker one read-only local MCP operation against an installed Power generation."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from alveo.config.models import ConfigModel, CredentialRef, StableId
from alveo.domain.roles import DefinitionRef, PermissionRequest
from alveo.registry._local import decode_definition
from alveo.registry.lifecycle import Digest, RegistryGenerationRef, RegistryLifecycle, _digest
from alveo.registry.powers import ComponentKey, resolve_power_graph
from alveo.security.authority import AuthorityRole, AuthorityRoster, authorize_action
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyScope,
    Principal,
    Resource,
)

_DENIED = "Power activation requires a current, independently authorized local operation."
_READ = PermissionRequest(capability="mcp", operation="read", scope="component")


class PowerEndpoint(ConfigModel):
    """Trusted configuration for the local status tool. Packages cannot supply this binding."""

    component: DefinitionRef
    sha256: Digest
    server: StableId
    credential: CredentialRef


class _Request(ConfigModel):
    target: StableId


class _Result(_Request):
    status: Literal["open", "closed"]


@dataclass(frozen=True)
class PowerGrant:
    roster: AuthorityRoster
    policy: PolicyContext
    expires_at: datetime


@dataclass(frozen=True)
class PowerBroker:
    """The coordinator owns the actor, grant resolver, endpoint and local read adapter.

    No worker or package code is invoked. The fixed adapter handles a credential
    reference internally. Its return data is untrusted and cannot authorize a call.
    """

    registry: RegistryLifecycle
    generation: RegistryGenerationRef
    power: DefinitionRef
    actor: Principal
    current: Callable[[], PowerGrant | None]
    endpoint: PowerEndpoint
    read_local: Callable[[str, CredentialRef, str], bytes]

    def scope(self, target: str, permission: PermissionRequest = _READ) -> PolicyScope:
        version = _digest(
            [
                "power-local-status-v1",
                self.generation.model_dump(mode="json"),
                self.power.key,
                self.endpoint.model_dump(mode="json"),
                permission.scope,
            ]
        )
        return PolicyScope(
            self.actor,
            Resource(
                tenant_id=self.registry.audience.tenant,
                project_id=self.registry.audience.project,
                object_id=_Request(target=target).target,
                version=version,
                audience="local",
            ),
            Action(capability=permission.capability, operation=permission.operation),
        )

    def _permitted(self, grant: PowerGrant | None, scope: PolicyScope) -> bool:
        if (
            grant is None
            or grant.expires_at.utcoffset() is None
            or grant.expires_at <= datetime.now(UTC)
        ):
            return False
        decision = authorize_action(
            self.actor,
            scope,
            scope.resource,
            scope.action,
            AuthorityRole.EXECUTOR,
            grant.roster,
            grant.policy,
        )
        if decision.disposition is not Disposition.ALLOW:
            return False
        try:
            return not grant.policy.effect_gates(scope)
        except ValueError:
            return False

    def _check(
        self, target: str
    ) -> tuple[tuple[PermissionRequest, ...], tuple[PermissionRequest, ...], PowerGrant | None]:
        try:
            grant = self.current()
        except Exception:
            raise PermissionError(_DENIED) from None
        entry, power = self.registry.installed_power(self.generation, self.power)
        endpoint = self.endpoint
        if not any(
            pin.kind == "mcp"
            and pin.identity == endpoint.component
            and pin.sha256 == endpoint.sha256
            for pin in entry.closure
        ):
            raise PermissionError(_DENIED)
        available: set[ComponentKey] = {
            ("skill", pin.identity) for pin in entry.closure if pin.kind == "skill"
        }
        available.add(("mcp", endpoint.component))
        selected = resolve_power_graph(
            self.power,
            power.ordered,
            available_components=available,
            available_capabilities={"mcp"},
        )
        if not any(
            item.kind == "mcp"
            and item.ref == endpoint.component
            and _READ in item.permissions
            and item not in selected.omitted_optional
            for manifest in selected.ordered
            for item in manifest.components
        ):
            raise PermissionError(_DENIED)
        requested = selected.requested_permissions
        missing = tuple(
            item for item in requested if not self._permitted(grant, self.scope(target, item))
        )
        return requested, missing, grant

    def preview(self, target: str) -> dict[str, object]:
        requested, missing, _ = self._check(target)
        return {
            "requested_permissions": [item.model_dump(mode="json") for item in requested],
            "missing_permissions": [item.model_dump(mode="json") for item in missing],
        }

    def read_mcp(self, raw: bytes) -> dict[str, str]:
        if not isinstance(raw, bytes) or len(raw) > 1024:
            raise ValueError("Invalid MCP input.")
        request = decode_definition(raw, _Request, label="MCP input", as_json=True)
        _, missing, grant = self._check(request.target)
        if missing or grant is None:
            raise PermissionError(_DENIED)
        try:
            data = self.read_local(self.endpoint.server, self.endpoint.credential, request.target)
        except Exception:
            raise PermissionError(_DENIED) from None
        if not isinstance(data, bytes) or len(data) > 1024:
            raise ValueError("Invalid MCP output.")
        result = decode_definition(data, _Result, label="MCP output", as_json=True)
        if result.target != request.target:
            raise ValueError("MCP output differs from the requested object.")
        _, missing, current = self._check(request.target)
        if missing or current != grant:
            raise PermissionError(_DENIED)
        return {"target": result.target, "status": result.status}
