from dataclasses import replace
from pathlib import Path

import pytest

from alveo.security.approvals import ApprovalError, EffectAuthority, EffectIntent
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.gates import (
    GateKind,
    GateRequirement,
    evaluate_gate,
    record_waiver,
    waiver_satisfies_gate,
)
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
from alveo.storage import LocalEventStore, supports_fixed_wal

EXECUTOR = Principal(actor_id="executor", tenant_id="tenant", project_id="project")
OWNER = replace(EXECUTOR, actor_id="owner")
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
    target_account="workspace",
    payload_digest="a" * 64,
    preview_digest="b" * 64,
    context_revision="context-1",
    policy_revision="policy-1",
)
OPTIONAL = GateRequirement(
    gate_id="optional-check",
    kind=GateKind.OPTIONAL_CHECK,
    intent=INTENT,
    waiver_allowed=True,
)


def _authority(waiver: Disposition = Disposition.ALLOW) -> EffectAuthority:
    rules = (
        PolicyRule(
            "effect",
            INTENT.scope,
            Disposition.NEEDS_APPROVAL,
            required_gates=(GateDeclaration(OPTIONAL.gate_id, GateKind.OPTIONAL_CHECK, True),),
        ),
        PolicyRule(
            "waive",
            PolicyScope(OWNER, RESOURCE, Action(capability="gate", operation="waive")),
            waiver,
        ),
    )
    return EffectAuthority(
        roster=AuthorityRoster(
            tenant_id="tenant",
            project_id="project",
            assignments=(
                AuthorityAssignment(OWNER, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
                AuthorityAssignment(EXECUTOR, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            ),
        ),
        policy=PolicyContext(
            revision="policy-1",
            platform=rules,
            user_org=rules,
            project=rules,
            role=rules,
            skills_powers=rules,
            task=rules,
        ),
        resource=RESOURCE,
        action=ACTION,
        target_account="workspace",
        context_revision="context-1",
    )


@pytest.mark.parametrize(
    "kind",
    [
        GateKind.DANGEROUS_ACTION,
        GateKind.NORM_CHANGE,
        GateKind.REQUIREMENT_CHANGE,
        GateKind.CONTRACT_CHANGE,
        GateKind.TEAM_EXPANSION,
        GateKind.RIGHTS_EXPANSION,
        GateKind.EXTERNAL_WRITE,
        GateKind.PUBLICATION,
    ],
)
def test_material_transitions_require_exact_human_approval(kind: GateKind) -> None:
    requirement = replace(OPTIONAL, kind=kind)
    assert evaluate_gate(requirement, Disposition.ALLOW, check_passed=True) is (
        Disposition.NEEDS_APPROVAL
    )


def test_gate_cannot_clear_a_current_policy_denial() -> None:
    assert evaluate_gate(OPTIONAL, Disposition.DENY, check_passed=True) is Disposition.DENY


def test_hard_controls_block_until_a_trusted_check_passes() -> None:
    requirement = replace(OPTIONAL, kind=GateKind.HARD_SECURITY_CONTROL)
    assert evaluate_gate(requirement, Disposition.ALLOW) is Disposition.DENY
    assert evaluate_gate(requirement, Disposition.NEEDS_APPROVAL, check_passed=True) is (
        Disposition.NEEDS_APPROVAL
    )


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_only_permitted_human_can_waive_declared_optional_check(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    for requirement, signer, authority, reason in (
        (replace(OPTIONAL, kind=GateKind.HARD_SECURITY_CONTROL), OWNER, _authority(), "reason"),
        (replace(OPTIONAL, kind=GateKind.INDEPENDENT_REVIEW), OWNER, _authority(), "reason"),
        (replace(OPTIONAL, waiver_allowed=False), OWNER, _authority(), "reason"),
        (OPTIONAL, EXECUTOR, _authority(), "reason"),
        (OPTIONAL, OWNER, _authority(Disposition.NEEDS_APPROVAL), "reason"),
        (OPTIONAL, OWNER, _authority(), " "),
    ):
        with pytest.raises(ApprovalError):
            record_waiver(store, requirement, issuer=signer, authority=authority, reason=reason)

    waiver = record_waiver(
        store,
        OPTIONAL,
        issuer=OWNER,
        authority=_authority(),
        reason="Equivalent check recorded.",
    )
    assert waiver.event.kind == "gate.waived"
    assert waiver.issuer == OWNER
    assert waiver.reason == "Equivalent check recorded."
    assert waiver_satisfies_gate(store, waiver, OPTIONAL, authority=_authority())
    assert not waiver_satisfies_gate(
        store,
        waiver,
        replace(OPTIONAL, gate_id="other"),
        authority=_authority(),
    )
    assert not waiver_satisfies_gate(
        store,
        waiver,
        OPTIONAL,
        authority=replace(_authority(), context_revision="new"),
    )
    assert not waiver_satisfies_gate(
        store,
        waiver,
        OPTIONAL,
        authority=_authority(Disposition.DENY),
    )
    assert not waiver_satisfies_gate(
        store,
        replace(waiver, reason="different"),
        OPTIONAL,
        authority=_authority(),
    )


def test_gate_requires_typed_check_result_and_independent_review():
    hard = replace(OPTIONAL, kind=GateKind.HARD_SECURITY_CONTROL)
    assert evaluate_gate(hard, Disposition.ALLOW, check_passed="pending") is Disposition.DENY
    independent = replace(OPTIONAL, kind=GateKind.INDEPENDENT_REVIEW)
    assert evaluate_gate(independent, Disposition.ALLOW) is Disposition.DENY
    assert evaluate_gate(independent, Disposition.ALLOW, check_passed=True) is Disposition.ALLOW
    assert evaluate_gate(hard, "allow", check_passed=True) is Disposition.DENY


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_reservation_and_fenced_recheck_enforce_current_gate_evidence(tmp_path):
    from datetime import UTC, datetime, timedelta

    from alveo.security.approvals import ApprovalLedger, ReservationOutcome
    from alveo.security.gates import GateCheck

    store = LocalEventStore(tmp_path)
    ledger = ApprovalLedger(store)
    now = datetime(2026, 12, 11, tzinfo=UTC)
    owner_rule = PolicyRule(
        "issue",
        PolicyScope(OWNER, RESOURCE, Action(capability="approval", operation="issue")),
        Disposition.ALLOW,
    )
    initial = _authority()
    declarations = (
        GateDeclaration("hard-control", GateKind.HARD_SECURITY_CONTROL),
        GateDeclaration("external-write", GateKind.EXTERNAL_WRITE),
        GateDeclaration(OPTIONAL.gate_id, GateKind.OPTIONAL_CHECK, True),
    )
    rules = (
        replace(initial.policy.platform[0], required_gates=declarations),
        *initial.policy.platform[1:],
        owner_rule,
    )
    policy = replace(
        initial.policy,
        **{
            name: rules
            for name in ("platform", "user_org", "project", "role", "skills_powers", "task")
        },
    )
    gate = replace(
        OPTIONAL, gate_id="hard-control", kind=GateKind.HARD_SECURITY_CONTROL, waiver_allowed=False
    )
    material = replace(
        OPTIONAL, gate_id="external-write", kind=GateKind.EXTERNAL_WRITE, waiver_allowed=False
    )
    authority = replace(
        initial, policy=policy, gates=(GateCheck(gate), GateCheck(material), GateCheck(OPTIONAL))
    )
    grant = ledger.issue(
        INTENT,
        presented=INTENT,
        issuer=OWNER,
        authority=authority,
        issued_at=now,
        expires_at=now + timedelta(minutes=5),
        nonce="f" * 32,
    )
    binding = {"package": "approved"}

    def reserve(live):
        return ledger.authorize_effect(
            INTENT, EXECUTOR, grant, authority=live, now=now, dispatch_binding=binding
        )

    with pytest.raises(ApprovalError, match="gate"):
        reserve(authority)
    with pytest.raises(ApprovalError, match="gate"):
        reserve(replace(authority, gates=()))
    with pytest.raises(ApprovalError, match="gate"):
        reserve(
            replace(
                authority,
                gates=(
                    GateCheck(
                        replace(gate, intent=replace(INTENT, context_revision="other")),
                        check_passed=True,
                    ),
                ),
            )
        )
    passed = replace(
        authority,
        gates=(GateCheck(gate, check_passed=True), GateCheck(material), GateCheck(OPTIONAL)),
    )
    with pytest.raises(ApprovalError, match="waiver"):
        reserve(passed)
    waiver = record_waiver(
        store, OPTIONAL, issuer=OWNER, authority=authority, reason="Equivalent check recorded."
    )
    passed = replace(passed, gates=(*passed.gates[:2], GateCheck(OPTIONAL, waiver=waiver)))
    assert reserve(passed).outcome is ReservationOutcome.RESERVED
    assert reserve(replace(passed, gates=tuple(reversed(passed.gates)))).outcome is (
        ReservationOutcome.RECORDED
    )
    with pytest.raises(ApprovalError, match="gate"):
        ledger.check_reserved_effect(
            INTENT, EXECUTOR, grant, dispatch_binding=binding, authority=authority, now=now
        )
    for changed in (
        passed.gates[1:],
        (GateCheck(replace(gate, kind=GateKind.CONTRACT_CHANGE)), *passed.gates[1:]),
        (*passed.gates[:2], GateCheck(replace(OPTIONAL, waiver_allowed=False), check_passed=True)),
    ):
        with pytest.raises(ApprovalError, match="gate"):
            ledger.check_reserved_effect(
                INTENT,
                EXECUTOR,
                grant,
                dispatch_binding=binding,
                authority=replace(passed, gates=changed),
                now=now,
            )
    assert (
        ledger.check_reserved_effect(
            INTENT, EXECUTOR, grant, dispatch_binding=binding, authority=passed, now=now
        ).kind
        == "effect.reserved"
    )


def test_effect_gate_policy_must_be_explicit_and_unweakened_across_layers(tmp_path):
    from datetime import UTC, datetime, timedelta

    from alveo.security.approvals import ApprovalLedger
    from alveo.security.policy import GateDeclaration

    base = _authority()
    issue = PolicyRule(
        "issue",
        PolicyScope(OWNER, RESOURCE, Action(capability="approval", operation="issue")),
        Disposition.ALLOW,
    )
    layers = ("platform", "user_org", "project", "role", "skills_powers", "task")
    rules = (*base.policy.platform, issue)
    policy = replace(base.policy, **{layer: rules for layer in layers})
    now = datetime(2026, 12, 11, tzinfo=UTC)
    ledger = ApprovalLedger(LocalEventStore(tmp_path))

    def approve(current):
        return ledger.issue(
            INTENT,
            presented=INTENT,
            issuer=OWNER,
            authority=replace(base, policy=current, gates=()),
            issued_at=now,
            expires_at=now + timedelta(hours=1),
            nonce="d" * 32,
        )

    missing = replace(policy, user_org=tuple(replace(rule, required_gates=None) for rule in rules))
    with pytest.raises(ApprovalError, match="owner.*gate"):
        approve(missing)
    declaration = GateDeclaration("os-boundary", GateKind.HARD_SECURITY_CONTROL)
    platform = (replace(rules[0], required_gates=(declaration,)), *rules[1:])
    owner = (replace(rules[0], required_gates=()), *rules[1:])
    live = replace(
        policy, **{layer: platform if layer == "platform" else owner for layer in layers}
    )
    grant = approve(live)
    with pytest.raises(ApprovalError, match="gate"):
        ledger.authorize_effect(
            INTENT, EXECUTOR, grant, authority=replace(base, policy=live, gates=()), now=now
        )
    weakened = replace(live, platform=owner)
    with pytest.raises(ApprovalError, match="gates changed"):
        ledger.authorize_effect(
            INTENT, EXECUTOR, grant, authority=replace(base, policy=weakened, gates=()), now=now
        )
