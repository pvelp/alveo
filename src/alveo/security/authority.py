"""Bind policy evaluation to authenticated identity and current resources."""

from dataclasses import dataclass
from enum import StrEnum

from alveo.security.policy import (
    Action,
    Decision,
    Disposition,
    PolicyContext,
    PolicyScope,
    Principal,
    Resource,
    _is_identifier,
    evaluate,
)


class AuthorityRole(StrEnum):
    HUMAN_APPROVER = "human-approver"
    EXECUTOR = "executor"
    REVIEWER = "reviewer"
    COORDINATOR = "coordinator"
    RELEASE = "release"


class IdentityKind(StrEnum):
    HUMAN = "human"
    SERVICE = "service"


class AuthorityReason(StrEnum):
    IDENTITY = "identity"
    ROLE = "role"
    RESOURCE_OR_ACTION = "resource-or-action"
    POLICY = "policy"


@dataclass(frozen=True, slots=True)
class AuthorityAssignment:
    principal: Principal
    role: AuthorityRole
    identity_kind: IdentityKind


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorityRoster:
    """Project role assignments loaded from trusted identity configuration."""

    tenant_id: str
    project_id: str
    assignments: tuple[AuthorityAssignment, ...]

    def __post_init__(self) -> None:
        if not _is_identifier(self.tenant_id) or not _is_identifier(self.project_id):
            raise ValueError("A roster requires an explicit tenant and project.")
        # Snapshot mutable loader containers before validating assignments.
        object.__setattr__(self, "assignments", tuple(self.assignments))
        seen: set[str] = set()
        for assignment in self.assignments:
            if not isinstance(assignment, AuthorityAssignment) or not isinstance(
                assignment.principal, Principal
            ):
                raise ValueError("A roster requires typed principal assignments.")
            principal = assignment.principal
            if not _is_identifier(principal.actor_id):
                raise ValueError("An assignment requires an explicit actor identity.")
            if (principal.tenant_id, principal.project_id) != (self.tenant_id, self.project_id):
                raise ValueError("An authority assignment must belong to this project scope.")
            if principal.actor_id in seen:
                raise ValueError("An actor can hold only one authority role in a project.")
            if not isinstance(assignment.role, AuthorityRole) or not isinstance(
                assignment.identity_kind, IdentityKind
            ):
                raise ValueError(
                    "An authority assignment requires a defined role and identity kind."
                )
            if (
                assignment.role is AuthorityRole.HUMAN_APPROVER
                and assignment.identity_kind is not IdentityKind.HUMAN
            ):
                raise ValueError("An approver must be a human identity.")
            seen.add(principal.actor_id)

    def has_role(self, principal: Principal, role: AuthorityRole) -> bool:
        return any(
            assignment.principal == principal and assignment.role is role
            for assignment in self.assignments
        )


@dataclass(frozen=True, slots=True)
class AuthorityDecision:
    disposition: Disposition
    reason: AuthorityReason
    policy: Decision | None = None


def authorize_action(
    authenticated: Principal | None,
    requested: PolicyScope,
    current_resource: Resource,
    current_action: Action,
    required_role: AuthorityRole,
    roster: AuthorityRoster,
    policy: PolicyContext,
) -> AuthorityDecision:
    """Check a request using separately resolved identity, role, and current target."""
    if authenticated is None or authenticated != requested.principal:
        return AuthorityDecision(Disposition.DENY, AuthorityReason.IDENTITY)
    if not roster.has_role(authenticated, required_role):
        return AuthorityDecision(Disposition.DENY, AuthorityReason.ROLE)
    if current_resource != requested.resource or current_action != requested.action:
        return AuthorityDecision(Disposition.DENY, AuthorityReason.RESOURCE_OR_ACTION)
    decision = evaluate(authenticated, current_resource, current_action, policy)
    return AuthorityDecision(decision.disposition, AuthorityReason.POLICY, decision)
