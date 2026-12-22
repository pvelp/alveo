"""Fresh Balanced previews describe the participants actually bound for delivery."""

import pytest
from test_balanced import (
    REQUEST,
    REVIEW,
    ROLES,
    call,
    change,
    configured,
    order,
    result,
    runner,
)
from test_chat_cycle import cycle, deliver
from test_exact_edit import EXACT
from test_grouped_proposals import prepared
from test_review_continuity import pair
from test_team_chat import ARCH, COORD, DEV, NEXT, QA
from test_web_delivery import job, site


@pytest.mark.parametrize(
    ("objective", "local", "route", "recipients", "reason"),
    [
        (EXACT, True, "exact-edit", [], "unique"),
        ("Correct API rounding", True, "coordinator", [COORD], "isolated"),
        (EXACT, False, "specialist", [DEV], "enabled"),
        ("Adjust API payment rounding", True, "specialist", [DEV], "risk"),
        ("Fix it", True, "specialist", [DEV], "uncertain"),
    ],
)
def test_preview_matches_author_and_independent_review(
    tmp_path, monkeypatch, objective, local, route, recipients, reason
):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(objective)
    command = {**order(p), "mode": "balanced", "coordinator_author": local}
    if not local or objective == "Fix it":
        command["assigned"] = {REQUEST: "backend"}
    preview = call(p, command)
    team = preview["team"]
    assert team["route"] == route and reason in team["reason"].lower()
    workers = ["backend"] if DEV in recipients else []
    assert team["participants"] == ["coordinator", *workers, "quality-reviewer"]
    assert team["reviewers"] == ["quality-reviewer"]
    assert not call(p)["pending"]
    reserved = call(p, command, preview["digest"])
    assert reserved["team"] == team
    assert [op["args"]["threadId"] for op in reserved["calls"]] == recipients
    if recipients:
        result(p, reserved["calls"][0], change())
    runner(monkeypatch, "passed")
    review = deliver(p, reserved["group"], cycle(p))
    assert review["args"]["threadId"] == REVIEW
    assert "team" not in review


def test_specialist_fallback_respects_overrides_and_eligibility(tmp_path):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text("Adjust payment rounding")
    command = {**order(p), "mode": "balanced", "coordinator_author": True}
    plan = call(p, command)
    assert plan["calls"][0]["args"]["threadId"] == DEV
    explicit = {**command, "assigned": {REQUEST: "architect"}}
    call(p, explicit, plan["digest"], deny=True)
    override = call(p, explicit)
    assert override["calls"][0]["args"]["threadId"] == ARCH
    assert override["team"]["participants"] == ["coordinator", "architect", "quality-reviewer"]
    (p[0] / REQUEST).write_text("Review the payment architecture")
    assert call(p, command)["calls"][0]["args"]["threadId"] == ARCH
    (p[0] / REQUEST).write_text("Correct API rounding")
    writable = {REQUEST: {"editable": ["app.py", "test_app.py"]}}
    plan = call(p, {**command, "code": writable})
    assert plan["calls"][0]["args"]["threadId"] == DEV
    assert "read-only" in plan["team"]["reason"]
    assert "team" not in call(p, order(p))


def test_web_fallback_selects_only_idle_specialists_with_opt_in(tmp_path, monkeypatch):
    monkeypatch.setitem(ROLES, "frontend", NEXT)
    p = site(tmp_path)
    (p[0] / REQUEST).write_text("Adjust payment rounding")
    command = {**job(p), "mode": "balanced"}
    legacy = call(p, command)
    assert legacy["calls"][0]["args"]["threadId"] == ARCH
    command["coordinator_author"] = True
    plan = call(p, command)
    assert plan["calls"][0]["args"]["threadId"] == NEXT
    assert plan["team"]["participants"] == ["coordinator", "frontend", "quality-reviewer"]
    next(t for t in command["threads"] if t["id"] == NEXT)["status"] = "active"
    call(p, command, plan["digest"], deny=True)
    busy = call(p, command)
    assert busy["calls"][0]["args"]["threadId"] == ARCH
    assert "frontend" not in busy["team"]["participants"]


def test_grouped_author_counts_once(tmp_path):
    p, command = prepared(tmp_path)
    plan = call(p, command)
    assert len(plan["calls"]) == 1
    assert plan["team"]["participants"] == ["coordinator", "backend", "quality-reviewer"]
    assert "group" in plan["team"]["reason"]


def test_parallel_review_includes_both_reviewers(tmp_path, monkeypatch):
    p, command = pair(tmp_path, monkeypatch)
    plan = call(p, command)
    assert plan["operation"]["grant"]["reviewers"] == {"T001": REVIEW, "T002": QA}
    assert plan["team"]["reviewers"] == ["quality-reviewer", "qa"]
    assert set(plan["team"]["participants"]) == {"coordinator", *ROLES}
