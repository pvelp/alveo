"""Pure routing decisions for classified work."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from alveo.config.models import ConfigModel
from alveo.security.policy import Disposition

type ExecutionMode = Literal["solo", "fixed", "elastic"]
type WorkflowProfile = Literal["direct", "standard", "spec", "mission"]
type WorkKind = Literal[
    "read-only", "trivial-operations", "planned-work", "spec-change", "long-running"
]
type RiskLevel = Literal["low", "standard", "high"]
type DirectWorkKind = Literal["read-only", "trivial-operations"]

_PROFILE_DEPTH: dict[WorkflowProfile, int] = {"direct": 0, "standard": 1, "spec": 2, "mission": 3}
_WORK_MINIMUM: dict[WorkKind, WorkflowProfile] = {
    "read-only": "direct",
    "trivial-operations": "direct",
    "planned-work": "standard",
    "spec-change": "spec",
    "long-running": "mission",
}
_RISK_MINIMUM: dict[RiskLevel, WorkflowProfile] = {
    "low": "direct",
    "standard": "standard",
    "high": "spec",
}


class RouteGate(StrEnum):
    POLICY_CHECK = "policy-check"
    POLICY_DENIED = "policy-denied"
    HUMAN_APPROVAL = "human-approval"
    ELEVATED_POLICY_REVIEW = "elevated-policy-review"
    HUMAN_REVIEW = "human-review"
    INDEPENDENT_REVIEW = "independent-review"


class RouteReason(StrEnum):
    DEFAULT_PROFILE = "default-profile"
    PREFERRED_PROFILE = "preferred-profile"
    MINIMUM_PROFILE = "minimum-profile"


_POLICY_GATES: dict[Disposition | None, tuple[RouteGate, ...]] = {
    None: (RouteGate.POLICY_CHECK,),
    Disposition.DENY: (RouteGate.POLICY_DENIED,),
    Disposition.NEEDS_APPROVAL: (RouteGate.HUMAN_APPROVAL,),
    Disposition.ALLOW: (),
}


class RouteRequest(ConfigModel):
    """Routing metadata assembled by the caller.

    The trusted caller supplies the work and risk classification, the configured
    direct categories, review requirements, and any disposition obtained from
    policy evaluation. A profile preference cannot change those inputs.
    """

    mode: ExecutionMode = "solo"
    work: WorkKind
    risk: RiskLevel
    preferred_profile: WorkflowProfile | None = None
    allow_direct: tuple[DirectWorkKind, ...] = ()
    requires_independent_review: bool = False
    policy_disposition: Disposition | None = None


@dataclass(frozen=True, slots=True)
class RouteDecision:
    """An explanation of the selected route and its outstanding requirements."""

    mode: ExecutionMode
    profile: WorkflowProfile
    minimum_profile: WorkflowProfile
    reason: RouteReason
    gates: tuple[RouteGate, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "profile": self.profile,
            "minimum_profile": self.minimum_profile,
            "reason": self.reason.value,
            "gates": [gate.value for gate in self.gates],
        }


def route_work(request: RouteRequest) -> RouteDecision:
    """Choose a profile and report requirements for later admission."""
    work_minimum = _WORK_MINIMUM[request.work]
    if work_minimum == "direct" and request.work not in request.allow_direct:
        work_minimum = "standard"
    minimum = max(work_minimum, _RISK_MINIMUM[request.risk], key=_PROFILE_DEPTH.__getitem__)

    preferred = request.preferred_profile
    if preferred is None:
        selected, reason = minimum, RouteReason.DEFAULT_PROFILE
    elif _PROFILE_DEPTH[preferred] < _PROFILE_DEPTH[minimum]:
        selected, reason = minimum, RouteReason.MINIMUM_PROFILE
    else:
        selected, reason = preferred, RouteReason.PREFERRED_PROFILE

    gates = list(_POLICY_GATES[request.policy_disposition])
    if request.risk == "high":
        gates.append(RouteGate.ELEVATED_POLICY_REVIEW)
    if (
        request.requires_independent_review
        or request.work == "spec-change"
        or request.risk == "high"
    ):
        gates.append(
            RouteGate.HUMAN_REVIEW if request.mode == "solo" else RouteGate.INDEPENDENT_REVIEW
        )

    return RouteDecision(request.mode, selected, minimum, reason, tuple(gates))
