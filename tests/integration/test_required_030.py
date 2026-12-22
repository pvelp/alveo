"""Approved checks run ahead of independent review and at integration."""

import os

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
    LAST,
    LATER,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
    start,
    testbox,
)
from test_chat_accept import invoke

from alveo.orchestration.chat_events import chat_history

EXAMPLE = "busy([(1, 3), [3, 5]]) == [(1, 5)]"
OPTIONS = dict(evidence_review=True, required_checks=["f() == 1"])


def probe(monkeypatch, *outcomes):
    expected = iter(outcomes)
    observations = []

    def check(files, *, current):
        current()
        observations.append(files)
        status = next(expected)
        return {
            "tests": 1,
            "status": "passed" if status == "passed" else "failed",
        }, status == "failed"

    monkeypatch.setattr(testbox, "run_probe", check)
    return observations


def test_reject_missed_defect_before_approval(tmp_path, monkeypatch):
    p = configured(tmp_path)
    root = p[0]
    root.joinpath("app.py").write_text("def busy(rows):\n    return []\n")
    root.joinpath("test_app.py").write_text(
        "import unittest\nfrom app import busy\nclass Test(unittest.TestCase):\n"
        "    def test_merge(self): self.assertEqual(busy([(1,3),(3,5)]), [(1,5)])\n"
    )
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        runner(monkeypatch, "passed", "passed", "passed")
        probe(monkeypatch, "failed", "passed", "passed")
    group, op = start(p, evidence_review=True, required_checks=[EXAMPLE])

    def submit(author, expr, turn):
        body = change()
        body["files"][0]["content"] = (
            "def busy(rows):\n    merged=[]\n    for a,b in " + expr + ":\n"
            "        if merged and a <= merged[-1][1]:\n"
            "            merged[-1]=(merged[-1][0],max(merged[-1][1],b))\n"
            "        else:\n            merged.append((a,b))\n    return merged\n"
        )
        result(p, author, body, turn)
        return advance(p, group, author, "test")

    first = submit(op, "sorted(rows)", FIXED)
    assert first["state"] == "failed" and list(first["required_results"].values()) == ["failed"]
    advance(p, group, op, "review", deny=True)
    (fix,) = advance(p, group, op, "repair")["calls"]
    assert fix["args"]["threadId"] == op["args"]["threadId"]
    assert "test_owner_example" in fix["args"]["prompt"]
    assert submit(fix, "sorted((a,b) for a,b in rows)", LAST)["state"] == "passed"
    (review,) = advance(p, group, fix, "review")["calls"]
    result(p, review, APPROVE, LATER)
    patch = call(p, {**integrate(fix), "group": group})
    assert patch["state"] == "passed" and list(patch["required_results"].values()) == ["passed"]
    assert "test_owner_example" not in patch["patch"]


def test_inconclusive_blocks_and_no_repeat(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    seen = probe(monkeypatch, "inconclusive")
    group, op = start(p, **OPTIONS)
    result(p, op, change())
    for stage in ("test", "repair", "test", "review"):
        advance(p, group, op, stage, deny=True)
    assert len(seen) == 1 and not call(p)["pending"]


def test_pin_replay_and_integration_failure(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    seen = probe(monkeypatch, "passed", "failed")
    body = {**order(p), "mode": "balanced", **OPTIONS}
    plan = call(p, body)
    assert "assertEqual" in plan["required_checks"][0]["suite"]
    for field in (
        {"mode": "guided"},
        {"repair_check": "f() == 1"},
        {"required_checks": ["f(x()) == 1"]},
        {"required_checks": ["f()==1", "f()==2"]},
        {"evidence_review": False},
    ):
        call(p, {**body, **field}, deny=True)
    call(p, {**body, "required_checks": ["f() == 2"]}, plan["digest"], deny=True)
    group, op = start(p, **OPTIONS)
    result(p, op, change())
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    result(p, review, APPROVE, LATER)
    patch = call(p, {**integrate(op), "group": group})
    assert len(seen) == 2 and patch["state"] == "failed" and not patch.get("patch")
    invoke(p, deny=True)


def test_learn_only_from_applied_repair(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed", "passed")
    probe(monkeypatch, "failed", "passed", "passed")
    group, op = start(p, **OPTIONS)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (fix,) = advance(p, group, op, "repair")["calls"]
    result(p, fix, change(), FIXED)
    advance(p, group, fix, "test")
    (review,) = advance(p, group, fix, "review")["calls"]
    result(p, review, APPROVE, LATER)
    call(p, {**integrate(fix), "group": group})
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.required_checks import known

    def learned(source):
        with chat_history(*p) as log:
            return known(log, replay(log), source)

    assert not learned("app.py")
    invoke(p, approval=invoke(p)["digest"])
    assert learned("app.py") == ["f() == 1"]
    assert not learned("other.py")
    (p[0] / "follow.md").write_text("Preserve behavior during cleanup")
    previous = order(p)
    follow = {
        **previous,
        "mode": "balanced",
        "request": "follow.md",
        "evidence_review": True,
        "use_known_checks": True,
        "code": {"follow.md": next(iter(previous["code"].values()))},
    }
    preview = call(p, follow)
    assert len(preview["required_checks"]) == 1
    assert "assertEqual(actual, 1)" in preview["required_checks"][0]["suite"]
    call(p, {**follow, "required_checks": ["f()==2"]}, deny=True)
    assert len(call(p, {**follow, "required_checks": ["f() == 1"]})["required_checks"]) == 1
    assert len(call(p, {**follow, "required_checks": ["f(9) == 1"]})["required_checks"]) == 2


def test_unseen_project_has_no_examples(tmp_path):
    p = configured(tmp_path)
    call(
        p,
        {**order(p), "mode": "balanced", "evidence_review": True, "use_known_checks": True},
        deny=True,
    )


def test_repeated_failure_exhausts_repair_and_receipt_replay_detects_omission(
    tmp_path, monkeypatch
):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_protocol import Execution

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    seen = probe(monkeypatch, "failed", "failed")
    group, op = start(p, **OPTIONS)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (fix,) = advance(p, group, op, "repair")["calls"]
    result(p, fix, change(3), FIXED)
    assert advance(p, group, fix, "test")["state"] == "failed"
    for stage in ("review", "repair"):
        advance(p, group, fix, stage, deny=True)
    assert len(seen) == 2 and call(p)["groups"][group]["state"] == "exhausted"
    with chat_history(*p) as log:
        board = replay(log)
        assert board.attempts[fix["token"]].test
        event = board.attempts[fix["token"]].test
        assert isinstance(event, Execution)
        for edit in ({"required_results": {}}, {"state": "passed"}):
            with pytest.raises(ValueError):
                board.apply(event.model_copy(update=edit))


def test_each_example_checked_and_only_failed_examples_learned(tmp_path, monkeypatch):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.required_checks import known

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed", "passed")
    seen = probe(monkeypatch, "passed", "failed", "passed", "passed", "passed", "passed")
    group, op = start(p, evidence_review=True, required_checks=["f() == 1", "g() == 2"])
    result(p, op, change(2))
    first = advance(p, group, op, "test")
    assert sorted(first["required_results"].values()) == ["failed", "passed"]
    (fix,) = advance(p, group, op, "repair")["calls"]
    result(p, fix, change(), FIXED)
    advance(p, group, fix, "test")
    (review,) = advance(p, group, fix, "review")["calls"]
    result(p, review, APPROVE, LATER)
    call(p, {**integrate(fix), "group": group})
    assert len(seen) == 6
    invoke(p, approval=invoke(p)["digest"])
    with chat_history(*p) as log:
        assert known(log, replay(log), "app.py") == ["g() == 2"]


def test_equivalent_zero_calls_cannot_pin_conflicting_expectations(tmp_path):
    p = configured(tmp_path)
    for expected in [1, 2]:
        body = {
            **order(p),
            "mode": "balanced",
            "evidence_review": True,
            "required_checks": ["f(-0) == 1", f"f(0) == {expected}"],
        }
        call(p, body, deny=True)


def test_applied_conditional_repair_is_available_for_fresh_approval(tmp_path, monkeypatch):
    from test_checked_repair_028 import refused

    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.required_checks import known

    p, group, op, _ = refused(tmp_path, monkeypatch)
    seen = probe(monkeypatch, "failed", "passed", "passed")
    (fix,) = advance(p, group, op, "repair")["calls"]
    result(p, fix, change(), FIXED)
    advance(p, group, fix, "test")
    (review,) = advance(p, group, fix, "review")["calls"]
    result(p, review, APPROVE, LAST)
    call(p, {**integrate(fix), "group": group})
    assert len(seen) == 3
    with chat_history(*p) as log:
        assert not known(log, replay(log), "app.py")
    invoke(p, approval=invoke(p)["digest"])
    with chat_history(*p) as log:
        assert known(log, replay(log), "app.py") == ["f() == 1"]
