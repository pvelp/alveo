"""Contract tests for the owner-reviewed, offline paired study."""

from copy import deepcopy

import pytest
from benchmark_review import assignments, digest, summarize


def study():
    return {
        "settings": "same-runtime",
        "guidance": {"baseline": "old", "candidate": "new"},
        "background": "x" * 16384,
        "cases": [
            {
                "criteria": f"case {index}",
                "code": f"private source {index}",
                "expected": {"verdict": verdict, "probes": [True, False], "scope": scope},
            }
            for index, (verdict, scope) in enumerate(
                [("request_changes", "record"), ("approve", "segment")]
            )
        ],
    }


def observations(plan):
    return [
        {
            "assignment": key,
            "settings": plan["settings"],
            "worker": f"worker-{index}",
            "answer": deepcopy(plan["cases"][slot]["expected"]),
        }
        for index, (key, (slot, _, _)) in enumerate(assignments(plan).items())
    ]


def test_reordered_pairs_grading_and_no_private_output():
    plan = study()
    rows = observations(plan)
    rows[0]["answer"]["scope"] = "wrong"
    rows[3]["answer"]["probes"] = [True, True]
    report = summarize(plan, digest(plan), rows[::-1])
    assert report["full"]["regressions"] == report["full"]["recoveries"] == 1
    assert report["verdict"]["baseline_pass"] == report["verdict"]["candidate_pass"] == 2
    assert report["long_context"]["baseline_pass"] == 1
    assert report["long_context"]["candidate_pass"] == 2
    assert report["boundary"]["candidate_pass"] == 1
    assert report["uncertainty"]["leave_one_out"] == [-1, 1]
    assert report["reported_tokens"] is None
    assert report["input_bytes"]["baseline"] > 32768
    assert "private source" not in str(report) and "worker-" not in str(report)


@pytest.mark.parametrize(
    "problem",
    [
        "missing",
        "unknown",
        "repeat",
        "swap",
        "worker",
        "settings",
        "guidance",
        "tiny",
        "old-plan",
        "malformed",
        "extra",
        "duplicated-case",
        "scope",
        "duplicate-observation",
    ],
)
def test_bad_study_is_never_reported(problem):
    plan = study()
    rows = observations(plan)
    pin = digest(plan)
    if problem == "missing":
        rows.pop()
    elif problem == "unknown":
        rows[0]["assignment"] = "0" * 64
    elif problem == "repeat":
        rows.append(rows[0])
    elif problem == "swap":
        plan["cases"].reverse()
    elif problem == "worker":
        rows[1]["worker"] = rows[0]["worker"]
    elif problem == "settings":
        rows[2]["settings"] = "different"
    elif problem == "guidance":
        plan["guidance"]["candidate"] = plan["guidance"]["baseline"]
        pin = digest(plan)
    elif problem == "tiny":
        plan["background"] = "x" * 16383
        pin = digest(plan)
    elif problem == "old-plan":
        plan["cases"][0]["expected"]["scope"] = "changed"
    elif problem == "malformed":
        rows[0]["answer"]["probes"] = [1, False]
    elif problem == "extra":
        rows[0]["answer"]["spill"] = "user data"
    elif problem == "duplicated-case":
        plan["cases"][1] = plan["cases"][0]
        pin = digest(plan)
    elif problem == "scope":
        rows[1]["answer"]["scope"] = None
    elif problem == "duplicate-observation":
        rows[0]["assignment"] = rows[1]["assignment"]
    with pytest.raises(ValueError):
        summarize(plan, pin, rows)
