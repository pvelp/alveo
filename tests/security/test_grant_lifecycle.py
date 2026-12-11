from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.security.approvals import (
    ApprovalError,
    ApprovalGrant,
    ApprovalLedger,
    EffectAuthority,
    EffectIntent,
    ReservationOutcome,
)
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.storage import (
    EventInput,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
    supports_fixed_wal,
)

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")

NOW = datetime(2026, 12, 11, tzinfo=UTC)
EXPIRY = NOW + timedelta(minutes=10)
NONCE = "e" * 32
SCOPE = ProjectScope(tenant_id="tenant", project_id="project")
EXECUTOR = Principal(actor_id="executor", tenant_id="tenant", project_id="project")
OWNER = replace(EXECUTOR, actor_id="owner")
COORDINATOR = replace(EXECUTOR, actor_id="coordinator")
RESOURCE = Resource(
    tenant_id="tenant",
    project_id="project",
    object_id="contract",
    version="v1",
    audience="internal",
)
ACTION = Action(capability="contracts", operation="update")
INTENT = EffectIntent(
    scope=PolicyScope(EXECUTOR, RESOURCE, ACTION),
    effect_key="effect-1",
    target_account="local-workspace",
    payload_digest="a" * 64,
    preview_digest="b" * 64,
    context_revision="context-1",
    policy_revision="policy-1",
)


def _authority(
    effect_disposition: Disposition = Disposition.NEEDS_APPROVAL,
    issuer_disposition: Disposition = Disposition.ALLOW,
) -> EffectAuthority:
    scopes = (
        PolicyRule("effect", INTENT.scope, effect_disposition, required_gates=()),
        PolicyRule(
            "issue",
            PolicyScope(OWNER, RESOURCE, Action(capability="approval", operation="issue")),
            issuer_disposition,
        ),
        PolicyRule(
            "revoke",
            PolicyScope(OWNER, RESOURCE, Action(capability="approval", operation="revoke")),
            Disposition.ALLOW,
        ),
        PolicyRule(
            "consume",
            PolicyScope(
                COORDINATOR,
                RESOURCE,
                Action(capability="approval", operation="consume"),
            ),
            Disposition.ALLOW,
        ),
    )
    return EffectAuthority(
        roster=AuthorityRoster(
            tenant_id="tenant",
            project_id="project",
            assignments=(
                AuthorityAssignment(OWNER, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
                AuthorityAssignment(EXECUTOR, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
                AuthorityAssignment(COORDINATOR, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
            ),
        ),
        policy=PolicyContext(
            revision="policy-1",
            platform=scopes,
            user_org=scopes,
            project=scopes,
            role=scopes,
            skills_powers=scopes,
            task=scopes,
        ),
        resource=RESOURCE,
        action=ACTION,
        target_account="local-workspace",
        context_revision="context-1",
    )


def _issue(ledger: ApprovalLedger) -> ApprovalGrant:
    return ledger.issue(
        INTENT,
        presented=INTENT,
        issuer=OWNER,
        authority=_authority(),
        issued_at=NOW,
        expires_at=EXPIRY,
        nonce=NONCE,
    )


def test_approval_is_bound_to_a_confirmed_preview_and_a_distinct_human(tmp_path: Path) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    for presented, issuer in (
        (replace(INTENT, preview_digest="c" * 64), OWNER),
        (INTENT, EXECUTOR),
    ):
        with pytest.raises(ApprovalError):
            ledger.issue(
                INTENT,
                presented=presented,
                issuer=issuer,
                authority=_authority(),
                issued_at=NOW,
                expires_at=EXPIRY,
                nonce=NONCE,
            )
    grant = _issue(ledger)
    assert grant.issuer == OWNER
    assert grant.intent == INTENT


def test_unrecorded_grant_cannot_be_used(tmp_path: Path) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = ApprovalGrant(
        issuer=OWNER, intent=INTENT, issued_at=NOW, expires_at=EXPIRY, nonce=NONCE
    )
    with pytest.raises(ApprovalError, match="issued"):
        ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)


@pytest.mark.parametrize(
    "intent",
    [
        replace(INTENT, effect_key="effect-2"),
        replace(INTENT, payload_digest="c" * 64),
        replace(INTENT, preview_digest="c" * 64),
        replace(INTENT, target_account="other-account"),
        replace(INTENT, context_revision="context-2"),
        replace(INTENT, policy_revision="policy-2"),
        replace(INTENT, scope=replace(INTENT.scope, principal=COORDINATOR)),
    ],
)
def test_foreign_intent_cannot_reuse_grant(tmp_path: Path, intent: EffectIntent) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    with pytest.raises(ApprovalError, match="binding"):
        ledger.authorize_effect(intent, EXECUTOR, grant, authority=_authority(), now=NOW)


@pytest.mark.parametrize("now", [NOW - timedelta(seconds=1), EXPIRY])
def test_grant_cannot_be_reserved_outside_validity_window(tmp_path: Path, now: datetime) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    with pytest.raises(ApprovalError, match="time"):
        ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=now)


@pytest.mark.parametrize(
    "authority",
    [
        replace(_authority(), context_revision="context-2"),
        replace(_authority(), policy=replace(_authority().policy, revision="policy-2")),
        replace(_authority(), resource=replace(RESOURCE, version="v2")),
        replace(_authority(), resource=replace(RESOURCE, audience="public")),
        _authority(Disposition.DENY),
        _authority(issuer_disposition=Disposition.DENY),
    ],
)
def test_live_authority_is_rechecked_before_reservation(
    tmp_path: Path,
    authority: EffectAuthority,
) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    with pytest.raises(ApprovalError):
        ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=authority, now=NOW)


def test_reservation_replay_returns_original_record_across_reopen(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    ledger = ApprovalLedger(store)
    grant = _issue(ledger)
    first = ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
    second = ApprovalLedger(LocalEventStore(tmp_path)).authorize_effect(
        INTENT,
        EXECUTOR,
        grant,
        authority=_authority(),
        now=NOW,
    )
    assert first.outcome is ReservationOutcome.RESERVED
    assert second.outcome is ReservationOutcome.RECORDED
    assert second.event == first.event
    assert [event.kind for event in store.read_events(SCOPE)] == [
        "approval.issued",
        "effect.reserved",
    ]


def test_concurrent_retries_have_only_one_new_reservation(tmp_path: Path) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(
                lambda _: ledger.authorize_effect(
                    INTENT,
                    EXECUTOR,
                    grant,
                    authority=_authority(),
                    now=NOW,
                ),
                range(8),
            )
        )
    assert sum(result.outcome is ReservationOutcome.RESERVED for result in results) == 1
    assert len({result.event for result in results}) == 1


def test_revocation_racing_reservation_wins_before_compare_and_append(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = LocalEventStore(tmp_path)
    ledger = ApprovalLedger(store)
    grant = _issue(ledger)
    append = store.append

    def competing_append(
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        if event.kind == "effect.reserved":
            ledger.revoke(grant, issuer=OWNER, authority=_authority(), now=NOW)
        return append(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(store, "append", competing_append)
    with pytest.raises(ApprovalError, match="revoked"):
        ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
    assert [event.kind for event in store.read_events(SCOPE)] == [
        "approval.issued",
        "approval.revoked",
    ]


def test_queued_reservation_cannot_be_reused_after_revocation(tmp_path: Path) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
    ledger.revoke(grant, issuer=OWNER, authority=_authority(), now=NOW)
    with pytest.raises(ApprovalError, match="revoked"):
        ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)


def test_only_coordinator_can_consume_with_exact_confirmed_receipt(tmp_path: Path) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
    with pytest.raises(ApprovalError):
        ledger.consume(
            grant,
            coordinator=EXECUTOR,
            receipt_ref="receipt",
            authority=_authority(),
            now=NOW,
        )
    receipt = ledger.consume(
        grant,
        coordinator=COORDINATOR,
        receipt_ref="receipt",
        authority=_authority(),
        now=NOW,
    )
    assert (
        ledger.consume(
            grant,
            coordinator=COORDINATOR,
            receipt_ref="receipt",
            authority=_authority(),
            now=NOW,
        )
        == receipt
    )
    with pytest.raises(ApprovalError):
        ledger.consume(
            grant,
            coordinator=COORDINATOR,
            receipt_ref="other",
            authority=_authority(),
            now=NOW,
        )
    duplicate = ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
    assert duplicate.outcome is ReservationOutcome.CONSUMED
    assert duplicate.event == receipt


def test_consumed_effect_does_not_prevent_revoking_another_unspent_grant(tmp_path: Path) -> None:
    ledger = ApprovalLedger(LocalEventStore(tmp_path))
    grant = _issue(ledger)
    unspent = ledger.issue(
        INTENT,
        presented=INTENT,
        issuer=OWNER,
        authority=_authority(),
        issued_at=NOW,
        expires_at=EXPIRY,
        nonce="f" * 32,
    )
    ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
    with pytest.raises(ApprovalError, match="different binding"):
        ledger.authorize_effect(INTENT, EXECUTOR, unspent, authority=_authority(), now=NOW)
    ledger.consume(
        grant,
        coordinator=COORDINATOR,
        receipt_ref="receipt",
        authority=_authority(),
        now=NOW,
    )

    revoked = ledger.revoke(unspent, issuer=OWNER, authority=_authority(), now=NOW)

    assert revoked.kind == "approval.revoked"
    with pytest.raises(ApprovalError, match="consumed"):
        ledger.revoke(grant, issuer=OWNER, authority=_authority(), now=NOW)


def test_existing_reservation_requires_original_journal_actor(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    ledger = ApprovalLedger(store)
    grant = _issue(ledger)
    other_root = tmp_path / "other-store"
    other_root.mkdir(mode=0o700)
    isolated_store = LocalEventStore(other_root)
    other_ledger = ApprovalLedger(isolated_store)
    _issue(other_ledger)
    original = ledger.authorize_effect(
        INTENT, EXECUTOR, grant, authority=_authority(), now=NOW
    ).event
    import json

    isolated_store.append(
        SCOPE,
        EventInput(
            event_id=original.event_id,
            actor_id=OWNER.actor_id,
            kind=original.kind,
            correlation_id=original.correlation_id,
            causation_id=original.causation_id,
            payload=json.loads(original.payload_json),
        ),
    )
    with pytest.raises(ApprovalError, match="binding"):
        other_ledger.authorize_effect(INTENT, EXECUTOR, grant, authority=_authority(), now=NOW)
