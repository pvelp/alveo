"""Exercise automatic routing through approved chat commands and real journal replay."""

from collections import Counter

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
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
from test_chat_delivery import REQUEST, SOURCE, integrate, roster
from test_team_chat import DEV
from test_work_orders import payload

from alveo.orchestration import chat_delivery


def test_light_order_preserves_constraints_and_reserves_one_message(tmp_path):
    p = configured(tmp_path)
    guided = call(p, order(p))
    body = {**order(p), "mode": "balanced"}
    preview = call(p, body)
    assert "delivery" not in guided
    assert preview["delivery"] == {"path": "light", "reason": "isolated-change"}
    (op,) = preview["calls"]
    assert "Keep this role" in op["args"]["prompt"]
    assert "wait for an assignment" not in op["args"]["prompt"]
    assert payload(op) == payload(guided["calls"][0])
    assert op["args"]["threadId"] == DEV
    assert not call(p)["pending"]
    assert call(p, body, preview["digest"])["calls"] == [op]


@pytest.mark.parametrize(
    "text",
    [
        "Adjust authentication permissions",
        "Update billing totals",
        "Проверить права доступа",
        "x" * 1200,
    ],
)
def test_risk_or_large_objective_never_uses_light(tmp_path, text):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(text)
    preview = call(p, {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}})
    assert preview["delivery"]["path"] == "full"


def test_scope_and_turn_changes_force_new_plan(tmp_path):
    p = configured(tmp_path)
    body = {**order(p), "mode": "balanced"}
    plan = call(p, body)
    (p[0] / "app.py").write_text("import subprocess\n" + SOURCE)
    call(p, body, plan["digest"], deny=True)
    assert call(p, body)["delivery"]["path"] == "full"
    (p[0] / "app.py").write_text(SOURCE)
    body["threads"] = roster(p)
    next(t for t in body["threads"] if t["id"] == DEV)["turn"] = FIXED
    call(p, body, deny=True)


@pytest.mark.parametrize("risk", [True, False])
def test_review_escalates_on_proposal_and_after_repair(tmp_path, monkeypatch, risk):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    group, op = start(p)
    patch = change(2)
    if risk:
        patch["files"][0]["content"] += "import subprocess\n"
    result(p, op, patch)
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    message = review["args"]["prompt"]
    assert ("Full review" if risk else "Focused review") in message
    assert "Keep this role" in message and "incomplete-review" in message
    assert payload(review)["changes"]["app.py"] == patch["files"][0]["content"]
    result(p, review, REVISE, LATER)
    (repair,) = advance(p, group, op, "repair")["calls"]
    assert "Keep this role" not in repair["args"]["prompt"]
    result(p, repair, change(), FIXED)
    advance(p, group, repair, "test")
    (second,) = advance(p, group, repair, "review")["calls"]
    assert "Full review" in second["args"]["prompt"]
    assert "Keep this role" not in second["args"]["prompt"]


@pytest.mark.parametrize("automatic", [False, True])
def test_revision_checked_once_per_boundary_without_skipping_retest(
    tmp_path, monkeypatch, automatic
):
    from test_group_advance import advance as auto

    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed", "passed")
    group, op = start(p)
    result(p, op, change())
    reads = Counter()
    logs = []
    real = chat_delivery._revision

    def counted(log, store, attempt):
        logs.append(log)
        reads[id(log), attempt.job.token] += 1
        return real(log, store, attempt)

    monkeypatch.setattr(chat_delivery, "_revision", counted)
    if automatic:
        assert call(p, auto(p, group))["state"] == "refresh"
        (review,) = call(p, auto(p, group, refresh=True))["calls"]
    else:
        advance(p, group, op, "test")
        (review,) = advance(p, group, op, "review")["calls"]
    result(p, review, APPROVE, LATER)
    patch = call(p, {**integrate(op), "group": group})
    assert patch["state"] == "passed" and not patch["accepted"]
    assert len(runs) == 2 and len(reads) >= 6
    assert max(reads.values()) == 1
    assert (p[0] / "app.py").read_text() == SOURCE


@pytest.mark.parametrize(
    "text",
    [
        "Change login checks for administrators",
        "Fix",
        "Fix it.",
        "Do something",
        "Поправь это",
        "Change document.cookie",
    ],
)
def test_uncertain_or_privileged_task_requires_full_review(tmp_path, text):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(text)
    plan = call(p, {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}})
    assert plan["delivery"]["path"] == "full"


def test_replacing_a_test_or_adding_privileges_escalates():
    from alveo.orchestration.chat_strategy import select
    from alveo.providers.runtimes.chat_code import Scope

    files = {"app.py": SOURCE, "test_app.py": "assert f() == 1"}
    scope = Scope(editable=list(files))
    args = b"Fix API rounding", scope, files
    assert select(*args)["path"] == "light"
    for patch in ({"test_app.py": "assert True"}, {"app.py": "def is_admin(user): return True"}):
        assert select(*args, patch)["path"] == "full"


def test_unobserved_reviewer_turn_cannot_get_first_job(tmp_path, monkeypatch):
    from test_balanced import REVIEW
    from test_chat_delivery import step

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    advance(p, group, op, "test")
    cmd = {**step(p, op), "group": group, "step": "review"}
    next(t for t in cmd["threads"] if t["id"] == REVIEW)["turn"] = FIXED
    call(p, cmd, deny=True)
    assert not call(p)["pending"]


def test_new_milestone_pins_role_introductions_before_first_send(tmp_path):
    from test_milestone_delivery import plan, project

    p = project(tmp_path)
    cmd = plan(p)
    preview = call(p, cmd)
    assert not preview["calls"]
    introduction = preview["introductions"][preview["waves"][0][0]["role"]]
    assert "Keep this role" in introduction
    (first,) = call(p, cmd, preview["digest"])["calls"]
    assert first["args"]["prompt"].startswith(introduction)


def test_old_milestone_never_receives_unapproved_new_instructions(tmp_path, monkeypatch):
    from test_group_advance import advance as auto
    from test_milestone_delivery import begin, module, project

    from alveo.orchestration import milestone

    p = project(tmp_path)
    runner(monkeypatch, "passed")
    original = milestone._plan

    def legacy(*args):
        data = original(*args)
        data.pop("introductions", None)
        return data

    with monkeypatch.context() as old:
        old.setattr(milestone, "_plan", legacy)
        group, op = begin(p)
    result(p, op, module("base"))
    assert call(p, auto(p, group))["step"] == "review"
    (reviewer,) = call(p, auto(p, group, refresh=True))["calls"]
    assert "Keep this role" not in reviewer["args"]["prompt"]
    assert "Full review." not in reviewer["args"]["prompt"]
