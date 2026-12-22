"""Compare explicit observations with the exact current project memory, without side effects."""

import json
from typing import Annotated, TypedDict

from pydantic import Field

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel

from .memory import Citation, Memory

CHECK_LIMIT = 16384
type _Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
type _Value = Annotated[str, Field(min_length=1, max_length=384)]
type _Requirement = Annotated[str, Field(pattern=r"^FR-[0-9]{3}-[0-9]{3}$")]


class Observations(ConfigModel):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    observed: dict[_Key, _Value] = Field(default_factory=dict, max_length=64)
    covered: list[_Requirement] = Field(default_factory=list, max_length=64)
    complete: bool = False

    @classmethod
    def parse(cls, data: bytes) -> "Observations":
        if len(data) > CHECK_LIMIT:
            raise ValueError("Check input exceeds the limit.")
        parsed = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_json_mapping,
            parse_constant=_reject_json_constant,
        )
        result = cls.model_validate(parsed)
        if len(result.covered) != len(set(result.covered)) or any(
            not value.isprintable() or value != value.strip() for value in result.observed.values()
        ):
            raise ValueError("Provide unique requirements and exact printable observations.")
        return result


class Signal(TypedDict):
    key: str
    signal: str
    sources: list[Citation]


class Health(TypedDict):
    revision: str
    state: str
    signals: list[Signal]
    unknown: list[str]
    accepted: bool
    next_action: str


def _signal(kind: str, expected: str, actual: str | None) -> str | None:
    """An empty signal means explicit agreement. None means insufficient evidence."""
    if actual is None:
        return None
    if kind == "correction":
        pair = expected.split(" -> ")
        if len(pair) != 2 or not all(pair) or pair[0] == pair[1]:
            return None
        if actual == pair[0]:
            return "repeated-mistake"
        return "" if actual == pair[1] else None
    if actual == expected:
        return ""
    return "violated-constraint" if kind == "constraint" else "contradicted-decision"


def assess(memory: Memory, report: Observations) -> Health:
    checks = {k: f for k, f in memory["facts"].items() if f["kind"] != "evidence"}
    result = Health(
        revision=memory["revision"],
        state="unknown",
        signals=[],
        unknown=[],
        accepted=False,
        next_action="Refresh current sources in the same chat and check the revision and scope.",
    )
    if (
        memory["state"] != "current"
        or report.revision != memory["revision"]
        or not checks
        or not checks.keys() >= report.observed.keys()
        or not checks.keys() >= set(report.covered)
    ):
        return result
    for key, fact in sorted(checks.items()):
        if fact["kind"] == "requirement":
            if key in report.covered:
                continue
            signal: str | None = "missed-requirement" if report.complete else None
        else:
            signal = _signal(fact["kind"], fact["value"], report.observed.get(key))
        if signal is None:
            result["unknown"].append(key)
        elif signal:
            result["signals"].append(Signal(key=key, signal=signal, sources=fact["sources"]))
    if result["signals"]:
        result["state"] = "attention"
        result["next_action"] = (
            "In the same chat, reread the cited records, restate the constraints, "
            "correct the affected work and repeat the checks."
        )
    elif result["unknown"]:
        result["next_action"] = (
            "In the same chat, supply explicit evidence for the unknown records."
        )
    else:
        result["state"] = "clear"
        result["next_action"] = "Continue the usual independent tests and review."
    return result
