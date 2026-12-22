"""Read an anonymous three-arm campaign on stdin and report descriptive targets."""

import json
import sys
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from alveo.ui.measurements import TIMES, Record, aggregate, decode_campaign, distribution

ARMS = ("direct", "subagents", "balanced")
CASE_FIELDS = {"result", *TIMES, "defects", "setup_ms", "duplicates", "commands", "recovery"}
Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Recovery(Input):
    eligible: Counter
    recovered: Counter
    unresolved: Counter

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.recovered + self.unresolved > self.eligible:
            raise ValueError("Recovery outcomes exceed eligible interruptions.")
        return self


class Attempt(Record):
    controls: Counter
    setup_ms: Counter | None = None
    recovery: Recovery | None = None
    duplicates: Counter | None = None

    @model_validator(mode="after")
    def setup_time(self) -> Self:
        if self.setup_ms is not None and (
            self.setup_ms > self.elapsed_ms or not self.setup or not self.setup.ready
        ):
            raise ValueError("Setup time needs confirmed readiness within this attempt.")
        return self


class Trial(Input):
    run: Counter
    direct: Attempt | None
    subagents: Attempt | None
    balanced: Attempt | None


class Campaign(Input):
    scenario: Counter
    condition: Literal["cold", "first_use", "warm"]
    source: Literal["synthetic", "live"]
    runs: list[Trial] = Field(min_length=1)

    @model_validator(mode="after")
    def matched(self) -> Self:
        if len({trial.run for trial in self.runs}) != len(self.runs):
            raise ValueError("Repeated run.")
        for trial in self.runs:
            observed = [trial.direct, trial.subagents, trial.balanced]
            if len({(a.controls, a.checks) for a in observed if a}) > 1:
                raise ValueError("Mismatched conditions or checks.")
        return self


def _bounded(values: list[int], limit: int, planned: int) -> bool | None:
    if any(value > limit for value in values):
        return False
    return True if len(values) == planned else None


def _arm(rows: list[Attempt], planned: int) -> dict[str, Any]:
    summary = (
        aggregate(list(rows))
        if rows
        else {
            "attempts": 0,
            "accepted": 0,
            "ms_per_accepted": None,
            "human_ms_per_accepted": None,
            "accepted_per_hour": None,
            **{key: distribution([]) for key in TIMES},
        }
    )
    actions = [r.action_ms for r in rows if r.action_ms is not None]
    setups = [r.setup_ms for r in rows if r.setup_ms is not None]
    duplicates = [r.duplicates for r in rows if r.duplicates is not None]
    recovery = [r.recovery for r in rows if r.recovery is not None]
    eligible = sum(r.eligible for r in recovery)
    recovered = sum(r.recovered for r in recovery)
    if max(eligible, sum(duplicates)) > 2**53 - 1:
        raise ValueError("Campaign totals exceed browser precision.")
    return {
        **summary,
        "missing": planned - len(rows),
        "setup_ms": distribution(setups),
        "duplicates": {"observed": len(duplicates), "total": sum(duplicates)},
        "recovery": {
            "observed": len(recovery),
            "eligible": eligible,
            "recovered": recovered,
            "unresolved": sum(r.unresolved for r in recovery),
            "percent": 100 * recovered / eligible if eligible else None,
        },
        "targets": {
            "first_action": _bounded(actions, 30_000, planned),
            "setup": False
            if any(r.setup and not r.setup.ready for r in rows)
            else _bounded(setups, 120_000, planned),
            "manual_commands": _bounded([r.commands for r in rows], 0, planned),
            "duplicate_dispatches": _bounded(duplicates, 0, planned),
            "recovery": 100 * recovered >= 95 * eligible
            if eligible and len(recovery) == planned
            else None,
        },
    }


def _versus(
    baseline: list[Attempt],
    balanced: list[Attempt],
    matched: list[tuple[Attempt, Attempt]],
    complete: bool,
) -> dict[str, Any]:
    accepted = sum(r.result == "accepted" for r in baseline)
    delivered = sum(r.result == "accepted" for r in balanced)
    limitation = None
    if not complete:
        limitation = "missing attempt in a planned triple"
    elif not accepted or not delivered:
        limitation = "no acceptance in at least one compared arm"
    elif not matched:
        limitation = "no matched acceptance across all three arms"
    changes: dict[str, float | None] = {}
    targets: dict[str, bool | None] = {}
    zeros = []
    for metric, field, limit in (
        ("active_time", "human_ms", -50),
        ("escaped_defects", "defects", -30),
        ("elapsed", "elapsed_ms", 15),
    ):
        changes[metric] = targets[metric] = None
        if limitation:
            continue
        # Compare rates per acceptance exactly, even near the precision limit.
        before = sum(getattr(row, field) for row in baseline) * delivered
        after = sum(getattr(row, field) for row in balanced) * accepted
        if not before:
            zeros.append(metric)
            continue
        delta = 100 * (after - before)
        changes[metric] = delta / before
        targets[metric] = delta <= limit * before

    paired = {}
    for key in (*TIMES, "setup_ms"):
        paired[key] = distribution(
            100 * (current - base) / base
            for a, b in matched
            if (base := getattr(a, key)) and (current := getattr(b, key)) is not None
        )
    return {
        "limitation": limitation,
        "zero_baselines": zeros,
        "lower_acceptance": delivered < accepted if complete else None,
        "more_defects": sum(r.defects for r in balanced) > sum(r.defects for r in baseline)
        if complete
        else None,
        "paired_change_pct": paired,
        "change_pct": changes,
        "targets": targets,
    }


def comparison(payload: bytes) -> dict[str, Any]:
    campaign = Campaign.model_validate(decode_campaign(payload))
    planned = len(campaign.runs)
    arms: dict[str, list[Attempt]] = {name: [] for name in ARMS}
    matched: dict[str, list[tuple[Attempt, Attempt]]] = {"direct": [], "subagents": []}
    for trial in campaign.runs:
        a, b, c = trial.direct, trial.subagents, trial.balanced
        for name, row in zip(ARMS, (a, b, c), strict=True):
            if row is not None:
                arms[name].append(row)
        if a and b and c and a.result == b.result == c.result == "accepted":
            matched["direct"].append((a, c))
            matched["subagents"].append((b, c))
    complete = all(len(rows) == planned for rows in arms.values())
    return {
        **campaign.model_dump(exclude={"runs"}),
        "planned": planned,
        "matched_successes": len(matched["direct"]),
        "cases": [
            trial.model_dump(include={"run": True, **dict.fromkeys(ARMS, CASE_FIELDS)})
            for trial in campaign.runs
        ],
        "arms": {name: _arm(rows, planned) for name, rows in arms.items()},
        "versus": {
            name: _versus(arms[name], arms["balanced"], pairs, complete)
            for name, pairs in matched.items()
        },
    }


if __name__ == "__main__":
    try:
        report = comparison(sys.stdin.buffer.read(4_194_305))
    except (ValueError, RecursionError):
        print("Invalid matched delivery campaign.", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(report, indent=2, allow_nan=False))
