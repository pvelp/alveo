"""Pure evaluation of a trusted policy snapshot for one exact request."""

from dataclasses import dataclass
from enum import StrEnum


class PolicyLayer(StrEnum):
    PLATFORM = "platform"
    USER_ORG = "user_org"
    PROJECT = "project"
    ROLE = "role"
    SKILLS_POWERS = "skills_powers"
    TASK = "task"


class Disposition(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    NEEDS_APPROVAL = "needs_approval"


class DecisionReason(StrEnum):
    INVALID_POLICY = "invalid_policy"
    INVALID_SCOPE = "invalid_scope"
    SCOPE_MISMATCH = "scope_mismatch"
    EXPLICIT_DENY = "explicit_deny"
    MISSING_PERMISSION = "missing_permission"
    APPROVAL_REQUIRED = "approval_required"
    PERMITTED = "permitted"


@dataclass(frozen=True, slots=True, kw_only=True)
class Principal:
    """A principal resolved and project-scoped by the trusted caller."""

    actor_id: str
    tenant_id: str
    project_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Resource:
    tenant_id: str
    project_id: str
    object_id: str
    version: str
    audience: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Action:
    capability: str
    operation: str


@dataclass(frozen=True, slots=True)
class PolicyScope:
    principal: Principal
    resource: Resource
    action: Action


class GateKind(StrEnum):
    DANGEROUS_ACTION = "dangerous-action"
    NORM_CHANGE = "norm-change"
    REQUIREMENT_CHANGE = "requirement-change"
    CONTRACT_CHANGE = "contract-change"
    TEAM_EXPANSION = "team-expansion"
    RIGHTS_EXPANSION = "rights-expansion"
    EXTERNAL_WRITE = "external-write"
    PUBLICATION = "publication"
    INDEPENDENT_REVIEW = "independent-review"
    HARD_SECURITY_CONTROL = "hard-security-control"
    OPTIONAL_CHECK = "optional-check"


@dataclass(frozen=True, slots=True)
class GateDeclaration:
    """A trusted policy requirement; its check result is resolved separately."""

    gate_id: str
    kind: GateKind
    waiver_allowed: bool = False

    def __post_init__(self) -> None:
        if (
            not _is_identifier(self.gate_id)
            or not isinstance(self.kind, GateKind)
            or type(self.waiver_allowed) is not bool
            or (self.waiver_allowed and self.kind is not GateKind.OPTIONAL_CHECK)
        ):
            raise ValueError("Invalid policy gate declaration.")


@dataclass(frozen=True, slots=True)
class PolicyRule:
    rule_id: str
    scope: PolicyScope
    disposition: Disposition
    required_gates: tuple[GateDeclaration, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyContext:
    """An immutable snapshot assembled by trusted policy code for this task."""

    revision: str
    platform: tuple[PolicyRule, ...] = ()
    user_org: tuple[PolicyRule, ...] = ()
    project: tuple[PolicyRule, ...] = ()
    role: tuple[PolicyRule, ...] = ()
    skills_powers: tuple[PolicyRule, ...] = ()
    task: tuple[PolicyRule, ...] = ()

    def effect_gates(self, scope: PolicyScope) -> tuple[GateDeclaration, ...]:
        """Union requirements across exact permitting rules; require owner classification."""
        declared: dict[str, GateDeclaration] = {}
        owner_classified = False
        for layer, rules in self._layers():
            for rule in rules:
                if (
                    rule.scope != scope
                    or rule.disposition is Disposition.DENY
                    or rule.required_gates is None
                ):
                    continue
                if not isinstance(rule.required_gates, tuple):
                    raise ValueError("Immutable policy gate declarations are required.")
                owner_classified |= layer is PolicyLayer.USER_ORG
                for item in rule.required_gates:
                    if (
                        not isinstance(item, GateDeclaration)
                        or declared.setdefault(item.gate_id, item) != item
                    ):
                        raise ValueError("Conflicting or invalid policy gate declarations.")
        if not owner_classified:
            raise ValueError("Missing explicit owner effect gate policy.")
        return tuple(declared[name] for name in sorted(declared))

    def _layers(self) -> tuple[tuple[PolicyLayer, tuple[PolicyRule, ...]], ...]:
        return (
            (PolicyLayer.PLATFORM, self.platform),
            (PolicyLayer.USER_ORG, self.user_org),
            (PolicyLayer.PROJECT, self.project),
            (PolicyLayer.ROLE, self.role),
            (PolicyLayer.SKILLS_POWERS, self.skills_powers),
            (PolicyLayer.TASK, self.task),
        )


@dataclass(frozen=True, slots=True)
class RuleMatch:
    layer: PolicyLayer
    rule_id: str
    disposition: Disposition


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    disposition: Disposition
    reason: DecisionReason
    policy_revision: str
    matching_rules: tuple[RuleMatch, ...] = ()
    missing_layers: tuple[PolicyLayer, ...] = ()
    effective_scope: PolicyScope | None = None


def _is_identifier(value: str) -> bool:
    return isinstance(value, str) and value.isprintable() and bool(value) and value == value.strip()


def _scope_problem(
    principal: Principal,
    resource: Resource,
    action: Action,
) -> DecisionReason | None:
    if (
        not isinstance(principal, Principal)
        or not isinstance(resource, Resource)
        or not isinstance(action, Action)
    ):
        return DecisionReason.INVALID_SCOPE
    identifiers = (
        principal.actor_id,
        principal.tenant_id,
        principal.project_id,
        resource.tenant_id,
        resource.project_id,
        resource.object_id,
        resource.version,
        resource.audience,
        action.capability,
        action.operation,
    )
    if not all(map(_is_identifier, identifiers)):
        return DecisionReason.INVALID_SCOPE
    if (principal.tenant_id, principal.project_id) != (resource.tenant_id, resource.project_id):
        return DecisionReason.SCOPE_MISMATCH
    return None


def evaluate(
    principal: Principal,
    resource: Resource,
    action: Action,
    context: PolicyContext,
) -> Decision:
    """Intersect all six authority layers for the given exact request.

    The caller supplies authenticated identity, resolved resource identifiers,
    and the current policy snapshot selected through trusted configuration.
    Request data only selects an effect to evaluate. An approval requirement
    remains pending until the effect boundary validates a separate approval.
    """
    scope_problem = _scope_problem(principal, resource, action)
    if scope_problem is not None:
        return Decision(
            disposition=Disposition.DENY,
            reason=scope_problem,
            policy_revision=context.revision,
        )

    layers = context._layers()
    if (
        not _is_identifier(context.revision)
        or any(not isinstance(rules, tuple) for _, rules in layers)
        or any(
            not isinstance(rule, PolicyRule)
            or not _is_identifier(rule.rule_id)
            or not isinstance(rule.disposition, Disposition)
            or not isinstance(rule.scope, PolicyScope)
            or _scope_problem(rule.scope.principal, rule.scope.resource, rule.scope.action)
            is not None
            for _, rules in layers
            for rule in rules
        )
    ):
        return Decision(
            disposition=Disposition.DENY,
            reason=DecisionReason.INVALID_POLICY,
            policy_revision=context.revision,
        )

    scope = PolicyScope(principal, resource, action)
    matches = tuple(
        RuleMatch(layer, rule.rule_id, rule.disposition)
        for layer, rules in layers
        for rule in sorted(rules, key=lambda rule: (rule.rule_id, rule.disposition.value))
        if rule.scope == scope
    )
    permit_layers = {match.layer for match in matches if match.disposition is not Disposition.DENY}
    missing = tuple(layer for layer, _ in layers if layer not in permit_layers)
    dispositions = {match.disposition for match in matches}

    if Disposition.DENY in dispositions:
        disposition, reason = Disposition.DENY, DecisionReason.EXPLICIT_DENY
    elif missing:
        disposition, reason = Disposition.DENY, DecisionReason.MISSING_PERMISSION
    elif Disposition.NEEDS_APPROVAL in dispositions:
        disposition, reason = Disposition.NEEDS_APPROVAL, DecisionReason.APPROVAL_REQUIRED
    else:
        disposition, reason = Disposition.ALLOW, DecisionReason.PERMITTED

    return Decision(
        disposition=disposition,
        reason=reason,
        policy_revision=context.revision,
        matching_rules=matches,
        missing_layers=missing,
        effective_scope=scope if disposition is not Disposition.DENY else None,
    )
