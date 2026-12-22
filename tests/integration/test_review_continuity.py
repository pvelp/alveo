"""Approved reviewer assignment, independent receipts and bounded reassessment."""

import os
from copy import deepcopy

import pytest
from test_balanced import (
    APPROVE,
    FEATURE,
    LATER,
    REVIEW,
    REVISE,
    ROLES,
    SCOPE,
    SOURCE,
    TEST,
    advance,
    call,
    change,
    configured,
    order,
    result,
    roster,
    runner,
    setup_team,
    start,
)
from test_chat_accept import invoke
from test_chat_cycle import cycle
from test_team_chat import NEXT, QA, thread

STOP = {"stop": "incomplete-review"}


def pair(tmp_path, monkeypatch):
    from alveo.bootstrap import connect
    from alveo.config.models import QualityConfig

    original = connect._configuration

    def repair_allowed(*args):
        return original(*args).model_copy(update={"quality": QualityConfig(max_repair_attempts=1)})

    monkeypatch.setattr(connect, "_configuration", repair_allowed)
    monkeypatch.setitem(ROLES, "qa", QA)
    p = setup_team(tmp_path, spec=True)
    (p[0] / "other.py").write_text(SOURCE)
    (p[0] / "test_other.py").write_text(TEST.replace("from app", "from other"))
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 [P] Fix app.py to return one\n- [ ] T002 [P] Fix other.py to return one\n"
    )
    job = dict(
        action="assign",
        mode="balanced",
        parallel_review=True,
        threads=roster(p),
        feature=FEATURE,
        assigned={"T001": "backend", "T002": "architect"},
        code={"T001": SCOPE, "T002": {"editable": ["other.py"], "context": ["test_other.py"]}},
    )
    return p, job


def ready(p, job):
    preview = call(p, job)
    assert preview["operation"]["grant"]["reviewers"] == {"T001": REVIEW, "T002": QA}
    call(p, {**job, "parallel_review": False}, preview["digest"], deny=True)
    reserved = call(p, job, preview["digest"])
    a, b = reserved["calls"]
    result(p, a, change())
    result(p, b, change(path="other.py"))
    refresh = cycle(p)
    assert refresh["step"] == "review"
    return dict(group=reserved["group"], cursor=refresh["cursor"], threads=roster(p))


def test_review_wave_requires_both_threads(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        runner(monkeypatch, "passed", "passed", "passed")
    refresh = ready(p, job)
    a, b = cycle(p, **refresh)["calls"]
    assert a["args"]["threadId"] == REVIEW and b["args"]["threadId"] == QA
    assert a["token"] != b["token"] and b["role"] == "qa"
    assert "other.py" not in a["args"]["prompt"] and "app.py" not in b["args"]["prompt"]
    assert "critical-finding" in b["args"]["prompt"]
    cycle(p, deny=True, **refresh)
    result(p, {**b, "token": a["token"]}, APPROVE, deny=True)
    result(p, b, APPROVE)
    assert cycle(p)["state"] == "reconcile"
    result(p, a, APPROVE)
    assert cycle(p)["state"] == "patch"
    assert cycle(p)["state"] == "patch"
    assert invoke(p, task="T002")["state"] == "preview"


def test_recovery_once_same_reviewer(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed", "passed")
    group, op = start(p, review_recovery=True)
    result(p, op, change())
    advance(p, group, op, "test")
    first = advance(p, group, op, "review")["calls"][0]
    assert result(p, first, STOP)["reassess"]
    from test_coordinator import view

    assert not view(p)["blockers"]
    second = advance(p, group, op, "review")["calls"][0]
    assert second["token"] != first["token"] and second["args"]["threadId"] == REVIEW
    text = second["args"]["prompt"]
    assert "Full review." in text and "Reassessment" in text and "test_app.py" in text
    result(p, first, APPROVE, LATER, deny=True)
    result(p, second, APPROVE, LATER)
    assert cycle(p)["state"] == "patch" and len(runs) == 2


@pytest.mark.parametrize("reason", ["critical", "stale", "repeat", "ordinary", "missing"])
def test_recovery_boundaries(tmp_path, monkeypatch, reason):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p, review_recovery=reason != "ordinary")
    result(p, op, change())
    advance(p, group, op, "test")
    first = advance(p, group, op, "review")["calls"][0]
    answer = dict(STOP)
    if reason == "critical":
        answer = {"stop": "critical-finding"}
    if reason == "missing":
        answer = {
            "verdict": "request_changes",
            "findings": [{"path": "app.py", "line": 2, "message": "Bad."}],
        }
    result(p, first, answer)
    if reason == "stale":
        (p[0] / "test_app.py").write_text(TEST + "\n")
    if reason == "repeat":
        second = advance(p, group, op, "review")["calls"][0]
        result(p, second, STOP, LATER)
    advance(p, group, op, "review", deny=True)
    assert not call(p)["pending"]


def test_single_task_cannot_add_qa(tmp_path):
    p = configured(tmp_path)
    call(p, {**order(p), "mode": "balanced", "parallel_review": True}, deny=True)
    call(p, {**order(p), "review_recovery": True}, deny=True)


def test_one_reassessment_per_grant(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed")
    refresh = ready(p, {**job, "review_recovery": True})
    a, b = cycle(p, **refresh)["calls"]
    assert result(p, b, STOP)["reassess"]
    assert "reassess" not in result(p, a, STOP)
    assert cycle(p, group=refresh["group"])["state"] == "blocked"


def test_reconcile_peer_before_correction(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed")
    refresh = ready(p, job)
    a, b = cycle(p, **refresh)["calls"]
    issue = deepcopy(REVISE)
    finding = issue["findings"][0]
    finding["path"] = "other.py"
    finding["evidence"]["excerpt"] = "return 1"
    partial = deepcopy(issue)
    del partial["findings"][0]["evidence"]["excerpt"]
    assert result(p, b, partial)["state"] == "reference-required"
    req = {"action": "reference", "thread": thread(p, QA, NEXT), "token": b["token"]}
    call(p, req, deny=True)
    result(p, a, APPROVE)
    fix = call(p, req, call(p, req)["digest"])["calls"][0]
    assert fix["args"]["threadId"] == QA
    result(p, fix, issue, LATER)
    refresh = cycle(p)
    assert refresh["step"] == "repair"
    repair = cycle(p, group=refresh["group"], cursor=refresh["cursor"], threads=roster(p))["calls"][
        0
    ]
    assert repair["role"] == "architect"


def test_qa_recovery_stays_with_qa(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed", "passed")
    refresh = ready(p, {**job, "review_recovery": True})
    a, b = cycle(p, **refresh)["calls"]
    result(p, a, APPROVE)
    result(p, b, STOP)
    follow = cycle(p)
    assert follow["role"] == "qa"
    (fix,) = cycle(p, group=follow["group"], cursor=follow["cursor"], threads=roster(p))["calls"]
    assert fix["args"]["threadId"] == QA
    result(p, fix, APPROVE, LATER)
    assert cycle(p)["state"] == "patch"


def test_office_review_matches_preview(tmp_path, monkeypatch):
    from test_office_controls import control
    from test_team_chat import COORD

    from alveo.orchestration.office_controls import Host

    p, job = pair(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed")
    ready(p, job)
    host = Host.model_validate(
        {"coordinator": COORD, "threads": [dict(row, archived=False) for row in roster(p)]}
    )
    transaction = control(p, "review", feature=FEATURE)
    preview = transaction.prepare(host)
    assert len(preview["calls"]) == 2 and not call(p)["pending"]
    assert transaction.confirm(host, preview["digest"])["calls"] == preview["calls"]


def test_reassessment_waits_for_current_activity(tmp_path, monkeypatch):
    from test_coordinator import view

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p, review_recovery=True)
    result(p, op, change())
    advance(p, group, op, "test")
    first = advance(p, group, op, "review")["calls"][0]
    result(p, first, STOP)
    call(p, {"action": "observe", "thread": thread(p, REVIEW, LATER)})
    assert view(p)["blockers"]
    advance(p, group, op, "review", deny=True)
    assert not call(p)["pending"]


def test_running_review_receipt_authorizes_only_refresh(tmp_path, monkeypatch):
    from test_foreground_coordinator import drive, request

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p, review_recovery=True)
    result(p, op, change())
    advance(p, group, op, "test")
    first = advance(p, group, op, "review")["calls"][0]
    call(p, dict(action="observe", thread=thread(p, REVIEW, NEXT, "active"), token=first["token"]))

    def finish(_):
        result(p, first, STOP)

    monkeypatch.setattr("alveo.orchestration.foreground.sleep", finish)
    assert drive(p, request(p, group)) == [
        {"state": "waiting", "running": 1, "accepted": False},
        {"state": "refresh", "step": "review", "role": "quality-reviewer", "accepted": False},
    ]
    assert not call(p)["pending"]


def test_busy_second_reviewer_does_not_redirect(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed")
    refresh = ready(p, job)
    next(t for t in refresh["threads"] if t["id"] == QA)["status"] = "active"
    (first,) = cycle(p, **refresh)["calls"]
    assert first["args"]["threadId"] == REVIEW
    result(p, first, APPROVE)
    again = cycle(p)
    assert again["step"] == "review" and again["role"] == "qa"
    (other,) = cycle(p, group=again["group"], cursor=again["cursor"], threads=roster(p))["calls"]
    assert other["args"]["threadId"] == QA


def test_recover_out_of_order_review_before_using_same_chat(tmp_path, monkeypatch):
    from test_team_chat import approve

    p, job = pair(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed", "passed")
    reservation = approve(p, {**job, "parallel_review": False, "review_recovery": True})
    group = reservation["group"]
    a, b = reservation["calls"]
    result(p, a, change())
    result(p, b, change(path="other.py"))
    assert cycle(p)["step"] == "review"
    (op,) = advance(p, group, b, "review")["calls"]
    assert result(p, op, STOP)["reassess"]
    advance(p, group, a, "review", deny=True)
    again = cycle(p)
    (retry,) = cycle(p, group=group, cursor=again["cursor"], threads=roster(p))["calls"]
    assert retry["task"] == "T002"
    result(p, retry, APPROVE, LATER)
    (remaining,) = advance(p, group, a, "review")["calls"]
    assert remaining["task"] == "T001"


def test_changed_reviewer_activity_blocks_reference(tmp_path, monkeypatch):
    from test_review_reference import setup

    p, _, _, _, review, missing, body = setup(tmp_path, monkeypatch)
    assert result(p, review, missing)["state"] == "reference-required"
    call(p, {"action": "observe", "thread": thread(p, REVIEW, LATER)})
    call(p, body, deny=True)


def test_wrong_role_cannot_review_its_own_work(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    call(p, {**job, "assigned": {"T001": "backend", "T002": "qa"}}, deny=True)
    call(p, {**job, "assigned": {}, "code": "adaptive"}, deny=True)
    assert not call(p)["pending"]
