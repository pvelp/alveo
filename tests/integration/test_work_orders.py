"""Check the real proposal, review and correction boundary without a host."""

import json

import pytest
from test_balanced import (
    LATER,
    REVISE,
    advance,
    call,
    change,
    configured,
    order,
    result,
    runner,
    start,
)
from test_coordinator import view


def payload(op):
    return json.loads(op["args"]["prompt"].splitlines()[-1])


def test_order_binds_context_and_approval(tmp_path):
    p = configured(tmp_path)
    request = {**order(p), "mode": "balanced"}
    preview = call(p, request)
    data = payload(preview["calls"][0])
    assert data["objective"] and data["editable"] == ["app.py"]
    contract = data["work_order"]
    assert contract["read_only"] == ["test_app.py"]
    assert contract["verification"] == "unittest"
    assert contract["non_goals"] and contract["evidence"] and contract["stop"]
    (p[0] / "test_app.py").write_text("assert False")
    call(p, request, preview["digest"], deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize("reason", ["missing-decision", "out-of-scope", "cannot-complete"])
def test_worker_stops_without_a_proposal(tmp_path, reason):
    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, {"stop": reason, **change()}, deny=True)
    result(p, op, {"stop": "continue"}, deny=True)
    receipt = result(p, op, {"stop": reason})
    assert receipt["state"] == "failed" and receipt["stop_reason"] == reason
    assert receipt["accepted"] is False
    assert any(reason in blocker for blocker in view(p)["blockers"])
    assert not call(p)["pending"]
    advance(p, group, op, "test", deny=True)
    result(p, op, change(), deny=True)


def test_same_order_on_repair_and_dispute_blocks_progress(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (reviewer,) = advance(p, group, op, "review")["calls"]
    result(p, reviewer, REVISE, LATER)
    (repair,) = advance(p, group, op, "repair")["calls"]
    assert payload(repair)["work_order"] == payload(op)["work_order"]
    receipt = result(p, repair, {"stop": "disputed-finding"}, LATER)
    assert receipt["stop_reason"] == "disputed-finding"
    advance(p, group, op, "repair", deny=True)


def review_case(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (reviewer,) = advance(p, group, op, "review")["calls"]
    return p, group, op, reviewer


@pytest.mark.parametrize("severity", ["normal", "critical"])
def test_finding_requires_evidence_bound_to_changed_source(tmp_path, monkeypatch, severity):
    p, group, op, reviewer = review_case(tmp_path, monkeypatch)
    proof = {
        "excerpt": "return 1",
        "severity": severity,
        "impact": "Wrong total",
        "reproduce": "Call f()",
    }
    finding = {**REVISE["findings"][0], "evidence": proof}
    response = {"verdict": "request_changes", "findings": [finding]}
    result(p, reviewer, response, LATER, deny=True)
    proof["excerpt"] = "return 2"
    proof["impact"] = " "
    result(p, reviewer, response, LATER, deny=True)
    proof["impact"] = "Wrong total"
    receipt = result(p, reviewer, response, LATER)
    if severity == "critical":
        assert receipt["stop_reason"] == "critical-finding"
        advance(p, group, op, "repair", deny=True)
    else:
        (repair,) = advance(p, group, op, "repair")["calls"]
        assert payload(repair)["review"] == response


def test_incomplete_review_stops_the_group(tmp_path, monkeypatch):
    p, group, op, reviewer = review_case(tmp_path, monkeypatch)
    assert "incomplete-review" in reviewer["args"]["prompt"]
    receipt = result(p, reviewer, {"stop": "incomplete-review"}, LATER)
    assert receipt["stop_reason"] == "incomplete-review"
    advance(p, group, op, "repair", deny=True)


def test_guided_review_stop_survives_reload(tmp_path, monkeypatch):
    from test_chat_delivery import approve, proposal, step

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    op = proposal(p)
    result(p, op, change(2))
    approve(p, step(p, op))
    (reviewer,) = approve(p, step(p, op))["calls"]
    result(p, reviewer, {"stop": "incomplete-review"}, LATER)
    assert call(p)["code"][op["token"]]["next"] == "blocked"
    call(p, step(p, op), deny=True)


def test_no_automatic_repair_without_proof(tmp_path, monkeypatch):
    p, group, op, reviewer = review_case(tmp_path, monkeypatch)
    bare = {"path": "app.py", "line": 2, "message": "Wrong total."}
    response = {"verdict": "request_changes", "findings": [bare]}
    report = result(p, reviewer, response, LATER)
    assert report["state"] == "failed" and report["stop_reason"] == "incomplete-review"
    advance(p, group, op, "repair", deny=True)
