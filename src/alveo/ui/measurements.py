"""Anonymous paired delivery observations shared by Office and the 014 benchmark."""

import json
import math
from collections.abc import Iterable, Iterator
from statistics import median
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.ui.attention import normalize


class Setup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    ready: bool
    goals: int = Field(ge=0, le=2**53 - 1)
    commands: int = Field(ge=0)
    questions: int = Field(ge=0)
    approvals: int = Field(ge=0)

    def simple(self) -> bool:
        return (
            self.ready
            and self.goals == 1
            and self.commands == self.questions == 0
            and self.approvals <= 1
        )


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    _attention: dict[str, int] | None = PrivateAttr(default=None)
    setup: Setup | None = None
    result: Literal["accepted", "failed", "timeout", "abandoned"]
    elapsed_ms: int = Field(gt=0)
    reply_ms: int | None
    action_ms: int | None
    verified_ms: int | None
    human_ms: int
    commands: int
    questions: int
    approvals: int
    corrections: int
    revisions: int | None = None
    passed: int
    checks: int = Field(gt=0)
    defects: int
    context_errors: int

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.setup and (
            self.setup.commands > self.commands
            or self.setup.questions > self.questions
            or self.setup.approvals > self.approvals
            or (not self.setup.ready and self.result == "accepted")
        ):
            raise ValueError("Inconsistent setup observations.")
        for value in self.model_dump().values():
            if isinstance(value, int) and not 0 <= value <= 2**53 - 1:
                raise ValueError("Invalid counter.")
        for value in (self.reply_ms, self.action_ms, self.verified_ms, self.human_ms):
            if value is not None and value > self.elapsed_ms:
                raise ValueError("Invalid time.")
        if self.passed > self.checks or (
            self.result == "accepted" and (self.verified_ms is None or self.passed != self.checks)
        ):
            raise ValueError("Inconsistent check results.")
        if (
            self.action_ms is not None
            and self.verified_ms is not None
            and self.action_ms > self.verified_ms
        ):
            raise ValueError("Verification precedes the first action.")
        return self


def _observation(data: object) -> Record:
    row, trace = normalize(data)
    record = Record.model_validate(row)
    if trace is not None:
        record._attention = trace.summary(record.elapsed_ms)
        if record.setup is not None:
            for name in ("commands", "questions", "approvals"):
                during = sum(
                    e.end_ms <= trace.setup_ms and e.kind + "s" == name for e in trace.events
                )
                if during != getattr(record.setup, name):
                    raise ValueError("Activity and setup counters disagree.")
    return record


def paired_records(pairs: object) -> Iterator[tuple[Record, Record]]:
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("Supply matched attempts.")
    for pair in pairs:
        if not isinstance(pair, dict) or set(pair) != {"direct", "balanced"}:
            raise ValueError("Supply both arms for every pair.")
        a, b = _observation(pair["direct"]), _observation(pair["balanced"])
        if a.checks != b.checks:
            raise ValueError("Mismatched check counts.")
        yield a, b


def _total(rows: list[Record], key: str) -> int:
    total = sum(getattr(row, key) for row in rows)
    if total > 2**53 - 1:
        raise ValueError("Campaign totals exceed browser precision.")
    return int(total)


def distribution(values: Iterable[float | None]) -> dict[str, float | None]:
    data = sorted(n for n in values if n is not None)
    if not data:
        return {"observed": 0, "median": None, "p90": None}
    return {
        "observed": len(data),
        "median": median(data),
        "p90": data[math.ceil(0.9 * len(data)) - 1],
    }


TIMES = {
    "reply_ms": "First useful reply",
    "action_ms": "First confirmed action",
    "verified_ms": "First verified change",
    "elapsed_ms": "Total elapsed",
    "human_ms": "Active human time",
}


def aggregate(rows: list[Record]) -> dict[str, Any]:
    count = sum(row.result == "accepted" for row in rows)
    starts = [row.setup for row in rows if row.setup is not None]
    measured = [row for row in rows if row.revisions is not None]
    elapsed = _total(rows, "elapsed_ms")
    out: dict[str, Any] = {
        "attempts": len(rows),
        "accepted": count,
        "accepted_per_hour": count * 3_600_000 / elapsed,
        "first_pass": {
            "observed": len(measured),
            "accepted": sum(row.result == "accepted" and row.revisions == 0 for row in measured),
        },
        "timeouts": sum(row.result == "timeout" for row in rows),
        "failed": sum(row.result == "failed" for row in rows),
        "abandoned": sum(row.result == "abandoned" for row in rows),
        "simple_start": {"observed": len(starts), "passed": sum(s.simple() for s in starts)},
    }
    for key in TIMES:
        out[key] = distribution(getattr(row, key) for row in rows)
    for key in (
        "commands",
        "questions",
        "approvals",
        "corrections",
        "passed",
        "checks",
        "defects",
        "context_errors",
    ):
        out[key] = _total(rows, key)
    out["ms_per_accepted"] = elapsed / count if count else None
    out["human_ms_per_accepted"] = _total(rows, "human_ms") / count if count else None
    traces = [row._attention for row in rows if row._attention is not None]
    if traces:
        out["attention"] = {
            "observed": len(traces),
            **{key: sum(t[key] for t in traces) for key in traces[0]},
        }
    return out


def _summary(rows: list[Record]) -> dict[str, Any]:
    totals = {
        key: _total(rows, key) for key in ("elapsed_ms", "human_ms", "defects", "context_errors")
    }
    return {
        **totals,
        "attempts": len(rows),
        "accepted": sum(row.result == "accepted" for row in rows),
        "trend": [row.context_errors for row in rows[-8:]],
    }


def decode_campaign(payload: bytes) -> object:
    if len(payload) > 4_194_304:
        raise ValueError("Input too large.")
    return json.loads(
        payload, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
    )


def measurements(payload: bytes) -> dict[str, Any]:
    pairs = list(paired_records(decode_campaign(payload)))
    arms = {"direct": [a for a, _ in pairs], "balanced": [b for _, b in pairs]}
    return {
        **{key: _summary(rows) for key, rows in arms.items()},
        "details": {key: aggregate(rows) for key, rows in arms.items()},
        "matched": sum(a.result == b.result == "accepted" for a, b in pairs),
    }
