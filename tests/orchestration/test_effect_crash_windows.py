from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.orchestration.effects import (
    DispatchBinding,
    EffectError,
    EffectJournal,
    EffectPhase,
    LocalFilePlan,
    ReceiverEvidence,
    ReceiverOutcome,
)
from alveo.orchestration.events import HookJournal, HookPolicy
from alveo.orchestration.scheduler import DurableScheduler, SchedulerLimits, WorkPackage
from alveo.security.approvals import (
    ApprovalError,
    ApprovalGrant,
    ApprovalLedger,
    EffectAuthority,
    EffectIntent,
)
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.gates import GateCheck, GateKind, GateRequirement
from alveo.security.policy import (
    Action,
    Disposition,
    GateDeclaration,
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

SCOPE = ProjectScope(tenant_id="tenant", project_id="project")
WORKER = Principal(actor_id="worker", tenant_id="tenant", project_id="project")
OWNER = replace(WORKER, actor_id="owner")
COORDINATOR = replace(WORKER, actor_id="coordinator")
ROSTER = AuthorityRoster(
    tenant_id="tenant",
    project_id="project",
    assignments=(
        AuthorityAssignment(WORKER, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
        AuthorityAssignment(OWNER, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
        AuthorityAssignment(COORDINATOR, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
    ),
)
RESOURCE = Resource(
    tenant_id="tenant",
    project_id="project",
    object_id="contract",
    version="v1",
    audience="internal",
)
ACTION = Action(capability="contracts", operation="update")
PACKAGE = WorkPackage(
    scope=SCOPE,
    package_id="package",
    run_id="run",
    input_digest="a" * 64,
    admission_digest="b" * 64,
    resources=("contract",),
    budget_units=1,
)
LIMITS = SchedulerLimits(
    max_leases=1,
    max_reserved_units=1,
    heartbeat_seconds=30,
    max_lease_seconds=60,
)


def _session(
    directory: Path,
    local_file: LocalFilePlan | None = None,
    *,
    gate_kinds: tuple[GateKind, ...] = (),
    payload: bytes | None = None,
    preview: str = "d" * 64,
) -> tuple[LocalEventStore, DispatchBinding, EffectIntent, ApprovalGrant, EffectAuthority]:
    store = LocalEventStore(directory)
    scheduler = DurableScheduler(store, COORDINATOR, ROSTER, LIMITS, allow_legacy_admission=True)
    package = (
        PACKAGE
        if local_file is None
        else PACKAGE.model_copy(update={"resources": (local_file.resource_id,)})
    )
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        PACKAGE.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    lease = scheduler.acquire(
        PACKAGE.package_id,
        WORKER,
        expected_revision=ready.revision,
        live_admission_digest=PACKAGE.admission_digest,
        deadline=NOW + timedelta(seconds=50),
        now=NOW,
    )
    scheduler.record_start(
        lease,
        authenticated=WORKER,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    binding = DispatchBinding(lease=lease, admission_digest=PACKAGE.admission_digest)
    intent = EffectIntent(
        scope=PolicyScope(WORKER, RESOURCE, ACTION),
        effect_key="effect-1",
        target_account="workspace",
        payload_digest=hashlib.sha256(payload).hexdigest() if payload is not None else "c" * 64,
        preview_digest=preview,
        context_revision=binding.context_revision,
        policy_revision="policy-1",
    )
    if local_file is not None:
        intent = local_file.intent(
            "effect-file", binding, audience="internal", policy_revision="policy-1"
        )
    resource = intent.scope.resource
    action = intent.scope.action
    rules = (
        PolicyRule(
            "effect",
            intent.scope,
            Disposition.NEEDS_APPROVAL,
            required_gates=tuple(GateDeclaration(k.value, k) for k in gate_kinds),
        ),
        *(
            PolicyRule(
                operation,
                PolicyScope(OWNER, resource, Action(capability="approval", operation=operation)),
                Disposition.ALLOW,
            )
            for operation in ("issue", "revoke")
        ),
        PolicyRule(
            "consume",
            PolicyScope(COORDINATOR, resource, Action(capability="approval", operation="consume")),
            Disposition.ALLOW,
        ),
        PolicyRule(
            "retire",
            PolicyScope(
                COORDINATOR, resource, Action(capability="approval", operation="retire-prepared")
            ),
            Disposition.ALLOW,
        ),
        PolicyRule(
            "observe",
            PolicyScope(COORDINATOR, resource, Action(capability="effect", operation="reconcile")),
            Disposition.ALLOW,
        ),
    )
    authority = EffectAuthority(
        roster=ROSTER,
        policy=PolicyContext(
            revision="policy-1",
            platform=rules,
            user_org=rules,
            project=rules,
            role=rules,
            skills_powers=rules,
            task=rules,
        ),
        resource=resource,
        action=action,
        target_account=intent.target_account,
        context_revision=binding.context_revision,
        gates=tuple(
            GateCheck(
                GateRequirement(gate_id=kind.value, kind=kind, intent=intent),
                check_passed=True,
            )
            for kind in gate_kinds
        ),
    )
    grant = ApprovalLedger(store).issue(
        intent,
        presented=intent,
        issuer=OWNER,
        authority=authority,
        issued_at=NOW,
        expires_at=NOW + timedelta(seconds=50),
        nonce="e" * 32,
    )
    return store, binding, intent, grant, authority


def _evidence(intent: EffectIntent, claim_id: str) -> ReceiverEvidence:
    return ReceiverEvidence(
        claim_id=claim_id,
        effect_key=intent.effect_key,
        target_account=intent.target_account,
        payload_digest=intent.payload_digest,
        outcome=ReceiverOutcome.APPLIED,
        evidence_ref="verified-receipt",
        evidence_digest="f" * 64,
        observed_version="v2",
    )


def test_new_pre_hook_policy_committed_during_dispatch_vetoes_the_claim(tmp_path, monkeypatch):
    from alveo.security.audit import AuditJournal

    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    hook_journal = HookJournal(store)
    policy = HookPolicy.model_validate_json(
        '{"schema_version":1,"pre":[{"id":"freeze-contracts",'
        '"capability":"contracts","operation":"update"}]}'
    )
    preview = hook_journal.preview(SCOPE, policy)
    real_append = store.append
    installed = False

    def install_before_claim(scope, event, *, expected_sequence=None, timeout_seconds=None):
        nonlocal installed
        if event.kind == "effect.dispatch-claimed" and not installed:
            installed = True
            hook_journal.configure(SCOPE, policy, OWNER, ROSTER, str(preview["digest"]))
        return real_append(
            scope, event, expected_sequence=expected_sequence, timeout_seconds=timeout_seconds
        )

    monkeypatch.setattr(store, "append", install_before_claim)
    with pytest.raises(EffectError, match="freeze-contracts"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    snapshot = journal.inspect(intent)
    assert snapshot is not None and snapshot.phase is EffectPhase.PREPARED
    assert store.read_events(SCOPE, kinds=("effect.dispatch-claimed",)) == ()
    (denied,) = store.read_events(SCOPE, kinds=("hooks.denied",))
    assert denied.causation_id == snapshot.reservation.event_id
    audits = AuditJournal(store).page(SCOPE, OWNER, ROSTER, registration_instance=None)
    (record,) = audits.entries
    assert record.decision == "dispatch-denied" and record.sequence == denied.sequence
    with pytest.raises(EffectError, match="freeze-contracts"):
        journal.claim(
            intent, binding, WORKER, grant, authority=authority, now=NOW + timedelta(seconds=1)
        )
    assert AuditJournal(store).page(SCOPE, OWNER, ROSTER, registration_instance=None) == audits


def test_withdrawn_pre_hook_cannot_record_a_denial_after_replacement(tmp_path, monkeypatch):
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    hooks = HookJournal(store)
    deny = HookPolicy.model_validate_json(
        '{"schema_version":1,"pre":[{"id":"freeze-contracts",'
        '"capability":"contracts","operation":"update"}]}'
    )
    hooks.configure(SCOPE, deny, OWNER, ROSTER, str(hooks.preview(SCOPE, deny)["digest"]))
    allow = HookPolicy(schema_version=1)
    preview = hooks.preview(SCOPE, allow)
    real_append = store.append
    revision = None

    def replace_before_denial(scope, event, *, expected_sequence=None, timeout_seconds=None):
        nonlocal revision
        if event.kind == "hooks.denied" and revision is None:
            revision = hooks.configure(SCOPE, allow, OWNER, ROSTER, str(preview["digest"]))
        return real_append(
            scope, event, expected_sequence=expected_sequence, timeout_seconds=timeout_seconds
        )

    monkeypatch.setattr(store, "append", replace_before_denial)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    assert revision is not None
    assert json.loads(claim.event.payload_json)["hook_policy"] == revision
    assert store.read_events(SCOPE, kinds=("hooks.denied",)) == ()


def test_post_hook_observes_only_a_committed_receiver_outcome(tmp_path: Path) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    hook_journal = HookJournal(store)
    policy = HookPolicy.model_validate_json(
        '{"schema_version":1,"post":[{"id":"observe-receipt","kind":"effect.consumed"}]}'
    )
    hook_journal.configure(
        SCOPE, policy, OWNER, ROSTER, str(hook_journal.preview(SCOPE, policy)["digest"])
    )
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    assert hook_journal.replay(SCOPE, COORDINATOR, ROSTER).observed == 0
    receipt = journal.record_observation(
        intent, _evidence(intent, claim.claim_id), COORDINATOR, authority=authority, now=NOW
    )
    assert hook_journal.replay(SCOPE, COORDINATOR, ROSTER).observed == 1
    (event,) = store.read_events(SCOPE, kinds=("hooks.observed",))
    assert event.causation_id == receipt.latest.event_id
    assert "verified-receipt" not in event.payload_json


def test_effect_claim_cannot_wait_past_pre_hook_deadline_for_sqlite(tmp_path: Path) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    hooks = HookJournal(store)
    policy = HookPolicy(schema_version=1, timeout_ms=200)
    revision = hooks.configure(
        SCOPE, policy, OWNER, ROSTER, str(hooks.preview(SCOPE, policy)["digest"])
    )
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    holder = sqlite3.connect(tmp_path / "events.sqlite3", autocommit=True)
    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(EffectError, match="pre-hook deadline"):
            journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
        assert store.read_events(SCOPE, kinds=("effect.dispatch-claimed",)) == ()
    finally:
        holder.close()
    claimed = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    assert revision in claimed.event.payload_json


def test_effect_claim_and_receiver_outcome_commit_with_redacted_audit(tmp_path: Path):
    from alveo.security.audit import AuditJournal

    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    receipt = journal.record_observation(
        intent, _evidence(intent, claim.claim_id), COORDINATOR, authority=authority, now=NOW
    )
    reopened = LocalEventStore(tmp_path, create=False)
    audits = AuditJournal(reopened).page(SCOPE, OWNER, ROSTER, registration_instance=None)
    assert [entry.sequence for entry in audits.entries] == [
        claim.event.sequence,
        receipt.latest.sequence,
    ]
    authorized, applied = audits.entries
    assert authorized.decision == "dispatch-authorized" and applied.decision == "applied"
    assert authorized.approval_sha256 == applied.approval_sha256
    assert authorized.effect_sha256 == applied.effect_sha256
    assert authorized.actor_sha256 != applied.actor_sha256
    assert applied.evidence_sha256 is not None
    assert _evidence(intent, claim.claim_id).evidence_ref not in repr(audits)


def test_failed_effect_audit_never_commits_a_dispatch_claim(tmp_path: Path, monkeypatch):
    from alveo.security.audit import AuditError

    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)

    def failed(*args, **kwargs):
        raise AuditError("Audit unavailable")

    monkeypatch.setattr("alveo.orchestration.effects.bind_effect_audit", failed)
    with pytest.raises(EffectError, match="audit"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    snapshot = journal.inspect(intent)
    assert snapshot is not None and snapshot.phase is EffectPhase.PREPARED
    assert store.read_events(SCOPE, kinds=("effect.dispatch-claimed",)) == ()


def test_restart_after_ready_reservation_before_dispatch_has_one_exact_claim(
    tmp_path: Path,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    staged = EffectJournal(store).stage(
        intent, binding, WORKER, grant, authority=authority, now=NOW
    )
    persisted = EffectJournal(LocalEventStore(tmp_path, create=False))
    snapshot = persisted.inspect(intent)
    assert snapshot is not None
    assert snapshot.phase is EffectPhase.PREPARED
    assert snapshot.reservation == staged.reservation

    def try_claim(_: int) -> bool:
        try:
            persisted.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
        except EffectError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(try_claim, range(8))) == 1


def test_fenced_claim_requires_the_current_issued_gate_set_after_restart(tmp_path: Path) -> None:
    store, binding, intent, grant, authority = _session(
        tmp_path, gate_kinds=(GateKind.HARD_SECURITY_CONTROL, GateKind.CONTRACT_CHANGE)
    )
    journal = EffectJournal(store)
    without_gates = replace(authority, gates=())
    with pytest.raises(EffectError, match="[Tt]ransition gate"):
        journal.stage(intent, binding, WORKER, grant, authority=without_gates, now=NOW)
    assert journal.inspect(intent) is None

    staged = journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    reopened_store = LocalEventStore(tmp_path, create=False)
    reopened = EffectJournal(reopened_store)
    hard_control, material = authority.gates
    head = reopened_store.head_sequence(SCOPE)
    for changed in (
        without_gates,
        replace(authority, gates=(material,)),
        replace(
            authority,
            gates=(
                hard_control,
                replace(material, requirement=replace(material.requirement, waiver_allowed=True)),
            ),
        ),
    ):
        with pytest.raises(EffectError, match="[Tt]ransition gate"):
            reopened.claim(intent, binding, WORKER, grant, authority=changed, now=NOW)

    failed_check = replace(authority, gates=(replace(hard_control, check_passed=False), material))
    with pytest.raises(EffectError, match="required transition gate is blocked"):
        reopened.claim(intent, binding, WORKER, grant, authority=failed_check, now=NOW)
    changed_policy = replace(authority, policy=replace(authority.policy, revision="policy-2"))
    with pytest.raises(EffectError, match="policy binding is stale"):
        reopened.claim(intent, binding, WORKER, grant, authority=changed_policy, now=NOW)
    assert reopened_store.head_sequence(SCOPE) == head
    assert reopened.inspect(intent) == staged

    reordered = replace(authority, gates=(material, hard_control))
    claim = reopened.claim(intent, binding, WORKER, grant, authority=reordered, now=NOW)
    assert claim.attempt == 1
    assert claim.event.causation_id == staged.reservation.event_id
    assert reopened_store.head_sequence(SCOPE) == head + 1


def _append_legacy_reservation(
    store: LocalEventStore,
    binding: DispatchBinding,
    grant: ApprovalGrant,
) -> StoredEvent:
    """Write a historical event format without using the current issuance path."""
    intent = grant.intent
    issued = store.append(
        SCOPE,
        EventInput(
            event_id=f"approval-issued-{grant.nonce}",
            actor_id=OWNER.actor_id,
            kind="approval.issued",
            correlation_id=intent.effect_key,
            payload={
                "intent": asdict(intent),
                "issued_at": grant.issued_at.isoformat(),
                "expires_at": grant.expires_at.isoformat(),
                **(
                    {"gate_requirements_sha256": grant.gate_requirements_sha256}
                    if grant.gate_requirements_sha256 is not None
                    else {}
                ),
            },
        ),
    )
    digest = hashlib.sha256(intent.effect_key.encode()).hexdigest()
    return store.append(
        SCOPE,
        EventInput(
            event_id=f"effect-reserved-{digest}",
            actor_id=WORKER.actor_id,
            kind="effect.reserved",
            correlation_id=intent.effect_key,
            causation_id=issued.event_id,
            payload={
                "grant": grant.nonce,
                "intent": asdict(intent),
                "attempt": "a" * 32,
                "dispatch_binding": binding.payload(),
            },
        ),
    )


@pytest.mark.parametrize("outcome", (None, ReceiverOutcome.APPLIED, ReceiverOutcome.NOT_APPLIED))
def test_legacy_dispatch_records_remain_readable_without_authorizing_new_claims(
    tmp_path: Path, outcome: ReceiverOutcome | None
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    legacy = replace(grant, nonce="f" * 32, gate_requirements_sha256=None, gate_policy_version=None)
    reservation = _append_legacy_reservation(store, binding, legacy)
    claim_id = "dispatch-legacy"
    if outcome is not None:
        store.append(
            SCOPE,
            EventInput(
                event_id=claim_id,
                actor_id=WORKER.actor_id,
                kind="effect.dispatch-claimed",
                correlation_id=intent.effect_key,
                causation_id=reservation.event_id,
                payload={"attempt": 1, "at": NOW.isoformat()},
            ),
        )

    reopened_store = LocalEventStore(tmp_path, create=False)
    reopened = EffectJournal(reopened_store)
    recovered = reopened.inspect(intent)
    assert recovered is not None
    assert recovered.reservation == reservation
    if outcome is ReceiverOutcome.APPLIED:
        assert recovered.phase is EffectPhase.CLAIMED
        observed = reopened.record_observation(
            intent, _evidence(intent, claim_id), COORDINATOR, authority=authority, now=NOW
        )
        assert observed.phase is EffectPhase.APPLIED
        assert EffectJournal(LocalEventStore(tmp_path, create=False)).inspect(intent) == observed
    else:
        if outcome is ReceiverOutcome.NOT_APPLIED:
            assert recovered.phase is EffectPhase.CLAIMED
            negative = _evidence(intent, claim_id).model_copy(
                update={"outcome": outcome, "late_delivery_fenced_ref": "old-worker-stopped"}
            )
            recovered = reopened.record_observation(
                intent, negative, COORDINATOR, authority=authority, now=NOW
            )
            assert recovered.phase is EffectPhase.NOT_APPLIED
        else:
            assert recovered.phase is EffectPhase.PREPARED
        head = reopened_store.head_sequence(SCOPE)
        with pytest.raises(EffectError, match="Required transition gates changed"):
            reopened.claim(intent, binding, WORKER, legacy, authority=authority, now=NOW)
        with pytest.raises(EffectError, match="different binding already reserves"):
            reopened.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
        assert reopened_store.head_sequence(SCOPE) == head
        assert reopened.inspect(intent) == recovered


def test_changed_binding_or_unqualified_lease_cannot_claim(tmp_path: Path) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    with pytest.raises(EffectError, match="binding"):
        journal.claim(
            intent,
            binding.model_copy(update={"admission_digest": "0" * 64}),
            WORKER,
            grant,
            authority=authority,
            now=NOW,
        )
    DurableScheduler(store, COORDINATOR, ROSTER, LIMITS).request_cancel(PACKAGE.package_id, now=NOW)
    with pytest.raises(EffectError, match="lease"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)


def test_revocation_committed_between_validation_and_claim_cas_blocks_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    append = store.append

    def competing_append(
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        if event.kind == "effect.dispatch-claimed":
            ApprovalLedger(store).revoke(grant, issuer=OWNER, authority=authority, now=NOW)
        return append(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(store, "append", competing_append)
    with pytest.raises(EffectError, match="revoked"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    assert not any(event.kind == "effect.dispatch-claimed" for event in store.read_events(SCOPE))


def test_crash_after_observed_ack_preserves_receipt_after_revocation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    verified_but_uncommitted = _evidence(intent, claim.claim_id)
    append = store.append

    def interrupted_receipt(
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        if event.kind == "effect.consumed":
            raise OSError("synthetic crash before receipt commit")
        return append(scope, event, expected_sequence=expected_sequence)

    with monkeypatch.context() as patch:
        patch.setattr(store, "append", interrupted_receipt)
        with pytest.raises(OSError, match="synthetic crash"):
            journal.record_observation(
                intent,
                verified_but_uncommitted,
                COORDINATOR,
                authority=authority,
                now=NOW,
            )
    reopened = EffectJournal(LocalEventStore(tmp_path, create=False))
    snapshot = reopened.inspect(intent)
    assert snapshot is not None
    assert snapshot.phase is EffectPhase.CLAIMED
    with pytest.raises(EffectError, match="reconciliation"):
        reopened.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    with pytest.raises(ApprovalError, match="reconciliation"):
        ApprovalLedger(store).consume(
            grant,
            coordinator=COORDINATOR,
            receipt_ref="old-path",
            authority=authority,
            now=NOW,
        )
    ApprovalLedger(store).revoke(grant, issuer=OWNER, authority=authority, now=NOW)
    historical = replace(authority, policy=replace(authority.policy, revision="policy-2"))
    with pytest.raises(EffectError):
        reopened.record_observation(
            intent,
            verified_but_uncommitted,
            WORKER,
            authority=historical,
            now=NOW,
        )
    result = reopened.record_observation(
        intent,
        verified_but_uncommitted,
        COORDINATOR,
        authority=historical,
        now=NOW,
    )
    assert result.phase is EffectPhase.APPLIED
    assert result.observation == verified_but_uncommitted
    assert (
        reopened.record_observation(
            intent,
            verified_but_uncommitted,
            COORDINATOR,
            authority=historical,
            now=NOW,
        )
        == result
    )
    assert (
        len([event for event in store.read_events(SCOPE) if event.kind == "effect.consumed"]) == 1
    )


def test_unknown_blocks_retry_until_authoritative_nonapplication_and_late_delivery_fence(
    tmp_path: Path,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    first = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    assert (
        journal.mark_unknown(
            intent,
            first.claim_id,
            WORKER,
            evidence_ref="no-receipt",
            now=NOW,
        ).phase
        is EffectPhase.UNKNOWN
    )
    with pytest.raises(EffectError, match="reconciliation"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)

    evidence = _evidence(intent, first.claim_id).model_copy(
        update={"outcome": ReceiverOutcome.NOT_APPLIED, "observed_version": "v1"},
    )
    with pytest.raises(EffectError, match="fence"):
        journal.record_observation(intent, evidence, COORDINATOR, authority=authority, now=NOW)
    fenced = evidence.model_copy(update={"late_delivery_fenced_ref": "sender-fenced"})
    assert (
        journal.record_observation(
            intent,
            fenced,
            COORDINATOR,
            authority=authority,
            now=NOW,
        ).phase
        is EffectPhase.NOT_APPLIED
    )
    replacement = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    assert replacement.attempt == 2
    assert replacement.claim_id != first.claim_id
    with pytest.raises(EffectError, match="claim"):
        journal.record_observation(intent, fenced, COORDINATOR, authority=authority, now=NOW)


def test_receipt_must_match_exact_receiver_account_payload_and_claim(tmp_path: Path) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    for changed in (
        {"claim_id": "other"},
        {"target_account": "other"},
        {"payload_digest": "1" * 64},
        {"effect_key": "other"},
    ):
        evidence = _evidence(intent, claim.claim_id).model_copy(update=changed)
        with pytest.raises(EffectError):
            journal.record_observation(intent, evidence, COORDINATOR, authority=authority, now=NOW)


@pytest.mark.parametrize("committed", [False, True])
def test_crash_on_either_side_of_claim_commit_has_distinct_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    committed: bool,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    append = store.append

    def interrupted_claim(
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        if committed:
            append(scope, event, expected_sequence=expected_sequence)
        raise OSError("synthetic interruption at claim record")

    monkeypatch.setattr(store, "append", interrupted_claim)
    with pytest.raises(OSError, match="synthetic interruption"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)

    reopened = EffectJournal(LocalEventStore(tmp_path, create=False))
    state = reopened.inspect(intent)
    assert state is not None
    if committed:
        assert state.phase is EffectPhase.CLAIMED
        with pytest.raises(EffectError, match="reconciliation"):
            reopened.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    else:
        assert state.phase is EffectPhase.PREPARED
        assert (
            reopened.claim(intent, binding, WORKER, grant, authority=authority, now=NOW).attempt
            == 1
        )


def test_concurrent_conflicting_receipt_preserves_first_observation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    accepted = _evidence(intent, claim.claim_id)
    conflicting = accepted.model_copy(update={"evidence_ref": "conflicting-ref"})
    append = store.append

    def competing_receipt(
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        EffectJournal(LocalEventStore(tmp_path, create=False)).record_observation(
            intent,
            accepted,
            COORDINATOR,
            authority=authority,
            now=NOW,
        )
        return append(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(store, "append", competing_receipt)
    with pytest.raises(EffectError, match="different outcome"):
        journal.record_observation(intent, conflicting, COORDINATOR, authority=authority, now=NOW)
    state = journal.inspect(intent)
    assert state is not None
    assert state.observation == accepted


def test_revocation_racing_receipt_does_not_discard_observed_application(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    accepted = _evidence(intent, claim.claim_id)
    append = store.append
    revoked = False

    def competing_revocation(
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        nonlocal revoked
        if event.kind == "effect.consumed" and not revoked:
            revoked = True
            ApprovalLedger(store).revoke(grant, issuer=OWNER, authority=authority, now=NOW)
        return append(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(store, "append", competing_revocation)
    result = journal.record_observation(
        intent,
        accepted,
        COORDINATOR,
        authority=authority,
        now=NOW,
    )
    assert result.phase is EffectPhase.APPLIED
    assert result.observation == accepted
    assert [event.kind for event in store.read_events(SCOPE, correlation_id=intent.effect_key)][
        -2:
    ] == [
        "approval.revoked",
        "effect.consumed",
    ]


def test_retry_cannot_use_a_clock_value_before_the_negative_observation(tmp_path: Path) -> None:
    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    negative = _evidence(intent, claim.claim_id).model_copy(
        update={
            "outcome": ReceiverOutcome.NOT_APPLIED,
            "late_delivery_fenced_ref": "sender-fenced",
        }
    )
    journal.record_observation(
        intent,
        negative,
        COORDINATOR,
        authority=authority,
        now=NOW + timedelta(seconds=1),
    )
    with pytest.raises(EffectError, match="time"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)


def test_known_unknown_effect_blocks_resource_release_until_reconciled(tmp_path: Path) -> None:
    from alveo.orchestration.scheduler import CleanupEvidence, SchedulerError, TaskPhase

    store, binding, intent, grant, authority = _session(tmp_path)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    scheduler = DurableScheduler(store, COORDINATOR, ROSTER, LIMITS)
    scheduler.request_cancel(PACKAGE.package_id, now=NOW)
    cleanup = CleanupEvidence(termination_ref="stopped", reconciliation_ref="claimed-cleanup")
    with pytest.raises(SchedulerError, match="unresolved effect"):
        scheduler.confirm_cleanup(binding.lease, evidence=cleanup, now=NOW)
    journal.mark_unknown(intent, claim.claim_id, WORKER, evidence_ref="possible-write", now=NOW)

    reopened_store = LocalEventStore(tmp_path, create=False)
    reopened = DurableScheduler(reopened_store, COORDINATOR, ROSTER, LIMITS)
    with pytest.raises(SchedulerError, match="unresolved effect"):
        reopened.confirm_cleanup(binding.lease, evidence=cleanup, now=NOW)
    state = reopened.inspect(PACKAGE.package_id)
    assert state is not None and state.holds_resources

    EffectJournal(reopened_store).record_observation(
        intent, _evidence(intent, claim.claim_id), COORDINATOR, authority=authority, now=NOW
    )
    cancelled = reopened.confirm_cleanup(binding.lease, evidence=cleanup, now=NOW)
    assert cancelled.phase is TaskPhase.CANCELLED
    assert not cancelled.holds_resources


def _local_effect(tmp_path: Path) -> tuple[Path, bytes, LocalFilePlan]:
    receiver = tmp_path / "receiver"
    receiver.mkdir(mode=0o700)
    target = receiver / "contract.json"
    target.write_bytes(b"old content")
    replacement = b"reviewed new content"
    plan = LocalFilePlan.capture(SCOPE, receiver, "contract.json", replacement)
    return target, replacement, plan


def test_local_file_claim_rechecks_exact_preimage_without_writing(tmp_path: Path) -> None:
    target, _, plan = _local_effect(tmp_path)
    store, binding, intent, grant, authority = _session(tmp_path, plan)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    with pytest.raises(EffectError, match="file plan"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    target.write_bytes(b"independent user edit")
    with pytest.raises(EffectError, match="preimage"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW, local_file=plan)
    assert target.read_bytes() == b"independent user edit"
    prepared = journal.inspect(intent)
    assert prepared is not None
    assert prepared.phase is EffectPhase.PREPARED


def test_reopen_local_effect_observes_postimage_and_recovers_one_receipt(tmp_path: Path) -> None:
    target, replacement, plan = _local_effect(tmp_path)
    store, binding, intent, grant, authority = _session(tmp_path, plan)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(
        intent, binding, WORKER, grant, authority=authority, now=NOW, local_file=plan
    )
    target.write_bytes(replacement)
    reopened = EffectJournal(LocalEventStore(tmp_path, create=False))
    digest_only = reopened.reconcile_local_file(
        intent, plan, claim.claim_id, COORDINATOR, authority=authority, now=NOW
    )
    assert digest_only.disposition == "postimage"
    assert digest_only.state.phase is EffectPhase.CLAIMED
    with pytest.raises(EffectError, match="rooted file observer"):
        reopened.record_observation(
            intent, _evidence(intent, claim.claim_id), COORDINATOR, authority=authority, now=NOW
        )
    observed = reopened.reconcile_local_file(
        intent,
        plan,
        claim.claim_id,
        COORDINATOR,
        authority=authority,
        now=NOW,
        delivery_evidence_ref="owner-observed-file-replacement",
    )
    assert observed.disposition == "postimage"
    assert observed.state.phase is EffectPhase.APPLIED
    assert observed.state.observation is not None
    assert observed.state.observation.observed_version == plan.postimage
    assert (
        reopened.reconcile_local_file(
            intent,
            plan,
            claim.claim_id,
            COORDINATOR,
            authority=authority,
            now=NOW,
            delivery_evidence_ref="owner-observed-file-replacement",
        )
        == observed
    )
    assert (
        len(
            [
                event
                for event in store.read_events(SCOPE, correlation_id=intent.effect_key)
                if event.kind == "effect.consumed"
            ]
        )
        == 1
    )
    assert target.read_bytes() == replacement


def test_local_file_preimage_requires_a_late_delivery_fence_and_symlink_is_refused(
    tmp_path: Path,
) -> None:
    target, _, plan = _local_effect(tmp_path)
    store, binding, intent, grant, authority = _session(tmp_path, plan)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(
        intent, binding, WORKER, grant, authority=authority, now=NOW, local_file=plan
    )
    pending = journal.reconcile_local_file(
        intent, plan, claim.claim_id, COORDINATOR, authority=authority, now=NOW
    )
    assert pending.disposition == "awaiting-fence"
    assert pending.state.phase is EffectPhase.CLAIMED
    target.write_bytes(b"unrelated edit")
    diverged = journal.reconcile_local_file(
        intent,
        plan,
        claim.claim_id,
        COORDINATOR,
        authority=authority,
        now=NOW,
        late_delivery_fenced_ref="worker-stopped",
    )
    assert diverged.disposition == "conflict"
    assert diverged.state.phase is EffectPhase.CLAIMED
    unrelated = tmp_path / "outside.json"
    target.replace(unrelated)
    target.symlink_to(unrelated)
    with pytest.raises(EffectError, match="safely"):
        journal.reconcile_local_file(
            intent,
            plan,
            claim.claim_id,
            COORDINATOR,
            authority=authority,
            now=NOW,
            late_delivery_fenced_ref="worker-stopped",
        )
    target.unlink()
    target.write_bytes(b"old content")
    negative = journal.reconcile_local_file(
        intent,
        plan,
        claim.claim_id,
        COORDINATOR,
        authority=authority,
        now=NOW,
        late_delivery_fenced_ref="worker-stopped",
    )
    assert negative.disposition == "preimage"
    assert negative.state.phase is EffectPhase.NOT_APPLIED


@pytest.mark.parametrize("old_digest", (None, "d" * 64))
def test_owner_revoked_never_claimed_legacy_reservation_can_be_retired_once(tmp_path, old_digest):
    store, binding, intent, grant, authority = _session(tmp_path)
    legacy = replace(
        grant, nonce="f" * 32, gate_requirements_sha256=old_digest, gate_policy_version=None
    )
    reserved = _append_legacy_reservation(store, binding, legacy)
    journal = EffectJournal(store)
    kwargs = dict(
        binding=binding, grant=legacy, coordinator=COORDINATOR, authority=authority, now=NOW
    )
    with pytest.raises(EffectError):
        journal.retire_legacy_prepared(intent, **kwargs)
    ApprovalLedger(store).revoke(legacy, issuer=OWNER, authority=authority, now=NOW)
    with pytest.raises(EffectError):
        journal.retire_legacy_prepared(intent, **(kwargs | {"coordinator": WORKER}))
    result = journal.retire_legacy_prepared(intent, **kwargs)
    assert (
        result.phase is EffectPhase.RETIRED
        and result.reservation == reserved
        and result.claim is None
    )
    assert (
        EffectJournal(LocalEventStore(tmp_path, create=False)).retire_legacy_prepared(
            intent, **kwargs
        )
        == result
    )
    with pytest.raises(EffectError):
        journal.claim(intent, binding, WORKER, legacy, authority=authority, now=NOW)
    with pytest.raises(EffectError):
        journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)


def test_claimed_legacy_reservation_is_never_retired(tmp_path):
    store, binding, intent, grant, authority = _session(tmp_path)
    legacy = replace(grant, nonce="f" * 32, gate_requirements_sha256=None, gate_policy_version=None)
    reserved = _append_legacy_reservation(store, binding, legacy)
    store.append(
        SCOPE,
        EventInput(
            event_id="existing-claim",
            actor_id=WORKER.actor_id,
            kind="effect.dispatch-claimed",
            correlation_id=intent.effect_key,
            causation_id=reserved.event_id,
            payload={"at": NOW.isoformat(), "attempt": 1},
        ),
    )
    ApprovalLedger(store).revoke(legacy, issuer=OWNER, authority=authority, now=NOW)
    head = store.head_sequence(SCOPE)
    with pytest.raises(EffectError, match="never-claimed"):
        EffectJournal(store).retire_legacy_prepared(
            intent,
            binding=binding,
            grant=legacy,
            coordinator=COORDINATOR,
            authority=authority,
            now=NOW,
        )
    assert store.head_sequence(SCOPE) == head


def test_retirement_rechecks_a_concurrent_legacy_claim(tmp_path, monkeypatch):
    store, binding, intent, grant, authority = _session(tmp_path)
    legacy = replace(grant, nonce="f" * 32, gate_requirements_sha256=None, gate_policy_version=None)
    reserved = _append_legacy_reservation(store, binding, legacy)
    ApprovalLedger(store).revoke(legacy, issuer=OWNER, authority=authority, now=NOW)
    append = store.append

    def append_after_claim(scope, event, **options):
        if event.kind == "effect.retired-prepared":
            append(
                scope,
                EventInput(
                    event_id="concurrent-claim",
                    actor_id=WORKER.actor_id,
                    kind="effect.dispatch-claimed",
                    correlation_id=intent.effect_key,
                    causation_id=reserved.event_id,
                    payload={"at": NOW.isoformat(), "attempt": 1},
                ),
            )
        return append(scope, event, **options)

    monkeypatch.setattr(store, "append", append_after_claim)
    journal = EffectJournal(store)
    with pytest.raises(EffectError, match="never-claimed"):
        journal.retire_legacy_prepared(
            intent,
            binding=binding,
            grant=legacy,
            coordinator=COORDINATOR,
            authority=authority,
            now=NOW,
        )
    assert journal.inspect(intent).phase is EffectPhase.CLAIMED


def _receiver(directory: Path):
    from alveo.orchestration.effects import OutcomeReceiver

    def send(intent: EffectIntent, claim_id: str, payload: bytes) -> None:
        # An independently committed receiver with a unique key and an immutable receipt.
        LocalEventStore(directory).append(
            SCOPE,
            EventInput(
                kind="contract.updated",
                actor_id="receiver",
                event_id=intent.effect_key,
                correlation_id=claim_id,
                payload={"content": payload.decode(), "expected": intent.scope.resource.version},
            ),
        )

    def lookup(intent: EffectIntent, claim_id: str) -> ReceiverEvidence | None:
        row = LocalEventStore(directory, create=False).get_event(SCOPE, intent.effect_key)
        if row is None:
            return None
        stored = json.loads(row.payload_json)
        assert stored["expected"] == "v1"
        return ReceiverEvidence(
            claim_id=row.correlation_id,
            effect_key=row.event_id,
            target_account="workspace",
            payload_digest=hashlib.sha256(stored["content"].encode()).hexdigest(),
            outcome=ReceiverOutcome.APPLIED,
            evidence_ref=row.event_id,
            evidence_digest=hashlib.sha256(row.payload_json.encode()).hexdigest(),
            observed_version="v2",
        )

    return OutcomeReceiver("workspace", RESOURCE, ACTION, "a" * 64, send, lookup)


def _crash_before_local_receipt(root, binding, intent, grant, authority, payload):
    class InterruptedStore(LocalEventStore):
        def append(self, scope, event, **options):
            if event.kind == "effect.consumed":
                os._exit(79)
            return super().append(scope, event, **options)

    journal = EffectJournal(InterruptedStore(root, create=False))
    journal.dispatch_remote(
        intent,
        binding,
        WORKER,
        grant,
        COORDINATOR,
        _receiver(root / "remote"),
        payload,
        authority=authority,
        now=NOW,
    )


def test_lookup_after_receiver_commit_recovers_without_second_delivery(tmp_path):
    destination = tmp_path / "remote"
    destination.mkdir(mode=0o700)
    receiver = _receiver(destination)
    payload = b"reviewed contract"
    store, binding, intent, grant, authority = _session(
        tmp_path, payload=payload, preview=receiver.preview_digest(payload)
    )
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    sender = multiprocessing.get_context("spawn").Process(
        target=_crash_before_local_receipt,
        args=(tmp_path, binding, intent, grant, authority, payload),
    )
    sender.start()
    sender.join(timeout=20)
    if sender.is_alive():
        sender.kill()
        sender.join()
    assert sender.exitcode == 79
    recovered = EffectJournal(LocalEventStore(tmp_path, create=False))
    state = recovered.inspect(intent)
    assert state.phase is EffectPhase.CLAIMED
    assert len(LocalEventStore(destination, create=False).read_events(SCOPE)) == 1
    with pytest.raises(EffectError, match="reconciliation"):
        recovered.dispatch_remote(
            intent,
            binding,
            WORKER,
            grant,
            COORDINATOR,
            receiver,
            payload,
            authority=authority,
            now=NOW,
        )
    for changed in (
        replace(receiver, target_account="different"),
        replace(receiver, qualification_digest="b" * 64),
        replace(receiver, resource=replace(RESOURCE, object_id="elsewhere")),
    ):
        with pytest.raises(EffectError):
            recovered.reconcile_remote(
                intent, state.claim.claim_id, COORDINATOR, changed, authority=authority, now=NOW
            )
    assert recovered.inspect(intent) == state
    for _ in range(2):
        result = recovered.reconcile_remote(
            intent,
            state.claim.claim_id,
            COORDINATOR,
            _receiver(destination),
            authority=authority,
            now=NOW,
        )
        assert result.phase is EffectPhase.APPLIED
        assert result.observation.observed_version == "v2"
    assert len(store.read_events(SCOPE, kinds=("effect.consumed",))) == 1
    assert all("reviewed contract" not in row.payload_json for row in store.read_events(SCOPE))


def test_unqualified_dispatch_and_missing_remote_outcome_do_not_allow_retry(tmp_path):
    destination = tmp_path / "remote"
    destination.mkdir(mode=0o700)
    remote = LocalEventStore(destination)
    receiver = _receiver(destination)
    payload = b"reviewed contract"
    store, binding, intent, grant, authority = _session(
        tmp_path, payload=payload, preview=receiver.preview_digest(payload)
    )
    journal = EffectJournal(store)
    staged = journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    for observer, adapter, data in (
        (WORKER, receiver, payload),
        (COORDINATOR, receiver, b"different"),
        (COORDINATOR, replace(receiver, lookup=None), payload),
        (COORDINATOR, replace(receiver, qualification_digest="b" * 64), payload),
    ):
        with pytest.raises(EffectError):
            journal.dispatch_remote(
                intent,
                binding,
                WORKER,
                grant,
                observer,
                adapter,
                data,
                authority=authority,
                now=NOW,
            )
    assert journal.inspect(intent) == staged
    assert remote.read_events(SCOPE) == ()
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    pending = journal.reconcile_remote(
        intent, claim.claim_id, COORDINATOR, receiver, authority=authority, now=NOW
    )
    assert pending.phase is EffectPhase.CLAIMED
    assert journal.has_unresolved_claim(binding.lease)
    with pytest.raises(EffectError, match="reconciliation"):
        journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)


def _absent_file(tmp_path: Path):
    receiver = tmp_path / "receiver"
    receiver.mkdir(mode=0o700)
    target = receiver / "contract.json"
    data = b"reviewed new content"
    plan = LocalFilePlan.capture(SCOPE, receiver, target.name, data)
    store, binding, intent, grant, authority = _session(tmp_path, plan)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    return target, plan, data, store, binding, intent, grant, authority


def test_atomic_local_creation_requires_exact_payload_and_coordinator(tmp_path):
    target, plan, data, store, binding, intent, grant, authority = _absent_file(tmp_path)
    journal = EffectJournal(store)
    for coordinator, payload in ((WORKER, data), (COORDINATOR, b"wrong bytes")):
        with pytest.raises(EffectError):
            journal.dispatch_local_file(
                intent,
                binding,
                WORKER,
                grant,
                coordinator,
                plan,
                payload,
                authority=authority,
                now=NOW,
            )
    assert journal.inspect(intent).phase is EffectPhase.PREPARED
    assert list(target.parent.iterdir()) == []
    receipt = journal.dispatch_local_file(
        intent, binding, WORKER, grant, COORDINATOR, plan, data, authority=authority, now=NOW
    )
    assert receipt.state.phase is EffectPhase.APPLIED
    assert receipt.state.observation.observed_version == hashlib.sha256(data).hexdigest()
    assert target.read_bytes() == data
    assert target.stat().st_mode & 0o077 == 0
    assert list(target.parent.iterdir()) == [target]


def test_atomic_local_creation_never_replaces_a_racing_editor(tmp_path, monkeypatch):
    from alveo.storage._atomic import rename_no_replace

    target, plan, data, store, binding, intent, grant, authority = _absent_file(tmp_path)
    journal = EffectJournal(store)

    def competing_create(*args):
        target.write_bytes(b"editor")
        rename_no_replace(*args)

    monkeypatch.setattr("alveo.orchestration.effects.rename_no_replace", competing_create)
    with pytest.raises(EffectError):
        journal.dispatch_local_file(
            intent, binding, WORKER, grant, COORDINATOR, plan, data, authority=authority, now=NOW
        )
    assert target.read_bytes() == b"editor"
    assert list(target.parent.iterdir()) == [target]
    assert journal.has_unresolved_claim(binding.lease)


def test_local_creation_interrupted_after_rename_rebuilds_plan_from_intent(tmp_path, monkeypatch):
    target, plan, data, store, binding, intent, grant, authority = _absent_file(tmp_path)
    journal = EffectJournal(store)
    append = store.append

    def interrupt(scope, event, **options):
        if event.kind == "effect.consumed":
            raise OSError("lost receipt")
        return append(scope, event, **options)

    monkeypatch.setattr(store, "append", interrupt)
    with pytest.raises(OSError, match="lost receipt"):
        journal.dispatch_local_file(
            intent, binding, WORKER, grant, COORDINATOR, plan, data, authority=authority, now=NOW
        )
    assert target.read_bytes() == data
    reopened = EffectJournal(LocalEventStore(tmp_path, create=False))
    state = reopened.inspect(intent)
    assert state.phase is EffectPhase.CLAIMED
    with pytest.raises(EffectError):
        LocalFilePlan.recover(intent, state.binding, target.parent, "another.json")
    restored = LocalFilePlan.recover(intent, state.binding, target.parent, target.name)
    observed = reopened.reconcile_local_file(
        intent,
        restored,
        state.claim.claim_id,
        COORDINATOR,
        authority=authority,
        now=NOW,
        delivery_evidence_ref="verified-owner-observation",
    )
    assert observed.state.phase is EffectPhase.APPLIED
    assert len(store.read_events(SCOPE, kinds=("effect.consumed",))) == 1


def test_existing_local_file_yields_only_a_preimage_checked_handoff(tmp_path):
    target, data, plan = _local_effect(tmp_path)
    store, binding, intent, grant, authority = _session(tmp_path, plan)
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    handoff = journal.dispatch_local_file(
        intent, binding, WORKER, grant, COORDINATOR, plan, data, authority=authority, now=NOW
    )
    assert handoff.state.phase is EffectPhase.CLAIMED
    assert handoff.apply_to(target.read_bytes()) == data
    assert target.read_bytes() == b"old content"
    target.write_bytes(b"editor")
    with pytest.raises(EffectError):
        handoff.apply_to(target.read_bytes())
    assert target.read_bytes() == b"editor"
    assert journal.has_unresolved_claim(binding.lease)


def test_revocation_after_claim_before_remote_send_leaves_receiver_untouched(tmp_path, monkeypatch):
    destination = tmp_path / "remote"
    destination.mkdir(mode=0o700)
    remote = LocalEventStore(destination)
    receiver = _receiver(destination)
    payload = b"reviewed contract"
    store, binding, intent, grant, authority = _session(
        tmp_path, payload=payload, preview=receiver.preview_digest(payload)
    )
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    append = store.append

    def revoke_after_claim(scope, event, **options):
        row = append(scope, event, **options)
        if event.kind == "effect.dispatch-claimed":
            ApprovalLedger(store).revoke(grant, issuer=OWNER, authority=authority, now=NOW)
        return row

    monkeypatch.setattr(store, "append", revoke_after_claim)
    with pytest.raises(EffectError):
        journal.dispatch_remote(
            intent,
            binding,
            WORKER,
            grant,
            COORDINATOR,
            receiver,
            payload,
            authority=authority,
            now=NOW,
        )
    assert remote.read_events(SCOPE) == ()
    assert journal.has_unresolved_claim(binding.lease)


def test_receiver_lookup_requires_permission_for_original_audience(tmp_path):
    destination = tmp_path / "remote"
    destination.mkdir(mode=0o700)
    receiver = _receiver(destination)
    payload = b"reviewed contract"
    store, binding, intent, grant, authority = _session(
        tmp_path, payload=payload, preview=receiver.preview_digest(payload)
    )
    journal = EffectJournal(store)
    journal.stage(intent, binding, WORKER, grant, authority=authority, now=NOW)
    claim = journal.claim(intent, binding, WORKER, grant, authority=authority, now=NOW)
    receiver.send(intent, claim.claim_id, payload)

    def observation_authority(audience: str) -> EffectAuthority:
        resource = replace(RESOURCE, audience=audience, version="v2")
        action = Action(capability="effect", operation="reconcile")
        scope = PolicyScope(COORDINATOR, resource, action)
        rules = (PolicyRule("observe-current", scope, Disposition.ALLOW),)
        policy = PolicyContext(
            revision="policy-2",
            platform=rules,
            user_org=rules,
            project=rules,
            role=rules,
            skills_powers=rules,
            task=rules,
        )
        return replace(authority, resource=resource, policy=policy)

    def forbidden_lookup(intent, claim_id):
        pytest.fail("A different audience reached the receiver lookup")

    with pytest.raises(EffectError):
        journal.reconcile_remote(
            intent,
            claim.claim_id,
            COORDINATOR,
            replace(receiver, lookup=forbidden_lookup),
            authority=observation_authority("external"),
            now=NOW,
        )
    assert journal.has_unresolved_claim(binding.lease)
    result = journal.reconcile_remote(
        intent,
        claim.claim_id,
        COORDINATOR,
        receiver,
        authority=observation_authority("internal"),
        now=NOW,
    )
    assert result.phase is EffectPhase.APPLIED
