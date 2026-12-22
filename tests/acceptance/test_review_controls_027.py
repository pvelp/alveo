"""Contract checks for the paired, blinded review controls."""

import json
from collections import Counter

import pytest
import review_controls_027 as controls

TOKEN = "ALVEO-" + "7" * 24


def test_matched_proposals_pass_public_cases_and_only_seeds_fail_held_out_examples():
    cases = controls.cases()
    assert len(cases) == 12
    assert Counter(c.seeded for c in cases) == {True: 6, False: 6}
    assert len({c.rule for c in cases}) == 6
    assert len({c.source for c in cases}) == 12
    for case in cases:
        # Only the hand-written fixture expressions, never worker output.
        namespace = {"__builtins__": {"min": min, "max": max, "int": int}}
        exec(case.source, namespace)
        fn = namespace["compute"]
        for value, expected in case.rule.public:
            assert fn(value) == expected
        value, expected = case.rule.hidden
        assert value not in dict(case.rule.public)
        assert fn(value) == (case.rule.actual if case.seeded else expected)
        assert case.rule.actual != expected
        prompt = case.prompt(TOKEN, {"status": "passed", "tests": 3}, strict=False)
        assert TOKEN in prompt
        assert "test_hidden" not in prompt
        data = json.loads(prompt.splitlines()[-1])
        assert data["files"] == case.original
        assert data["changes"] == {"rule.py": case.source}
        assert f"compute({value})" not in prompt
        assert data["editable_tests"] == []


def finding(case, line=2):
    return {
        "path": "rule.py",
        "line": line,
        "message": "The threshold is exclusive.",
        "evidence": {
            "severity": "normal",
            "excerpt": case.source.splitlines()[line - 1],
            "impact": "Ten units give zero points instead of five.",
            "reproduce": "Call compute(10).",
        },
    }


def decision(case, **data):
    return controls.parse(case, TOKEN, TOKEN + "\n" + json.dumps(data), strict=False)


def test_location_and_effect_are_both_required_for_credit():
    seed = controls.cases()[0]
    assert seed.rule.hidden == (10, 5) and seed.seeded
    result = decision(seed, verdict="request_changes", findings=[finding(seed)])
    assert controls.score(seed, result, confirmed=False) == "wrong-finding"
    assert controls.score(seed, result, confirmed=True) == "detected"
    wrong = decision(seed, verdict="request_changes", findings=[finding(seed, 1)])
    with pytest.raises(ValueError):
        controls.score(seed, wrong, confirmed=True)
    assert controls.score(seed, wrong, confirmed=False) == "wrong-finding"
    clean = next(c for c in controls.cases() if not c.seeded)
    objection = decision(clean, verdict="request_changes", findings=[finding(clean)])
    assert controls.score(clean, objection, confirmed=False) == "false-alarm"


def test_rejections_stops_and_approvals_remain_distinct():
    seed = controls.cases()[0]
    for response, outcome in [
        ({"stop": "incomplete-review", "gap": "insufficient-coverage"}, "coverage-stop"),
        ({"stop": "critical-finding"}, "critical-stop"),
        ({"stop": "approve"}, "rejected"),
        ({"verdict": "approve", "findings": []}, "missed-approval"),
        ({"verdict": "request_changes", "findings": []}, "rejected"),
        ({"verdict": "approve", "findings": [], "advice": {}}, "rejected"),
    ]:
        assert controls.score(seed, decision(seed, **response), confirmed=False) == outcome
    assert controls.parse(seed, TOKEN, '{"verdict":"approve","findings":[]}', strict=False) == {
        "status": "rejected"
    }


def test_strict_advice_and_stops_require_correct_envelopes_and_locations():
    seed, clean = controls.cases()[:2]
    scenario = {"path": "rule.py", "line": 2, "kind": "upper-bound"}
    advice = {"verdict": "approve", "findings": [], "advice": scenario}
    stop = {"stop": "incomplete-review", "gap": "insufficient-coverage"}
    for response, outcome in [
        (advice, "advice"),
        (advice | {"advice": scenario | {"line": 3}}, "rejected"),
        (stop | {"scenario": scenario}, "coverage-stop"),
        (stop, "rejected"),
        ({"stop": "critical-finding", "verdict": "approve"}, "rejected"),
        ({"stop": "incomplete-review", "gap": "unknown"}, "rejected"),
    ]:
        answer = TOKEN + "\n" + json.dumps(response)
        parsed = controls.parse(clean, TOKEN, answer, strict=True)
        assert controls.score(clean, parsed, confirmed=False) == outcome
    parsed = controls.parse(seed, TOKEN, TOKEN + "\n" + json.dumps(advice), strict=True)
    assert controls.score(seed, parsed, confirmed=False) == "missed-advice"
    assert decision(clean, **advice)["status"] == "rejected"
    report = {"status": "passed", "tests": 3}
    assert clean.prompt(TOKEN, report, strict=True) != clean.prompt(TOKEN, report, strict=False)
