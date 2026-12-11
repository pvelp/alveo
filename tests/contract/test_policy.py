from dataclasses import replace
from typing import TypedDict, cast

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

PRINCIPAL = Principal(actor_id="worker-1", tenant_id="tenant-1", project_id="project-1")
RESOURCE = Resource(
    tenant_id="tenant-1",
    project_id="project-1",
    object_id="artifact-1",
    version="v1",
    audience="reviewers",
)
ACTION = Action(capability="artifact", operation="read")
SCOPE = PolicyScope(PRINCIPAL, RESOURCE, ACTION)
LAYERS = tuple(PolicyLayer)


class _LayerOverride(TypedDict, total=False):
    platform: tuple[PolicyRule, ...]
    user_org: tuple[PolicyRule, ...]
    project: tuple[PolicyRule, ...]
    role: tuple[PolicyRule, ...]
    skills_powers: tuple[PolicyRule, ...]
    task: tuple[PolicyRule, ...]


def _replace_layer(
    context: PolicyContext,
    layer: PolicyLayer,
    rules: tuple[PolicyRule, ...],
) -> PolicyContext:
    return replace(context, **cast(_LayerOverride, {layer.value: rules}))


def _permitting_context(scope: PolicyScope = SCOPE) -> PolicyContext:
    return PolicyContext(
        revision="policy-v1",
        platform=(PolicyRule("p-allow", scope, Disposition.ALLOW),),
        user_org=(PolicyRule("u-allow", scope, Disposition.ALLOW),),
        project=(PolicyRule("c-allow", scope, Disposition.ALLOW),),
        role=(PolicyRule("r-allow", scope, Disposition.ALLOW),),
        skills_powers=(PolicyRule("s-allow", scope, Disposition.ALLOW),),
        task=(PolicyRule("t-allow", scope, Disposition.ALLOW),),
    )


def test_allow_identifies_exact_scope_and_each_authorizing_rule() -> None:
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, _permitting_context())

    assert decision.disposition is Disposition.ALLOW
    assert decision.reason is DecisionReason.PERMITTED
    assert decision.policy_revision == "policy-v1"
    assert decision.effective_scope == SCOPE
    assert [match.layer for match in decision.matching_rules] == list(LAYERS)
    assert [match.rule_id for match in decision.matching_rules] == [
        "p-allow",
        "u-allow",
        "c-allow",
        "r-allow",
        "s-allow",
        "t-allow",
    ]


@pytest.mark.parametrize("layer", LAYERS)
def test_every_layer_must_explicitly_permit_the_request(layer: PolicyLayer) -> None:
    context = _replace_layer(_permitting_context(), layer, ())
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.MISSING_PERMISSION
    assert decision.missing_layers == (layer,)
    assert decision.effective_scope is None


def test_no_configured_grants_deny_by_default() -> None:
    context = PolicyContext(revision="policy-v1")
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.MISSING_PERMISSION
    assert decision.missing_layers == LAYERS
    assert decision.matching_rules == ()


@pytest.mark.parametrize("layer", LAYERS)
def test_matching_deny_overrides_allows_and_approval_requirements(layer: PolicyLayer) -> None:
    context = _permitting_context()
    rules = (
        PolicyRule("same-layer-allow", SCOPE, Disposition.ALLOW),
        PolicyRule("explicit-deny", SCOPE, Disposition.DENY),
        PolicyRule("same-layer-approval", SCOPE, Disposition.NEEDS_APPROVAL),
    )

    decision = evaluate(
        PRINCIPAL,
        RESOURCE,
        ACTION,
        _replace_layer(context, layer, rules),
    )
    reordered = evaluate(
        PRINCIPAL,
        RESOURCE,
        ACTION,
        _replace_layer(context, layer, tuple(reversed(rules))),
    )

    assert decision == reordered
    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.EXPLICIT_DENY
    assert decision.effective_scope is None
    assert [
        (match.layer, match.rule_id)
        for match in decision.matching_rules
        if match.disposition is Disposition.DENY
    ] == [(layer, "explicit-deny")]


def test_approval_requirement_cannot_be_removed_by_an_allow() -> None:
    context = _permitting_context()
    context = replace(
        context,
        project=(*context.project, PolicyRule("gate", SCOPE, Disposition.NEEDS_APPROVAL)),
    )
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.NEEDS_APPROVAL
    assert decision.reason is DecisionReason.APPROVAL_REQUIRED
    assert decision.effective_scope == SCOPE
    assert "gate" in {match.rule_id for match in decision.matching_rules}


def test_deny_for_a_different_resource_does_not_apply() -> None:
    context = _permitting_context()
    retired_scope = replace(SCOPE, resource=replace(RESOURCE, version="retired"))
    context = replace(
        context,
        platform=(*context.platform, PolicyRule("retired", retired_scope, Disposition.DENY)),
    )
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.ALLOW
    assert "retired" not in {match.rule_id for match in decision.matching_rules}


def test_approval_does_not_replace_a_missing_permission() -> None:
    context = replace(
        _permitting_context(),
        project=(PolicyRule("gate", SCOPE, Disposition.NEEDS_APPROVAL),),
        task=(),
    )
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.MISSING_PERMISSION
    assert decision.missing_layers == (PolicyLayer.TASK,)


@pytest.mark.parametrize(
    "scope",
    [
        replace(SCOPE, principal=replace(PRINCIPAL, actor_id="worker-2")),
        PolicyScope(
            replace(PRINCIPAL, tenant_id="tenant-2"),
            replace(RESOURCE, tenant_id="tenant-2"),
            ACTION,
        ),
        PolicyScope(
            replace(PRINCIPAL, project_id="project-2"),
            replace(RESOURCE, project_id="project-2"),
            ACTION,
        ),
        replace(SCOPE, resource=replace(RESOURCE, object_id="artifact-2")),
        replace(SCOPE, resource=replace(RESOURCE, version="v2")),
        replace(SCOPE, resource=replace(RESOURCE, audience="contributors")),
        replace(SCOPE, action=replace(ACTION, operation="list")),
        replace(SCOPE, action=replace(ACTION, capability="workspace")),
    ],
)
def test_permission_cannot_be_reused_outside_its_exact_scope(scope: PolicyScope) -> None:
    decision = evaluate(scope.principal, scope.resource, scope.action, _permitting_context())

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.MISSING_PERMISSION
    assert decision.missing_layers == LAYERS


@pytest.mark.parametrize(
    "resource",
    [
        replace(RESOURCE, tenant_id="tenant-2"),
        replace(RESOURCE, project_id="project-2"),
    ],
)
def test_inconsistent_principal_and_resource_scope_denies_even_with_matching_rules(
    resource: Resource,
) -> None:
    context = _permitting_context(PolicyScope(PRINCIPAL, resource, ACTION))
    decision = evaluate(PRINCIPAL, resource, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.SCOPE_MISMATCH
    assert decision.effective_scope is None


def test_untrusted_resource_label_has_no_authority() -> None:
    resource = replace(RESOURCE, object_id="imported-document-approved")
    decision = evaluate(PRINCIPAL, resource, ACTION, _permitting_context())

    assert decision.disposition is Disposition.DENY
    assert decision.matching_rules == ()


def test_wildcard_like_rule_matches_only_a_literal_identifier() -> None:
    wildcard = replace(RESOURCE, object_id="*")
    context = _permitting_context(PolicyScope(PRINCIPAL, wildcard, ACTION))
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.matching_rules == ()


@pytest.mark.parametrize("value", ["", " ", " project-1 "])
def test_ambiguous_scope_denies_even_if_a_rule_uses_it(value: str) -> None:
    principal = replace(PRINCIPAL, project_id=value)
    resource = replace(RESOURCE, project_id=value)
    context = _permitting_context(PolicyScope(principal, resource, ACTION))
    decision = evaluate(principal, resource, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.INVALID_SCOPE


def test_unversioned_policy_is_denied() -> None:
    decision = evaluate(
        PRINCIPAL,
        RESOURCE,
        ACTION,
        replace(_permitting_context(), revision=""),
    )

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.INVALID_POLICY


@pytest.mark.parametrize(
    "rule",
    [
        PolicyRule("", SCOPE, Disposition.ALLOW),
        PolicyRule("malformed", SCOPE, cast(Disposition, "allow")),
    ],
)
def test_malformed_rule_does_not_authorize_an_exact_request(rule: PolicyRule) -> None:
    context = replace(_permitting_context(), task=(rule,))
    decision = evaluate(PRINCIPAL, RESOURCE, ACTION, context)

    assert decision.disposition is Disposition.DENY
    assert decision.reason is DecisionReason.INVALID_POLICY
