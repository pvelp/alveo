"""Finite assessment reasons. The classification never grants a retry."""

from typing import Literal, get_args

from pydantic import Field

from alveo.config.models import ConfigModel

Gap = Literal["missing-rule", "missing-example", "conflicting-evidence", "insufficient-coverage"]
OPTIONS = get_args(Gap)
Condition = Literal[
    "zero-floor",
    "empty-input",
    "invalid-input",
    "upper-bound",
    "lower-bound",
    "flag-combination",
    "rounding",
    "ordering",
    "duplicate",
    "type",
    "error-path",
    "compatibility",
    "overflow",
    "single-item",
    "multiple-items",
]


class Scenario(ConfigModel):
    path: str = Field(min_length=1, max_length=512)
    line: int = Field(ge=1)
    kind: Condition


ACTIONABLE = (
    "A proven defect requires request_changes with evidence. "
    "Trace each requirement against the actual code and tests. "
    "Distinguish uncertainty about correctness from a useful extra test. "
    "If correct, approve even when more tests would help. Optional advice on approval: "
    'add "advice":{"path":"changed file","line":1,"kind":"KIND"}. '
    "If a required behavior cannot be assessed, return "
    '{"stop":"incomplete-review","gap":"insufficient-coverage",'
    '"scenario":{"path":"changed file","line":1,"kind":"KIND"}}. '
    "Use a nonblank resulting line. KIND: " + ", ".join(get_args(Condition)) + ". "
    'For a missing or conflicting rule use {"stop":"incomplete-review","gap":"missing-rule"} '
    'or gap "conflicting-evidence". No prose outside findings. '
)

# The focused payload already specifies independent assessment, findings,
# evidence and the exact approval envelope. Keep only the additional rules.
FOCUSED_ACTIONABLE = (
    "Trace each rule and boundary. Approve correct code despite optional tests. "
    'Optional advice on approval: add "advice":CASE. '
    'Unassessable behavior: {"stop":"incomplete-review","gap":"insufficient-coverage",'
    '"scenario":CASE}. For missing-rule or conflicting-evidence use that gap without scenario. '
    'CASE={"path":"changed file","line":1,"kind":"KIND"} on a nonblank resulting line. '
    "KIND: " + ", ".join(get_args(Condition)) + ". No prose outside findings. "
)


def detail(
    response: dict[str, object], changes: dict[str, str], *, advice: bool = False
) -> Scenario | None:
    """Keep feedback tied to a location in this proposal. Never infer approval."""
    if advice:
        if "advice" not in response:
            return None
        if response.get("verdict") != "approve" or response.get("findings") != []:
            raise ValueError("Only explicit approval may include optional advice.")
        raw = response["advice"]
    else:
        if response.get("gap") != "insufficient-coverage":
            if "scenario" in response:
                raise ValueError("Only a coverage stop can identify a missing scenario.")
            return None
        if set(response) != {"stop", "gap", "scenario"} or response["stop"] != "incomplete-review":
            raise ValueError("Identify the missing coverage scenario.")
        raw = response["scenario"]
    case = Scenario.model_validate(raw)
    lines = changes.get(case.path, "").splitlines()
    if case.line > len(lines) or not lines[case.line - 1].strip():
        raise ValueError("Cite an existing line of a changed file.")
    return case


INSTRUCTIONS = (
    'For incomplete review use {"stop":"incomplete-review","gap":"CODE"}. '
    "Choose CODE from " + ", ".join(OPTIONS) + ". Never supply extra prose. "
)


def parse(response: dict[str, object], *, reviewer: bool) -> str | None:
    if "gap" not in response:
        if set(response) != {"stop"}:
            raise ValueError("A stop cannot include a proposal.")
        return None
    gap = response["gap"]
    if (
        not reviewer
        or response.get("stop") != "incomplete-review"
        or set(response) != {"stop", "gap"}
        or not isinstance(gap, str)
        or gap not in OPTIONS
    ):
        raise ValueError("Select one supported reason for incomplete review.")
    return gap
