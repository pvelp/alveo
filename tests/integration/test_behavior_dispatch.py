"""ADR-083 acceptance contract for bounded behavior checks and discovery."""

import pytest
from test_balanced import (
    APPROVE,
    REQUEST,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
)
from test_behavioral_review import simple
from test_decision_context import FACT, NEXT, first


def test_discover_only_existing_completed_decision(tmp_path, monkeypatch):
    p = configured(tmp_path)
    body = first(p, monkeypatch)
    body["review_from"] = "auto"
    pv = call(p, body)
    assert pv["review_context"]["source"] == REQUEST
    assert pv["review_context"]["text"] == FACT
    assert FACT not in str(pv["calls"])
    (p[0] / REQUEST).write_text("Decision: Another rule.")
    call(p, body, pv["digest"], deny=True)


@pytest.mark.parametrize(
    "prompt",
    [
        "Use the previous discount.",
        "Apply the earlier Ruby member discount.",
        "Apply the earlier Amber member discounts.",
    ],
)
def test_refuse_vague_match(tmp_path, monkeypatch, prompt):
    p = configured(tmp_path)
    body = first(p, monkeypatch)
    (p[0] / NEXT).write_text(prompt)
    call(p, dict(body, review_from="auto"), deny=True)


def run_proposal(p, body, *, bad=False):
    plan = call(p, body)
    assert "double" in plan["behavior"]["example"]
    call(p, dict(body, behavior_checks=False), plan["digest"], deny=True)
    job = call(p, body, plan["digest"])
    op = job["calls"][0]
    proposal = change()
    proposal["files"][0]["content"] = (
        "def double(x):\n    return x * " + ("3" if bad else "2") + "\n"
    )
    result(p, op, proposal)
    return job["group"], op


@pytest.mark.parametrize("covered,bad", [(True, False), (False, False), (False, True)])
def test_verified_example_roundtrip(tmp_path, monkeypatch, covered, bad):
    import os

    p = configured(tmp_path)
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        runner(monkeypatch, "passed", "failed" if bad else "passed", "passed", "passed")
    body = simple(p, covered=covered)
    before = (p[0] / "test_app.py").read_bytes()
    pv = call(p, body)
    assert pv["behavior"]["coverage"] == ("covered" if covered else "missing")
    group, op = run_proposal(p, body, bad=bad)
    test = advance(p, group, op, "test")
    if bad:
        assert test["state"] == "failed"
        advance(p, group, op, "review", deny=True)
    else:
        assert test["state"] == "passed" and test["tests"] == (1 if covered else 2)
        assert (
            call(p)["code"][op["token"]]["test"]["behavior"] == pv["operation"]["grant"]["behavior"]
        )
        review = advance(p, group, op, "review")["calls"][0]
        assert pv["behavior"]["example"] in review["args"]["prompt"]
        result(p, review, APPROVE)
        integrated = call(p, {**integrate(op), "group": group})
        assert integrated["state"] == "passed" and integrated["tests"] == (1 if covered else 2)
        assert "test_alveo" not in integrated["patch"]
    assert before == (p[0] / "test_app.py").read_bytes()


def test_unrecognized_requirement_cannot_guess(tmp_path):
    p = configured(tmp_path)
    call(p, dict(order(p), mode="balanced", behavior_checks=True), deny=True)


def test_wrong_check_count_cannot_enter_review(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox

    p = configured(tmp_path)
    runner(monkeypatch)
    monkeypatch.setattr(testbox, "run_tests", lambda *a, **kw: {"status": "passed", "tests": 99})
    group, op = run_proposal(p, simple(p))
    advance(p, group, op, "test", deny=True)
    advance(p, group, op, "review", deny=True)


def test_reassessment_and_acceptance_require_the_verified_source(tmp_path, monkeypatch):
    from uuid import uuid4

    from test_chat_accept import invoke

    p = configured(tmp_path)
    root = p[0]
    body = first(p, monkeypatch)
    body.update(review_from="auto", behavior_checks=True, review_recovery=True)
    (root / NEXT).write_text(
        "Apply the earlier Amber member discount when member is true. "
        "Subtract the agreed fixed amount once."
    )
    (root / "app.py").write_text("def price(days, member):\n    return days * 20\n")
    (root / "test_app.py").write_text(
        "import unittest\nfrom app import price\nclass Fare(unittest.TestCase):\n"
        "    def test_base(self):\n        self.assertEqual(price(3, False), 60)\n"
    )
    runner(monkeypatch, *["passed"] * 4)
    pv = call(p, body)
    example = pv["behavior"]["example"]
    assert example.startswith("price(3, True) -> 43 ")
    job = call(p, body, pv["digest"])
    group, op = job["group"], job["calls"][0]
    assert FACT not in str(op) and example not in str(op)
    proposal = change()
    proposal["files"][0]["content"] = (
        "def price(days, member):\n    return days * 20 - 17 * member\n"
    )
    result(p, op, proposal, str(uuid4()))
    assert advance(p, group, op, "test")["tests"] == 2
    for response in [{"stop": "incomplete-review", "gap": "missing-example"}, APPROVE]:
        review = advance(p, group, op, "review")["calls"][0]
        prompt = review["args"]["prompt"]
        assert prompt.count(example) == prompt.count(FACT) == 1
        result(p, review, response, str(uuid4()))
    assert call(p, {**integrate(op), "group": group})["tests"] == 2
    preview = invoke(p, NEXT)
    (root / REQUEST).write_text("Decision: " + FACT.replace("17", "18"))
    invoke(p, NEXT, preview["digest"], deny=True)
    assert "17" not in (root / "app.py").read_text()


@pytest.mark.parametrize("stage", ["test", "integrate"])
def test_missing_or_changed_behavior_pin_blocks_replay(tmp_path, monkeypatch, stage):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history

    p = configured(tmp_path)
    runner(monkeypatch, *["passed"] * 4)
    group, op = run_proposal(p, simple(p))
    advance(p, group, op, "test")
    if stage == "integrate":
        review = advance(p, group, op, "review")["calls"][0]
        result(p, review, APPROVE)
        call(p, {**integrate(op), "group": group})
    with chat_history(*p) as log:
        board = replay(log)
        attempt = board.attempts[op["token"]]
        event = attempt.test if stage == "test" else attempt.integration
        for wrong in [None, "0" * 64]:
            with pytest.raises(ValueError):
                board.apply(event.model_copy(update={"behavior": wrong}))


def test_recheck_refuses_wrong_recorded_count(tmp_path, monkeypatch):
    from alveo.orchestration.behavior_evidence import checked
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    group, op = run_proposal(p, simple(p))
    advance(p, group, op, "test")
    with chat_history(*p) as log:
        board = replay(log)
        attempt = board.attempts[op["token"]]
        attempt.test = attempt.test.model_copy(update={"tests": 1})
        with pytest.raises(ValueError):
            checked(log, p[1], board, board.grants[group])
