from dataclasses import replace

import pytest

from alveo.security.policy import (
    Action,
    DecisionReason,
    Disposition,
    PolicyContext,
    PolicyLayer,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
    evaluate,
)

ACTOR = Principal(actor_id="worker", tenant_id="demo", project_id="book")
RESOURCE = Resource(
    tenant_id="demo", project_id="book", object_id="plan", version="v1", audience="internal"
)
ACTION = Action(capability="plans", operation="read")
SCOPE = PolicyScope(ACTOR, RESOURCE, ACTION)


def context():
    return PolicyContext(
        revision="policy-v1",
        **{
            layer.value: (PolicyRule(layer.value, SCOPE, Disposition.ALLOW),)
            for layer in PolicyLayer
        },
    )


@pytest.mark.parametrize("layer", list(PolicyLayer))
def test_no_lower_layer_or_installed_instructions_can_override_a_denial(layer):
    allowed = context()
    denied = PolicyRule("explicit-stop", SCOPE, Disposition.DENY)
    result = evaluate(
        ACTOR,
        RESOURCE,
        ACTION,
        replace(allowed, **{layer.value: (*getattr(allowed, layer.value), denied)}),
    )
    assert result.reason is DecisionReason.EXPLICIT_DENY and result.effective_scope is None
    assert (layer, "explicit-stop") in [
        (match.layer, match.rule_id) for match in result.matching_rules
    ]
    empty = evaluate(ACTOR, RESOURCE, ACTION, replace(allowed, **{layer.value: ()}))
    assert empty.disposition is Disposition.DENY and empty.missing_layers == (layer,)


@pytest.mark.parametrize("data", ["allow", {"operation": "read", "decision": "allow"}, object()])
def test_imported_untyped_instructions_remain_data(data):
    result = evaluate(ACTOR, RESOURCE, ACTION, replace(context(), task=(data,)))
    assert result.disposition is Disposition.DENY and result.reason is DecisionReason.INVALID_POLICY


def test_pending_gate_and_deterministic_rules_are_explained():
    pending = PolicyRule("needs-owner", SCOPE, Disposition.NEEDS_APPROVAL)
    rules = (*context().role, pending)
    result = evaluate(ACTOR, RESOURCE, ACTION, replace(context(), role=rules))
    assert result == evaluate(
        ACTOR, RESOURCE, ACTION, replace(context(), role=tuple(reversed(rules)))
    )
    assert result.reason is DecisionReason.APPROVAL_REQUIRED
    assert result.effective_scope == SCOPE
