"""Trusted coordinator context for one live worker and a reviewed, exact role."""

import hashlib
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pydantic import Field

from alveo.bootstrap.project import _lock_project
from alveo.bootstrap.team import definition_digest
from alveo.config.models import ConfigModel
from alveo.domain.roles import AgentRole, DefinitionRef, SchemaV1
from alveo.orchestration.budget import DispatchBounds
from alveo.orchestration.packages import FrozenPackageInputs, InputRef, _digest
from alveo.orchestration.scheduler import DurableScheduler, LeaseToken
from alveo.registry.lifecycle import RegistryDefinitionRef, RegistryGenerationRef, RegistryLifecycle
from alveo.security.authority import AuthorityRole, authorize_action
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyLayer,
    PolicyScope,
    Principal,
    Resource,
)


class ContextError(ValueError):
    """The selected policy, task binding or requested byte allowance forbids this context."""


def context_scope(
    token: LeaseToken,
    role: AgentRole,
    *,
    skill: DefinitionRef | None = None,
    resource: str | None = None,
) -> PolicyScope:
    """Identify the exact release for an independent trusted policy resolver."""
    if resource is not None and skill is None:
        raise ContextError("A resource requires a selected Skill.")
    operation = "assemble"
    if skill is not None:
        operation = "instructions" if resource is None else "resource"
    revision = _digest(
        [
            token.package_digest,
            token.generation,
            definition_digest(role),
            skill.key if skill else None,
            resource,
        ]
    )
    return PolicyScope(
        token.worker,
        Resource(
            tenant_id=token.scope.tenant_id,
            project_id=token.scope.project_id,
            object_id=token.package_id,
            version=revision,
            audience="internal",
        ),
        Action(capability="context", operation=operation),
    )


class ContextSnapshot(ConfigModel):
    """Exact references plus reviewed role material. Only receipt() belongs in a log."""

    schema_version: SchemaV1 = 1
    lease: LeaseToken
    policy_revision: str
    precedence: tuple[str, ...]
    role: AgentRole = Field(repr=False)
    role_sha256: str
    feature: str
    task_id: str
    task_sha256: str
    refs: tuple[InputRef, ...] = Field(repr=False)
    registry: RegistryGenerationRef | None
    skills: tuple[RegistryDefinitionRef, ...]
    bounds: DispatchBounds
    budget_units: int
    timeout_seconds: int

    @property
    def size_bytes(self) -> int:
        return len(self.model_dump_json().encode())

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def receipt(self) -> dict[str, object]:
        return {
            "package_id": self.lease.package_id,
            "package_digest": self.lease.package_digest,
            "generation": self.lease.generation,
            "context_sha256": self.digest,
            "role_sha256": self.role_sha256,
            "task_sha256": self.task_sha256,
            "size_bytes": self.size_bytes,
        }


class ContextAssembler:
    """The coordinator supplies authentication, a live policy resolver and a trusted clock."""

    def __init__(
        self,
        scheduler: DurableScheduler,
        authenticated: Principal,
        policy: Callable[[], PolicyContext],
        clock: Callable[[], datetime],
    ) -> None:
        self.scheduler = scheduler
        self.authenticated = authenticated
        self.policy = policy
        self.clock = clock

    def _require(self, scope: PolicyScope, policy: PolicyContext) -> None:
        decision = authorize_action(
            self.authenticated,
            scope,
            scope.resource,
            scope.action,
            AuthorityRole.EXECUTOR,
            self.scheduler._roster,
            policy,
        )
        if decision.disposition != Disposition.ALLOW or any(
            rule.required_gates
            for _, rules in policy._layers()
            for rule in rules
            if rule.scope == scope
        ):
            raise ContextError("Context requires an unconditional permit from every policy layer.")

    def _inputs(
        self, token: LeaseToken, role: AgentRole, policy: PolicyContext
    ) -> FrozenPackageInputs:
        self._require(context_scope(token, role), policy)
        frozen = self.scheduler._context_inputs(token, self.authenticated, self.clock)
        if self.policy() != policy:
            raise ContextError("Context policy changed during assembly.")
        return frozen

    def assemble(self, token: LeaseToken, role: AgentRole, *, max_bytes: int) -> ContextSnapshot:
        """Keep mandatory obligations and unresolved references even at the smallest budget."""
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ContextError("Specify a positive context byte budget.")
        policy = self.policy()
        frozen = self._inputs(token, role, policy)
        binding = frozen.registry
        available = {item.identity: item for item in binding.skills} if binding else {}
        if any(skill not in available for skill in role.skills):
            raise ContextError("The role requires an unpinned Skill revision.")
        snapshot = ContextSnapshot(
            lease=token,
            policy_revision=policy.revision,
            precedence=tuple(layer.value for layer in PolicyLayer),
            role=role,
            role_sha256=definition_digest(role),
            feature=frozen.feature,
            task_id=frozen.task_id,
            task_sha256=frozen.task_sha256,
            refs=frozen.refs,
            registry=binding.generation if binding else None,
            skills=tuple(available[ref] for ref in dict.fromkeys(role.skills)),
            bounds=frozen.request.dispatch_bounds,
            budget_units=frozen.request.budget_units,
            timeout_seconds=frozen.request.timeout_seconds,
        )
        if snapshot.size_bytes > max_bytes:
            compact = role.model_copy(update={"examples": ()})
            snapshot = snapshot.model_copy(update={"role": compact})
        if snapshot.size_bytes > max_bytes:
            raise ContextError("Mandatory context exceeds the byte budget.")
        store = self.scheduler._store
        head = store.head_sequence(token.scope)
        self._inputs(token, role, policy)
        if snapshot.role != role:
            from alveo.orchestration.hook_lifecycle import receipt

            task = self.scheduler.inspect(token.package_id)
            if task is None or task.lease != token:
                raise ContextError("The live assignment changed during compaction.")
            store.append(
                token.scope,
                receipt(
                    token.scope,
                    frozen.registration_instance,
                    "context.compacted",
                    snapshot.digest,
                    task.package.run_id,
                ),
                expected_sequence=head,
            )
            self._inputs(token, role, policy)
        return snapshot

    def read_skill(
        self,
        token: LeaseToken,
        role: AgentRole,
        skill: DefinitionRef,
        *,
        resource: str | None = None,
        max_bytes: int,
    ) -> bytes:
        """Load a pinned Skill or resource as inert data under its own exact read permission."""
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ContextError("Specify a positive Skill byte budget.")
        if skill not in role.skills:
            raise ContextError("The selected Skill is outside this role.")
        policy = self.policy()
        self._require(context_scope(token, role, skill=skill, resource=resource), policy)
        frozen = self._inputs(token, role, policy)
        if frozen.registry is None:
            raise ContextError("This package has no pinned Skill generation.")
        root = Path(frozen.root)
        with _lock_project(root):
            registry = RegistryLifecycle(root, self.scheduler._store.location[0])
            data = registry._skill_bytes(frozen.registry.generation, skill, resource)
            if len(data) > max_bytes:
                raise ContextError("Selected Skill content exceeds the byte budget.")
            self._inputs(token, role, policy)
            return data
