"""Exact one-use approvals recorded in the trusted local effect journal."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from secrets import token_hex
from typing import TYPE_CHECKING

from alveo.security.authority import AuthorityRole, AuthorityRoster, authorize_action
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
)

if TYPE_CHECKING:
    from alveo.security.gates import GateCheck


_DIGEST = re.compile(r"[0-9a-f]{64}")
_NONCE = re.compile(r"[0-9a-f]{32}")
_CAS_ATTEMPTS = 4


class ApprovalError(ValueError):
    """The requested approval transition could not be established."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectIntent:
    scope: PolicyScope
    effect_key: str
    target_account: str
    payload_digest: str
    preview_digest: str
    context_revision: str
    policy_revision: str

    def __post_init__(self) -> None:
        for value in (
            self.effect_key,
            self.target_account,
            self.context_revision,
            self.policy_revision,
        ):
            _require_identifier(value)
        if not _DIGEST.fullmatch(self.payload_digest) or not _DIGEST.fullmatch(self.preview_digest):
            raise ApprovalError("Effect payload and displayed preview require SHA-256 digests.")


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectAuthority:
    """Current facts resolved by the authorization boundary through trusted inputs."""

    roster: AuthorityRoster
    policy: PolicyContext
    resource: Resource
    action: Action
    target_account: str
    context_revision: str
    execution_role: AuthorityRole = AuthorityRole.EXECUTOR
    gates: tuple[GateCheck, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.gates, tuple):
            raise ApprovalError("Effect authority requires an immutable gate snapshot.")
        if (
            self.execution_role is not AuthorityRole.EXECUTOR
            and self.execution_role is not AuthorityRole.RELEASE
        ):
            raise ApprovalError("An effect requires a dedicated execution or release role.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalGrant:
    issuer: Principal
    intent: EffectIntent
    issued_at: datetime
    expires_at: datetime
    nonce: str
    gate_requirements_sha256: str | None = None
    gate_policy_version: int | None = None

    def __post_init__(self) -> None:
        if self.gate_policy_version is not None and (
            type(self.gate_policy_version) is not int
            or self.gate_policy_version != 1
            or self.gate_requirements_sha256 is None
        ):
            raise ApprovalError("Unsupported approval gate policy version.")
        if not _NONCE.fullmatch(self.nonce):
            raise ApprovalError("An approval nonce requires 32 lowercase hexadecimal characters.")
        if _utc(self.expires_at) <= _utc(self.issued_at):
            raise ApprovalError("An approval must expire after issuance.")
        if self.gate_requirements_sha256 is not None and not _DIGEST.fullmatch(
            self.gate_requirements_sha256
        ):
            raise ApprovalError("Approval gate requirements require a SHA-256 digest.")


class ReservationOutcome(StrEnum):
    RESERVED = "reserved"
    RECORDED = "recorded"
    CONSUMED = "consumed"


@dataclass(frozen=True, slots=True)
class ReservationResult:
    """A journal result. Dispatch also requires a live, fenced effect claim."""

    outcome: ReservationOutcome
    event: StoredEvent


class ApprovalLedger:
    """Durably bind a human approval and reserve its exact effect once per scope."""

    def __init__(self, journal: LocalEventStore) -> None:
        self._journal = journal

    def issue(
        self,
        intent: EffectIntent,
        *,
        presented: EffectIntent,
        issuer: Principal,
        authority: EffectAuthority,
        issued_at: datetime,
        expires_at: datetime,
        nonce: str,
    ) -> ApprovalGrant:
        """Record a human's explicit confirmation of the displayed intent."""
        from alveo.security.gates import required_gate_digest

        if presented != intent:
            raise ApprovalError("The effect differs from the preview presented for approval.")
        _require_current_effect(intent, intent.scope.principal, authority)
        _require_administration(intent, issuer, "issue", AuthorityRole.HUMAN_APPROVER, authority)
        grant = ApprovalGrant(
            issuer=issuer,
            intent=intent,
            issued_at=issued_at,
            expires_at=expires_at,
            nonce=nonce,
            gate_requirements_sha256=required_gate_digest(intent, authority),
            gate_policy_version=1,
        )
        try:
            self._journal.append(_project_scope(intent), _issued_event(grant))
        except IdempotencyConflict as exc:
            raise ApprovalError("The approval nonce already names another grant.") from exc
        return grant

    def authorize_effect(
        self,
        intent: EffectIntent,
        principal: Principal,
        grant: ApprovalGrant,
        *,
        authority: EffectAuthority,
        now: datetime,
        dispatch_binding: dict[str, JsonValue] | None = None,
        verify_dispatch: Callable[[], None] | None = None,
    ) -> ReservationResult:
        """Reserve durable intent after the optional trusted verifier passes at the CAS head."""
        _require_live_grant(intent, principal, grant, authority, now)
        scope = _project_scope(intent)

        def reserve() -> EventInput | StoredEvent:
            self._require_issued(grant, scope)
            self._require_unrevoked(grant, scope)
            self._require_gates(grant, authority)
            if verify_dispatch is not None:
                verify_dispatch()
            existing = self._reservation(grant, scope)
            if existing is not None:
                _match_dispatch_binding(existing, dispatch_binding)
                consumed = self._journal.get_event(scope, _effect_id("consumed", intent))
                return consumed if consumed is not None else existing
            # Distinguish concurrent inserts from storage-level identical replay.
            payload: dict[str, JsonValue] = {
                "grant": grant.nonce,
                "intent": asdict(intent),
                "attempt": token_hex(16),
            }
            if dispatch_binding is not None:
                payload["dispatch_binding"] = dispatch_binding
            return EventInput(
                event_id=_effect_id("reserved", intent),
                actor_id=principal.actor_id,
                kind="effect.reserved",
                correlation_id=intent.effect_key,
                causation_id=_approval_id("issued", grant),
                payload=payload,
            )

        event, created = self._compare_and_append(scope, reserve)
        if created:
            return ReservationResult(ReservationOutcome.RESERVED, event)
        outcome = (
            ReservationOutcome.CONSUMED
            if event.kind == "effect.consumed"
            else ReservationOutcome.RECORDED
        )
        return ReservationResult(outcome, event)

    def check_reserved_effect(
        self,
        intent: EffectIntent,
        principal: Principal,
        grant: ApprovalGrant,
        *,
        dispatch_binding: dict[str, JsonValue],
        authority: EffectAuthority,
        now: datetime,
    ) -> StoredEvent:
        """Check reservation state for a claim committed at the caller's expected journal head."""
        _require_live_grant(intent, principal, grant, authority, now)
        scope = _project_scope(intent)
        self._require_issued(grant, scope)
        self._require_unrevoked(grant, scope)
        self._require_gates(grant, authority)
        reserved = self._reservation(grant, scope)
        if reserved is None:
            raise ApprovalError("The effect is missing a durable approval reservation.")
        _match_dispatch_binding(reserved, dispatch_binding)
        if self._journal.get_event(scope, _effect_id("consumed", intent)) is not None:
            raise ApprovalError("The effect approval was consumed.")
        return reserved

    def revoke(
        self,
        grant: ApprovalGrant,
        *,
        issuer: Principal,
        authority: EffectAuthority,
        now: datetime,
    ) -> StoredEvent:
        """Invalidate an unspent approval, including a queued reservation."""
        intent = grant.intent
        _require_administration(intent, issuer, "revoke", AuthorityRole.HUMAN_APPROVER, authority)
        revoked_at = _transition_time(grant, now)
        scope = _project_scope(intent)
        event_id = _approval_id("revoked", grant)

        def revoke_unspent() -> EventInput | StoredEvent:
            self._require_issued(grant, scope)
            existing = self._journal.get_event(scope, event_id)
            if existing is not None:
                return existing
            consumed = self._journal.get_event(scope, _effect_id("consumed", intent))
            if consumed is not None and _recorded_payload(consumed).get("grant") == grant.nonce:
                raise ApprovalError("A consumed approval cannot be revoked.")
            return EventInput(
                event_id=event_id,
                actor_id=issuer.actor_id,
                kind="approval.revoked",
                correlation_id=intent.effect_key,
                causation_id=_approval_id("issued", grant),
                payload={"grant": grant.nonce, "revoked_at": revoked_at},
            )

        return self._compare_and_append(scope, revoke_unspent)[0]

    def consume(
        self,
        grant: ApprovalGrant,
        *,
        coordinator: Principal,
        receipt_ref: str,
        authority: EffectAuthority,
        now: datetime,
    ) -> StoredEvent:
        """Record the trusted coordinator's confirmation of a receipt for a reserved effect."""
        intent = grant.intent
        _require_administration(
            intent,
            coordinator,
            "consume",
            AuthorityRole.COORDINATOR,
            authority,
        )
        _require_identifier(receipt_ref)
        confirmed_at = _transition_time(grant, now)
        scope = _project_scope(intent)
        event_id = _effect_id("consumed", intent)

        def consume_reserved() -> EventInput | StoredEvent:
            self._require_issued(grant, scope)
            reserved = self._reservation(grant, scope)
            if reserved is None:
                raise ApprovalError("An approval needs a reservation before it can be consumed.")
            if "dispatch_binding" in _recorded_payload(reserved):
                raise ApprovalError("A dispatch-bound receipt requires effect reconciliation.")
            self._require_unrevoked(grant, scope)
            existing = self._journal.get_event(scope, event_id)
            if existing is not None:
                if _recorded_payload(existing).get("receipt_ref") != receipt_ref:
                    raise ApprovalError("A different receipt already identifies this effect.")
                return existing
            return EventInput(
                event_id=event_id,
                actor_id=coordinator.actor_id,
                kind="effect.consumed",
                correlation_id=intent.effect_key,
                causation_id=_effect_id("reserved", intent),
                payload={
                    "grant": grant.nonce,
                    "receipt_ref": receipt_ref,
                    "confirmed_at": confirmed_at,
                },
            )

        return self._compare_and_append(scope, consume_reserved)[0]

    def verify_legacy_retirement(
        self,
        intent: EffectIntent,
        grant: ApprovalGrant,
        reservation: StoredEvent,
        coordinator: Principal,
        authority: EffectAuthority,
        now: datetime,
    ) -> StoredEvent:
        """Verify exact authority and prior owner revocation; grant no new effect right."""
        if (
            intent != grant.intent
            or grant.gate_policy_version is not None
            or authority.resource != intent.scope.resource
        ):
            raise ApprovalError("Retirement requires the exact legacy effect and resource.")
        _require_administration(
            intent, coordinator, "retire-prepared", AuthorityRole.COORDINATOR, authority
        )
        scope = _project_scope(intent)
        self._require_issued(grant, scope)
        if self._reservation(grant, scope) != reservation:
            raise ApprovalError("The reviewed legacy reservation does not match.")
        revoked = self._journal.get_event(scope, _approval_id("revoked", grant))
        if (
            revoked is None
            or revoked.kind != "approval.revoked"
            or revoked.actor_id != grant.issuer.actor_id
            or revoked.causation_id != _approval_id("issued", grant)
            or revoked.correlation_id != intent.effect_key
        ):
            raise ApprovalError("Retirement requires the recorded owner revocation.")
        record = _recorded_payload(revoked)
        at = record.get("revoked_at")
        if record.get("grant") != grant.nonce or not isinstance(at, str):
            raise ApprovalError("Invalid owner revocation for the retirement.")
        try:
            revoked_at = _utc(datetime.fromisoformat(at))
        except ValueError as exc:
            raise ApprovalError("Invalid owner revocation time for the retirement.") from exc
        if not _utc(grant.issued_at) <= revoked_at <= _utc(now):
            raise ApprovalError("Invalid owner revocation time for the retirement.")
        return revoked

    def _require_gates(self, grant: ApprovalGrant, authority: EffectAuthority) -> None:
        from alveo.security.gates import require_transition_gates, required_gate_digest

        if grant.gate_policy_version != 1 or grant.gate_requirements_sha256 != required_gate_digest(
            grant.intent, authority
        ):
            raise ApprovalError("Required transition gates changed. A fresh approval is required.")
        require_transition_gates(self._journal, grant.intent, authority)

    def _require_issued(self, grant: ApprovalGrant, scope: ProjectScope) -> None:
        expected = _issued_event(grant)
        stored = self._journal.get_event(scope, expected.event_id)
        if (
            stored is None
            or stored.kind != expected.kind
            or stored.actor_id != expected.actor_id
            or stored.correlation_id != expected.correlation_id
            or _recorded_payload(stored) != expected.payload
        ):
            raise ApprovalError("The approval was not issued in this journal with this binding.")

    def _require_unrevoked(self, grant: ApprovalGrant, scope: ProjectScope) -> None:
        if self._journal.get_event(scope, _approval_id("revoked", grant)) is not None:
            raise ApprovalError("The approval was revoked.")

    def _reservation(self, grant: ApprovalGrant, scope: ProjectScope) -> StoredEvent | None:
        event = self._journal.get_event(scope, _effect_id("reserved", grant.intent))
        if event is not None and (
            event.kind != "effect.reserved"
            or event.actor_id != grant.intent.scope.principal.actor_id
            or event.correlation_id != grant.intent.effect_key
            or _recorded_payload(event).get("grant") != grant.nonce
            or event.causation_id != _approval_id("issued", grant)
            or _recorded_payload(event).get("intent") != asdict(grant.intent)
        ):
            raise ApprovalError("A different binding already reserves this effect key.")
        return event

    def _compare_and_append(
        self,
        scope: ProjectScope,
        prepare: Callable[[], EventInput | StoredEvent],
    ) -> tuple[StoredEvent, bool]:
        for _ in range(_CAS_ATTEMPTS):
            head = self._journal.head_sequence(scope)
            event = prepare()
            if isinstance(event, StoredEvent):
                return event, False
            try:
                return self._journal.append(scope, event, expected_sequence=head), True
            except (ConcurrentWrite, IdempotencyConflict):
                continue
        raise ApprovalError("The approval journal changed concurrently. No new state was recorded.")


def _match_dispatch_binding(
    reservation: StoredEvent,
    dispatch_binding: dict[str, JsonValue] | None,
) -> None:
    if _recorded_payload(reservation).get("dispatch_binding") != dispatch_binding:
        raise ApprovalError("The stored reservation has a different dispatch binding.")


def _require_live_grant(
    intent: EffectIntent,
    principal: Principal,
    grant: ApprovalGrant,
    authority: EffectAuthority,
    now: datetime,
) -> None:
    if intent != grant.intent:
        raise ApprovalError("The effect differs from the approval binding.")
    if not _utc(grant.issued_at) <= _utc(now) < _utc(grant.expires_at):
        raise ApprovalError("The approval is outside its valid time window.")
    _require_current_effect(intent, principal, authority)
    _require_administration(
        intent,
        grant.issuer,
        "issue",
        AuthorityRole.HUMAN_APPROVER,
        authority,
    )


def _require_current_effect(
    intent: EffectIntent,
    principal: Principal,
    authority: EffectAuthority,
) -> None:
    if (intent.target_account, intent.context_revision, intent.policy_revision) != (
        authority.target_account,
        authority.context_revision,
        authority.policy.revision,
    ):
        raise ApprovalError("The effect account, context, or policy binding is stale.")
    decision = authorize_action(
        principal,
        intent.scope,
        authority.resource,
        authority.action,
        authority.execution_role,
        authority.roster,
        authority.policy,
    )
    if decision.disposition not in (Disposition.ALLOW, Disposition.NEEDS_APPROVAL):
        raise ApprovalError("Current policy or effect authority denies the action.")


def _require_administration(
    intent: EffectIntent,
    actor: Principal,
    operation: str,
    role: AuthorityRole,
    authority: EffectAuthority,
) -> None:
    resource = authority.resource
    bound = intent.scope.resource
    if (resource.tenant_id, resource.project_id, resource.object_id) != (
        bound.tenant_id,
        bound.project_id,
        bound.object_id,
    ) or authority.target_account != intent.target_account:
        raise ApprovalError("Approval administration is outside the effect target.")
    action = Action(capability="approval", operation=operation)
    decision = authorize_action(
        actor,
        PolicyScope(actor, resource, action),
        resource,
        action,
        role,
        authority.roster,
        authority.policy,
    )
    if decision.disposition is not Disposition.ALLOW:
        raise ApprovalError("Current policy or role denies approval administration.")


def _require_identifier(value: str) -> None:
    if not value or value != value.strip():
        raise ApprovalError("Approval identifiers must be nonempty and unpadded.")


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ApprovalError("Approval times must include a timezone.")
    return value.astimezone(UTC)


def _transition_time(grant: ApprovalGrant, now: datetime) -> str:
    if _utc(now) < _utc(grant.issued_at):
        raise ApprovalError("The transition time predates the approval.")
    return _utc(now).isoformat()


def _project_scope(intent: EffectIntent) -> ProjectScope:
    principal = intent.scope.principal
    return ProjectScope(tenant_id=principal.tenant_id, project_id=principal.project_id)


def _approval_id(operation: str, grant: ApprovalGrant) -> str:
    return f"approval-{operation}-{grant.nonce}"


def _effect_id(operation: str, intent: EffectIntent) -> str:
    digest = hashlib.sha256(intent.effect_key.encode("utf-8")).hexdigest()
    return f"effect-{operation}-{digest}"


def _issued_event(grant: ApprovalGrant) -> EventInput:
    payload: dict[str, JsonValue] = {
        "intent": asdict(grant.intent),
        "issued_at": _utc(grant.issued_at).isoformat(),
        "expires_at": _utc(grant.expires_at).isoformat(),
    }
    if grant.gate_policy_version is not None:
        payload["gate_policy_version"] = grant.gate_policy_version
    if grant.gate_requirements_sha256 is not None:
        payload["gate_requirements_sha256"] = grant.gate_requirements_sha256
    return EventInput(
        event_id=_approval_id("issued", grant),
        actor_id=grant.issuer.actor_id,
        kind="approval.issued",
        correlation_id=grant.intent.effect_key,
        payload=payload,
    )


def _recorded_payload(event: StoredEvent) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = json.loads(event.payload_json)
    return result
