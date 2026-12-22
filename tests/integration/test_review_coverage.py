"""Use real chat receipts to exercise coverage stops and new owner approvals."""

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
    LATER,
    REQUEST,
    TEST,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
    start,
)
from test_work_orders import payload

EDITABLE = {REQUEST: {"editable": ["app.py", "test_app.py"]}}


def test_read_only_review_requires_new_evidence_and_fresh_approval(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed", "passed", "passed")
    group, op = start(p)
    result(p, op, change())
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    assert payload(review)["editable_tests"] == []
    assert payload(review)["files"]["test_app.py"] == TEST
    stopped = result(p, review, {"stop": "incomplete-review"}, LATER)
    assert "read-only" in stopped["recovery"]
    assert "approval" in stopped["recovery"]
    status = call(p)
    assert status["results"][-1]["recovery"] == stopped["recovery"]
    assert not status["pending"] and status["groups"][group]["state"] == "blocked"
    advance(p, group, op, "review", deny=True)
    call(p, {**integrate(op), "group": group}, deny=True)
    body = {**order(p), "mode": "balanced"}
    call(p, body, deny=True)
    call(p, {**body, "code": {REQUEST: {"editable": ["app.py"]}}}, deny=True)
    scoped = call(p, {**body, "code": EDITABLE})
    assert scoped["state"] == "preview"
    assert scoped["delivery"]["path"] == "full"
    assert not call(p)["pending"]
    (p[0] / "test_app.py").write_text(
        TEST + "    def test_exact(self): self.assertIs(type(f()), int)\n"
    )
    call(p, {**body, "code": EDITABLE}, scoped["digest"], deny=True)
    preview = call(p, body)
    assert preview["delivery"]["path"] == "full"
    assert preview["operation"]["supersedes"] == {op["token"]: preview["calls"][0]["token"]}
    fresh = call(p, body, preview["digest"])
    new_group = fresh["group"]
    assert group != new_group and call(p)["groups"][group]["state"] == "blocked"
    (new,) = fresh["calls"]
    result(p, new, change(), FIXED)
    advance(p, new_group, new, "review", deny=True)
    advance(p, new_group, new, "test")
    (review,) = advance(p, new_group, new, "review")["calls"]
    assert "Full review" in review["args"]["prompt"]
    result(p, review, APPROVE, FIXED)
    patch = call(p, {**integrate(new), "group": new_group})
    assert len(runs) == 3 and not patch["accepted"]


def test_approved_suite_can_receive_an_evidenced_coverage_repair(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed", "passed", "passed")
    group, op = start(p, code=EDITABLE)
    result(p, op, change())
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    assert payload(review)["editable_tests"] == ["test_app.py"]
    finding = {
        "path": "app.py",
        "line": 2,
        "message": "Test the exact return type.",
        "evidence": {
            "severity": "normal",
            "excerpt": "return 1",
            "impact": "The equality test cannot detect boolean results.",
            "reproduce": "Return True and run test_value.",
        },
    }
    result(p, review, {"verdict": "request_changes", "findings": [finding]}, LATER)
    (repair,) = advance(p, group, op, "repair")["calls"]
    assert payload(repair)["editable"] == ["app.py", "test_app.py"]
    assert payload(repair)["review"]["findings"] == [finding]
    tests = TEST + "    def test_exact(self): self.assertIs(type(f()), int)\n"
    updated = change()
    updated["files"].append({"path": "test_app.py", "content": tests})
    result(p, repair, updated, FIXED)
    advance(p, group, repair, "test")
    (second,) = advance(p, group, repair, "review")["calls"]
    assert "Full review" in second["args"]["prompt"]
    result(p, second, APPROVE, FIXED)
    patch = call(p, {**integrate(repair), "group": group})
    assert [row["test_app.py"] for row in runs] == [TEST, tests, tests]
    assert not patch["accepted"] and (p[0] / "test_app.py").read_text() == TEST


@pytest.mark.parametrize("reason", ["critical-finding", "incomplete-review"])
def test_explicit_stop_never_starts_an_automatic_repair(tmp_path, monkeypatch, reason):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p, code=EDITABLE)
    result(p, op, change())
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    stopped = result(p, review, {"stop": reason}, LATER)
    advance(p, group, op, "repair", deny=True)
    assert not call(p)["pending"]
    if reason == "critical-finding":
        assert "recovery" not in stopped
        (p[0] / "test_app.py").write_text(TEST + "# updated")
        call(p, {**order(p), "mode": "balanced", "code": EDITABLE}, deny=True)
    else:
        assert "editable" in stopped["recovery"]


def test_coverage_recovery_cannot_drop_a_pinned_regression(tmp_path, monkeypatch):
    from test_balanced import LAST
    from test_chat_cycle import cycle, deliver
    from test_post_review import probe, reviewed

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed", "failed", "passed", "passed")
    group, op = reviewed(p)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    assert call(p, cmd, call(p, cmd)["digest"])["next"] == "repair"
    repair = deliver(p, group, cycle(p))
    result(p, repair, change(), FIXED)
    review = deliver(p, group, cycle(p))
    stopped = result(p, review, {"stop": "incomplete-review"}, LAST)
    call(p, {**order(p), "mode": "balanced", "code": EDITABLE}, deny=True)
    assert "regression" in stopped["recovery"]


def test_stopped_group_requires_reconciliation_before_any_reassignment(tmp_path, monkeypatch):
    from test_balanced import FEATURE, pair, roster, setup_team

    p = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "passed")
    group, first, second = pair(p)
    advance(p, group, first, "test")
    (review,) = advance(p, group, first, "review")["calls"]
    stopped = result(p, review, {"stop": "incomplete-review"}, LATER)
    assert "Reconcile" in stopped["recovery"] and "Preview" not in stopped["recovery"]
    advance(p, group, second, "test", deny=True)
    body = {
        "action": "assign",
        "mode": "balanced",
        "feature": FEATURE,
        "threads": roster(p),
        "assigned": {"T001": "backend"},
        "code": {"T001": EDITABLE[REQUEST]},
    }
    call(p, body, deny=True)


def test_owner_can_supply_a_missing_new_test_as_read_only_context(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    scope = {
        REQUEST: {"editable": ["app.py"], "create": ["test_more.py"], "context": ["test_app.py"]}
    }
    group, op = start(p, code=scope)
    result(p, op, change())
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    result(p, review, {"stop": "incomplete-review"}, LATER)
    (p[0] / "test_more.py").write_text(TEST.replace("test_value", "test_more"))
    body = {**order(p), "mode": "balanced"}
    bad = {REQUEST: {"editable": ["test_app.py"], "context": ["app.py", "test_more.py"]}}
    call(p, {**body, "code": bad}, deny=True)
    code = {REQUEST: {"editable": ["app.py"], "context": ["test_app.py", "test_more.py"]}}
    preview = call(p, {**body, "code": code})
    assert preview["state"] == "preview"
    assert payload(preview["calls"][0])["work_order"]["read_only"] == [
        "test_app.py",
        "test_more.py",
    ]
