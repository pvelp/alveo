import pytest
from pydantic import ValidationError

from alveo.orchestration.routing import (
    ExecutionMode,
    RouteGate,
    RouteReason,
    RouteRequest,
    WorkflowProfile,
    WorkKind,
    route_work,
)
from alveo.security.policy import Disposition


@pytest.mark.parametrize("mode", ["solo", "fixed", "elastic"])
@pytest.mark.parametrize("preferred", ["direct", "standard", "spec", "mission"])
def test_team_mode_and_workflow_profile_are_independent(
    mode: ExecutionMode,
    preferred: WorkflowProfile,
) -> None:
    decision = route_work(
        RouteRequest(
            mode=mode,
            work="read-only",
            risk="low",
            allow_direct=("read-only",),
            preferred_profile=preferred,
            policy_disposition=Disposition.ALLOW,
        )
    )

    assert decision.mode == mode
    assert decision.profile == preferred
    assert decision.gates == ()


@pytest.mark.parametrize(
    ("work", "minimum"),
    [
        ("read-only", "direct"),
        ("trivial-operations", "direct"),
        ("planned-work", "standard"),
        ("spec-change", "spec"),
        ("long-running", "mission"),
    ],
)
def test_fallback_is_deterministic_for_valid_classified_work(
    work: WorkKind,
    minimum: WorkflowProfile,
) -> None:
    request = RouteRequest(
        work=work,
        risk="low",
        allow_direct=("read-only", "trivial-operations"),
        policy_disposition=Disposition.ALLOW,
    )

    decision = route_work(request)

    assert decision == route_work(request)
    assert decision.profile == minimum
    assert decision.minimum_profile == minimum
    assert decision.reason is RouteReason.DEFAULT_PROFILE


def test_low_risk_read_with_no_direct_permission_falls_back_to_standard() -> None:
    decision = route_work(RouteRequest(work="read-only", risk="low", preferred_profile="direct"))

    assert decision.profile == "standard"
    assert decision.reason is RouteReason.MINIMUM_PROFILE


def test_trivial_operations_permission_does_not_cover_reads() -> None:
    decision = route_work(
        RouteRequest(work="read-only", risk="low", allow_direct=("trivial-operations",))
    )

    assert decision.profile == "standard"


def test_standard_risk_cannot_use_direct_even_with_config_permission() -> None:
    decision = route_work(
        RouteRequest(
            work="read-only",
            risk="standard",
            preferred_profile="direct",
            allow_direct=("read-only",),
        )
    )

    assert decision.profile == "standard"
    assert decision.reason is RouteReason.MINIMUM_PROFILE


@pytest.mark.parametrize("preference", ["direct", "standard"])
def test_high_risk_overrides_shallow_profile_and_routes_to_elevated_policy(
    preference: WorkflowProfile,
) -> None:
    decision = route_work(
        RouteRequest(
            work="read-only",
            risk="high",
            preferred_profile=preference,
            allow_direct=("read-only",),
            policy_disposition=Disposition.ALLOW,
        )
    )

    assert decision.profile == "spec"
    assert decision.gates == (RouteGate.ELEVATED_POLICY_REVIEW, RouteGate.HUMAN_REVIEW)
    assert decision.reason is RouteReason.MINIMUM_PROFILE


def test_high_risk_cannot_lower_a_mission_profile() -> None:
    decision = route_work(RouteRequest(work="long-running", risk="high", preferred_profile="spec"))

    assert decision.profile == "mission"
    assert RouteGate.ELEVATED_POLICY_REVIEW in decision.gates


@pytest.mark.parametrize(
    ("disposition", "gate"),
    [
        (None, RouteGate.POLICY_CHECK),
        (Disposition.DENY, RouteGate.POLICY_DENIED),
        (Disposition.NEEDS_APPROVAL, RouteGate.HUMAN_APPROVAL),
    ],
)
def test_a_profile_preference_cannot_clear_a_policy_gate(
    disposition: Disposition | None,
    gate: RouteGate,
) -> None:
    decision = route_work(
        RouteRequest(
            work="read-only",
            risk="low",
            allow_direct=("read-only",),
            preferred_profile="mission",
            policy_disposition=disposition,
        )
    )

    assert decision.profile == "mission"
    assert decision.gates == (gate,)


def test_solo_independent_review_requires_human_and_preserves_mode() -> None:
    decision = route_work(
        RouteRequest(
            mode="solo",
            work="planned-work",
            risk="low",
            requires_independent_review=True,
            policy_disposition=Disposition.ALLOW,
        )
    )

    assert decision.mode == "solo"
    assert decision.gates == (RouteGate.HUMAN_REVIEW,)


@pytest.mark.parametrize("mode", ["fixed", "elastic"])
def test_team_independent_review_is_still_required(mode: ExecutionMode) -> None:
    decision = route_work(
        RouteRequest(
            mode=mode,
            work="spec-change",
            risk="standard",
            requires_independent_review=False,
            policy_disposition=Disposition.ALLOW,
        )
    )

    assert decision.mode == mode
    assert decision.gates == (RouteGate.INDEPENDENT_REVIEW,)


@pytest.mark.parametrize(
    "values",
    [
        {"risk": "unset"},
        {"mode": "automatic"},
        {"work": "other"},
        {"preferred_profile": "custom"},
        {"allow_direct": ("planned-work",)},
        {"policy_disposition": "allow"},
        {"requires_independent_review": "false"},
        {"force": True},
    ],
)
def test_route_input_rejects_unknown_or_untyped_preferences(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RouteRequest.model_validate({"work": "read-only", "risk": "low", **values})


def test_routing_explanation_serializes_to_stable_metadata() -> None:
    request = RouteRequest(work="read-only", risk="low", allow_direct=("read-only",))

    assert route_work(request).to_dict() == {
        "mode": "solo",
        "profile": "direct",
        "minimum_profile": "direct",
        "reason": "default-profile",
        "gates": ["policy-check"],
    }
