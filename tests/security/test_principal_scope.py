from dataclasses import replace

import pytest

from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityReason,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
    authorize_action,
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

ACTOR = Principal(actor_id="executor", tenant_id="tenant", project_id="project")
RESOURCE = Resource(
    tenant_id="tenant",
    project_id="project",
    object_id="contract",
    version="v1",
    audience="internal",
)
ACTION = Action(capability="contract", operation="update")
SCOPE = PolicyScope(ACTOR, RESOURCE, ACTION)
ROSTER = AuthorityRoster(
    tenant_id="tenant",
    project_id="project",
    assignments=(AuthorityAssignment(ACTOR, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),),
)


def _policy(disposition: Disposition) -> PolicyContext:
    rules = (PolicyRule("rule-1", SCOPE, disposition),)
    return PolicyContext(
        revision="policy-2",
        platform=rules,
        user_org=rules,
        project=rules,
        role=rules,
        skills_powers=rules,
        task=rules,
    )


def test_current_scope_and_registered_actor_are_passed_to_policy() -> None:
    decision = authorize_action(
        ACTOR,
        SCOPE,
        RESOURCE,
        ACTION,
        AuthorityRole.EXECUTOR,
        ROSTER,
        _policy(Disposition.NEEDS_APPROVAL),
    )
    assert decision.disposition is Disposition.NEEDS_APPROVAL
    assert decision.reason is AuthorityReason.POLICY
    assert decision.policy is not None
    assert decision.policy.policy_revision == "policy-2"
    assert decision.policy.effective_scope == SCOPE


@pytest.mark.parametrize("principal", [None, replace(ACTOR, actor_id="imposter")])
def test_untrusted_claim_cannot_supply_a_missing_or_different_identity(
    principal: Principal | None,
) -> None:
    decision = authorize_action(
        principal,
        SCOPE,
        RESOURCE,
        ACTION,
        AuthorityRole.EXECUTOR,
        ROSTER,
        _policy(Disposition.ALLOW),
    )
    assert decision.disposition is Disposition.DENY
    assert decision.reason is AuthorityReason.IDENTITY
    assert decision.policy is None


@pytest.mark.parametrize(
    "resource",
    [
        replace(RESOURCE, tenant_id="elsewhere"),
        replace(RESOURCE, project_id="elsewhere"),
        replace(RESOURCE, object_id="elsewhere"),
        replace(RESOURCE, version="v2"),
        replace(RESOURCE, audience="public"),
    ],
)
def test_exact_resource_must_match_current_resolved_scope(resource: Resource) -> None:
    decision = authorize_action(
        ACTOR,
        SCOPE,
        resource,
        ACTION,
        AuthorityRole.EXECUTOR,
        ROSTER,
        _policy(Disposition.ALLOW),
    )
    assert decision.disposition is Disposition.DENY
    assert decision.reason is AuthorityReason.RESOURCE_OR_ACTION


def test_current_operation_is_bound_to_the_claim() -> None:
    decision = authorize_action(
        ACTOR,
        SCOPE,
        RESOURCE,
        replace(ACTION, operation="delete"),
        AuthorityRole.EXECUTOR,
        ROSTER,
        _policy(Disposition.ALLOW),
    )
    assert decision.disposition is Disposition.DENY


@pytest.mark.parametrize(
    "role",
    [
        AuthorityRole.HUMAN_APPROVER,
        AuthorityRole.REVIEWER,
        AuthorityRole.COORDINATOR,
        AuthorityRole.RELEASE,
    ],
)
def test_executor_cannot_be_used_as_another_authority(role: AuthorityRole) -> None:
    decision = authorize_action(
        ACTOR,
        SCOPE,
        RESOURCE,
        ACTION,
        role,
        ROSTER,
        _policy(Disposition.ALLOW),
    )
    assert decision.disposition is Disposition.DENY
    assert decision.reason is AuthorityReason.ROLE


def test_roster_refuses_dual_roles_and_nonhuman_approvers() -> None:
    with pytest.raises(ValueError):
        replace(
            ROSTER,
            assignments=(
                *ROSTER.assignments,
                AuthorityAssignment(ACTOR, AuthorityRole.REVIEWER, IdentityKind.SERVICE),
            ),
        )
    with pytest.raises(ValueError):
        replace(
            ROSTER,
            assignments=(
                AuthorityAssignment(ACTOR, AuthorityRole.HUMAN_APPROVER, IdentityKind.SERVICE),
            ),
        )


def test_role_membership_does_not_override_current_policy_denial() -> None:
    decision = authorize_action(
        ACTOR,
        SCOPE,
        RESOURCE,
        ACTION,
        AuthorityRole.EXECUTOR,
        ROSTER,
        _policy(Disposition.DENY),
    )
    assert decision.disposition is Disposition.DENY
    assert decision.reason is AuthorityReason.POLICY


def test_roster_does_not_change_after_input_container_is_reused():
    original = list(ROSTER.assignments)
    snapshot = replace(ROSTER, assignments=original)
    added = replace(ACTOR, actor_id="other")
    original.append(AuthorityAssignment(added, AuthorityRole.EXECUTOR, IdentityKind.SERVICE))
    assert not snapshot.has_role(added, AuthorityRole.EXECUTOR)


@pytest.mark.parametrize("actor_id", ["", " actor", "actor\nname"])
def test_roster_refuses_ambiguous_identity_even_before_policy_check(actor_id):
    assignment = AuthorityAssignment(
        replace(ACTOR, actor_id=actor_id), AuthorityRole.EXECUTOR, IdentityKind.SERVICE
    )
    with pytest.raises(ValueError):
        replace(ROSTER, assignments=(assignment,))
