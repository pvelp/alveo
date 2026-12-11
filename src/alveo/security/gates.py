"""Describe mandatory transition gates and record policy-permitted waivers."""

import hashlib
import json
from dataclasses import asdict, dataclass

from alveo.security.approvals import (
    ApprovalError,
    EffectAuthority,
    EffectIntent,
    _project_scope,
    _require_current_effect,
)
from alveo.security.authority import AuthorityRole, authorize_action
from alveo.security.policy import Action, Disposition, PolicyScope, Principal
from alveo.security.policy import GateKind as GateKind
from alveo.storage import EventInput, IdempotencyConflict, LocalEventStore, StoredEvent


@dataclass(frozen=True, slots=True, kw_only=True)
class GateRequirement:
    """A trusted gate definition bound to the exact effect being considered."""

    gate_id: str
    kind: GateKind
    intent: EffectIntent
    waiver_allowed: bool = False

    def __post_init__(self) -> None:
        if (
            not isinstance(self.kind, GateKind)
            or not self.gate_id
            or self.gate_id != self.gate_id.strip()
        ):
            raise ApprovalError("A gate requires a defined kind and an explicit ID.")


@dataclass(frozen=True, slots=True)
class GateWaiver:
    requirement: GateRequirement
    issuer: Principal
    reason: str
    event: StoredEvent


@dataclass(frozen=True, slots=True)
class GateCheck:
    """Trusted policy-selected requirement and the current result from its verification owner."""

    requirement: GateRequirement
    check_passed: bool = False
    waiver: GateWaiver | None = None


def require_transition_gates(
    journal: LocalEventStore, intent: EffectIntent, authority: EffectAuthority
) -> None:
    """Check all current prerequisites within the ledger's one-use human approval path."""
    for gate in _checked_requirements(intent, authority):
        requirement = gate.requirement
        decision = evaluate_gate(requirement, Disposition.ALLOW, check_passed=gate.check_passed)
        if decision is Disposition.DENY:
            raise ApprovalError("A required transition gate is blocked.")
        if requirement.kind is GateKind.OPTIONAL_CHECK and not gate.check_passed:
            if gate.waiver is None or not waiver_satisfies_gate(
                journal, gate.waiver, requirement, authority=authority
            ):
                raise ApprovalError("An unmet optional gate needs a recorded human waiver.")
        # Material gates remain pending until the calling ledger establishes the exact grant.


def required_gate_digest(intent: EffectIntent, authority: EffectAuthority) -> str:
    """Identify the reviewed requirements independently of live checks and waiver outcomes."""
    requirements = sorted(
        (gate.requirement.gate_id, gate.requirement.kind.value, gate.requirement.waiver_allowed)
        for gate in _checked_requirements(intent, authority)
    )
    payload = json.dumps(
        ["owner-gate-policy-v1", requirements], ensure_ascii=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def _checked_requirements(
    intent: EffectIntent, authority: EffectAuthority
) -> tuple[GateCheck, ...]:
    try:
        declarations = authority.policy.effect_gates(intent.scope)
    except ValueError as exc:
        raise ApprovalError(str(exc)) from None
    selected = {
        decl.gate_id: GateRequirement(
            gate_id=decl.gate_id, kind=decl.kind, intent=intent, waiver_allowed=decl.waiver_allowed
        )
        for decl in declarations
    }
    observed: dict[str, GateCheck] = {}
    for gate in authority.gates:
        if not isinstance(gate, GateCheck) or not isinstance(gate.requirement, GateRequirement):
            raise ApprovalError("A trusted, typed transition gate is required.")
        requirement = gate.requirement
        if requirement.gate_id in observed or selected.get(requirement.gate_id) != requirement:
            raise ApprovalError("Transition gate conflicts with the trusted policy or effect.")
        observed[requirement.gate_id] = gate
    return tuple(
        observed.get(name, GateCheck(requirement)) for name, requirement in selected.items()
    )


def evaluate_gate(
    requirement: GateRequirement,
    disposition: Disposition,
    *,
    check_passed: bool = False,
) -> Disposition:
    """Report the gate requirement while retaining the effect's policy disposition.

    Trusted gate owners supply verified check results. Material transition gates
    direct the caller to validate a fresh, exact human approval.
    """
    if not isinstance(disposition, Disposition) or type(check_passed) is not bool:
        return Disposition.DENY
    if disposition is Disposition.DENY:
        return Disposition.DENY
    if requirement.kind in (GateKind.HARD_SECURITY_CONTROL, GateKind.INDEPENDENT_REVIEW):
        return disposition if check_passed else Disposition.DENY
    if requirement.kind is GateKind.OPTIONAL_CHECK and check_passed:
        return disposition
    return Disposition.NEEDS_APPROVAL


def record_waiver(
    journal: LocalEventStore,
    requirement: GateRequirement,
    *,
    issuer: Principal,
    authority: EffectAuthority,
    reason: str,
) -> GateWaiver:
    """Persist an authorized human waiver for a specifically waivable check."""
    expected = _authorized_waiver_event(requirement, issuer, authority, reason)
    try:
        stored = journal.append(_project_scope(requirement.intent), expected)
    except IdempotencyConflict as exc:
        raise ApprovalError("A different waiver already exists for this gate and effect.") from exc
    return GateWaiver(requirement, issuer, reason, stored)


def waiver_satisfies_gate(
    journal: LocalEventStore,
    waiver: GateWaiver,
    requirement: GateRequirement,
    *,
    authority: EffectAuthority,
) -> bool:
    """Verify recorded waiver provenance against the current exact gate and policy."""
    if waiver.requirement != requirement:
        return False
    try:
        expected = _authorized_waiver_event(requirement, waiver.issuer, authority, waiver.reason)
    except ApprovalError:
        return False
    stored = journal.get_event(_project_scope(requirement.intent), expected.event_id)
    return (
        stored is not None
        and stored == waiver.event
        and stored.kind == expected.kind
        and stored.actor_id == expected.actor_id
        and stored.correlation_id == expected.correlation_id
        and json.loads(stored.payload_json) == expected.payload
    )


def _authorized_waiver_event(
    requirement: GateRequirement,
    issuer: Principal,
    authority: EffectAuthority,
    reason: str,
) -> EventInput:
    if requirement.kind is not GateKind.OPTIONAL_CHECK or requirement.waiver_allowed is not True:
        raise ApprovalError("This gate cannot be waived.")
    if not reason.strip():
        raise ApprovalError("A waiver requires a reason.")
    intent = requirement.intent
    _require_current_effect(intent, intent.scope.principal, authority)
    if requirement not in tuple(
        check.requirement for check in _checked_requirements(intent, authority)
    ):
        raise ApprovalError("This waiver does not match an owner-policy gate.")
    action = Action(capability="gate", operation="waive")
    decision = authorize_action(
        issuer,
        PolicyScope(issuer, authority.resource, action),
        authority.resource,
        action,
        AuthorityRole.HUMAN_APPROVER,
        authority.roster,
        authority.policy,
    )
    if decision.disposition is not Disposition.ALLOW:
        raise ApprovalError("Current policy or role denies a waiver for this effect.")
    identity = json.dumps([intent.effect_key, requirement.gate_id]).encode("utf-8")
    return EventInput(
        event_id=f"gate-waiver-{hashlib.sha256(identity).hexdigest()}",
        actor_id=issuer.actor_id,
        kind="gate.waived",
        correlation_id=intent.effect_key,
        payload={"gate": asdict(requirement), "reason": reason},
    )
