"""Offline scorer for an explicitly authorized two-task review comparison.

The operator freezes a private plan and records the worker bindings. This
module neither contacts workers nor authenticates records for promotion.
"""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from alveo.learning.evaluate import _outcomes

SIDES = ("baseline", "candidate")
Text = Annotated[str, StringConstraints(min_length=1, max_length=65536)]
Name = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9._-]{1,128}$")]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Decision(Strict):
    verdict: Literal["approve", "request_changes"]
    probes: list[bool] = Field(min_length=2, max_length=16)
    scope: Name


class Case(Strict):
    criteria: Text
    code: Text
    expected: Decision


class Study(Strict):
    settings: Name
    guidance: dict[Literal["baseline", "candidate"], Text]
    background: Text
    cases: list[Case] = Field(min_length=2, max_length=2)


class Observation(Strict):
    assignment: str = Field(pattern=r"^[0-9a-f]{64}$")
    settings: Name
    worker: Name
    answer: Decision


def digest(value):
    frozen = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(frozen.encode()).hexdigest()


def assignments(plan):
    """Build opaque assignments with no answer key, peer data or version label."""
    study = Study.model_validate(plan)
    if (
        set(study.guidance) != set(SIDES)
        or len(set(study.guidance.values())) != 2
        or len(study.background.encode()) < 16384
        or len({c.code for c in study.cases}) != 2
    ):
        raise ValueError("Incomparable guidance, context or tasks.")
    slots = {}
    for index, case in enumerate(study.cases):
        for side in SIDES:
            packet = json.dumps(
                {
                    "guidance": study.guidance[side],
                    "criteria": case.criteria,
                    "background": study.background,
                    "code": case.code,
                },
                ensure_ascii=False,
                indent=2,
            )
            key = hashlib.sha256(packet.encode()).hexdigest()
            slots[key] = (index, side, packet)
    return slots


def summarize(plan, pin, observations):
    """Score only a full, precommitted set. Return no case or worker identifiers."""
    if digest(plan) != pin:
        raise ValueError("The study changed.")
    slots = assignments(plan)
    if len(observations) != len(slots):
        raise ValueError("Incomplete or repeated results.")
    workers = set()
    sizes = dict.fromkeys(SIDES, 0)
    scores = {}
    for data in observations:
        row = Observation.model_validate(data)
        if row.assignment not in slots or row.settings != plan["settings"] or row.worker in workers:
            raise ValueError("Missing or repeated assignment, worker or configuration.")
        workers.add(row.worker)
        index, side, packet = slots.pop(row.assignment)
        sizes[side] += len(packet.encode())
        expected = Decision.model_validate(plan["cases"][index]["expected"])
        if len(expected.probes) != len(row.answer.probes):
            raise ValueError("Incomplete probe response.")
        scores[index, side] = {
            "verdict": row.answer.verdict == expected.verdict,
            "boundary": row.answer.probes == expected.probes,
            "long_context": row.answer.scope == expected.scope,
            "full": row.answer == expected,
        }
    report = {}
    for measure in ("verdict", "boundary", "long_context", "full"):
        pairs = [
            (scores[i, "baseline"][measure], scores[i, "candidate"][measure])
            for i in range(len(plan["cases"]))
        ]
        report[measure] = _outcomes(pairs)
    changes = [
        int(scores[i, "candidate"]["full"]) - int(scores[i, "baseline"]["full"])
        for i in range(len(plan["cases"]))
    ]
    total = sum(changes)
    return {
        **report,
        "input_bytes": sizes,
        "reported_tokens": None,
        "uncertainty": {
            "paired_range": [min(changes), max(changes)],
            "leave_one_out": [(total - d) / (len(changes) - 1) for d in changes],
            "population_effect": None,
        },
    }
