"""Balanced team selection from operator-selected existing file scopes."""

import json

import pytest
from test_balanced import FEATURE, REVIEW, SOURCE, TEST, call
from test_coordinator import run, view
from test_grouped_proposals import prepared
from test_milestone import ARGS, activity
from test_team_chat import COORD, DEV, NEXT, site


def select(tmp_path, count=2):
    paths, job = prepared(tmp_path)
    root = paths[0]
    tasks = root / FEATURE / "tasks.md"
    if count == 3:
        (root / "third.py").write_text(SOURCE)
        (root / "test_third.py").write_text(TEST.replace("from app", "from third"))
        tasks.write_text(tasks.read_text() + "- [ ] T003 [P] Fix third.py to return one\n")
        job["code"]["T003"] = {"editable": ["third.py"], "context": ["test_third.py"]}
    return paths, {**activity(job), "code": job["code"]}


def report(paths, observations):
    return view(paths, *ARGS, "--availability", body=observations)


def test_one_developer_and_reviewer_before_proposing_extra_roles(tmp_path):
    p = site(tmp_path, spec=True)
    (p[0] / FEATURE / "tasks.md").write_text(
        "- [ ] T001 [P] Create api.py and test_api.py\n"
        "- [ ] T002 [P] Create backend.py and test_backend.py\n"
        "- [ ] T003 [P] Create README documentation in guide.md\n"
    )
    assert view(p, *ARGS)["staffing"]["roles"] == ["backend", "quality-reviewer"]


@pytest.mark.parametrize("count", [2, 3])
def test_one_group_matches_real_preview(tmp_path, count):
    p, body = select(tmp_path, count)
    before = call(p)
    plan = report(p, body)
    ready = plan["availability"]
    command = {**body, **ready["assignment"], "feature": FEATURE, "action": "assign"}
    assert command["group_author"] and command["assigned"] == dict.fromkeys(body["code"], "backend")
    preview = call(p, command)
    assert ready["plan_id"] == preview["plan_id"]
    assert preview["team"]["participants"] == ["coordinator", "backend", "quality-reviewer"]
    assert len(preview["calls"]) == 1
    assert len(preview["operation"]["pending"]) == count
    for private in [SOURCE, DEV, REVIEW, COORD, preview["digest"], "return one"]:
        assert private not in json.dumps(plan)
    assert call(p) == before
    call(p, command, ready["plan_id"], deny=True)
    assert call(p, command, preview["digest"])["state"] == "reserved"


@pytest.mark.parametrize("reason", ["risk", "source", "ambiguous", "scope", "different-author"])
def test_narrow_selection_before_grouping(tmp_path, reason):
    p, body = select(tmp_path)
    tasks = p[0] / FEATURE / "tasks.md"
    if reason == "source":
        (p[0] / "other.py").write_text("# payment\n" + SOURCE)
    if reason == "risk":
        tasks.write_text(tasks.read_text().replace("Fix other", "Fix payment in other"))
    if reason == "ambiguous":
        tasks.write_text(tasks.read_text().replace("Fix other.py to return one", "Maybe other.py"))
    if reason == "scope":
        body["code"]["T002"]["context"] = ["test_app.py"]
    if reason == "different-author":
        body["assigned"] = {"T002": "architect"}
    ready = report(p, body)["availability"]
    fragment = ready["assignment"]
    assert not fragment.get("group_author") and list(fragment["code"]) == ["T001"]
    assert fragment["assigned"] == {"T001": "backend"}
    preview = call(p, {**body, **fragment, "feature": FEATURE, "action": "assign"})
    assert ready["plan_id"] == preview["plan_id"]


@pytest.mark.parametrize("role", [DEV, REVIEW])
def test_busy_member_prevents_automatic_dispatch(tmp_path, role):
    p, body = select(tmp_path)
    next(t for t in body["threads"] if t["id"] == role)["status"] = "active"
    data = report(p, body)
    assert not data["availability"]["plan_id"] and data["next"]["action"] == "wait"
    assert not data["suggested_assignments"]


def test_honor_explicit_author_and_changes(tmp_path):
    p, body = select(tmp_path)
    body["assigned"] = dict.fromkeys(body["code"], "architect")
    plan = report(p, body)["availability"]
    command = {**body, **plan["assignment"], "feature": FEATURE, "action": "assign"}
    assert command["assigned"] == body["assigned"]
    preview = call(p, command)
    assert preview["plan_id"] == plan["plan_id"]
    (p[0] / "app.py").write_text(SOURCE + "\n")
    call(p, command, preview["digest"], deny=True)


@pytest.mark.parametrize("reason", ["stale", "dependent", "wrong-mode", "unready", "reviewer"])
def test_reject_invalid_selections(tmp_path, reason):
    p, body = select(tmp_path)
    before = call(p)
    if reason == "stale":
        body["threads"][0]["turn"] = NEXT
    if reason == "dependent":
        tasks = p[0] / FEATURE / "tasks.md"
        tasks.write_text(tasks.read_text().replace("Fix other", "After T001 fix other"))
    if reason == "wrong-mode":
        body["mode"] = "guided"
    if reason == "unready":
        body["code"]["T007"] = body["code"].pop("T002")
    if reason == "reviewer":
        body["assigned"] = {"T002": "quality-reviewer"}
    run(p, *ARGS, "--availability", body=body, deny=True)
    assert call(p) == before


def test_scoped_preview_to_separate_checks_reviews_and_patch(tmp_path, monkeypatch):
    import os

    from test_balanced import APPROVE, LATER, result, runner
    from test_chat_cycle import cycle, deliver
    from test_grouped_proposals import proposals

    p, body = select(tmp_path)
    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        checks = runner(monkeypatch, "passed", "passed", "passed")
    ready = report(p, body)["availability"]
    command = {**body, **ready["assignment"], "feature": FEATURE, "action": "assign"}
    preview = call(p, command)
    reservation = call(p, command, preview["digest"])
    (op,) = reservation["calls"]
    assert result(p, op, proposals())["state"] == "proposed"
    reviewed = set()
    for turn in (NEXT, LATER):
        review = deliver(p, reservation["group"], cycle(p))
        assert review["args"]["threadId"] == REVIEW
        reviewed.add(review["task"])
        result(p, review, APPROVE, turn)
    assert reviewed == proposals().keys() and cycle(p)["state"] == "patch"
    if not live:
        assert len(checks) == 3
    assert (p[0] / "app.py").read_text() == (p[0] / "other.py").read_text() == SOURCE


def test_single_capacity_preserves_only_first_author_slot(tmp_path, monkeypatch):
    from dataclasses import replace

    from alveo.orchestration import coordinator_planning

    p, body = select(tmp_path)
    original = coordinator_planning._policy

    def restrict(*args, **kwargs):
        policy = original(*args, **kwargs)
        return replace(policy, parallel=2)

    monkeypatch.setattr(coordinator_planning, "_policy", restrict)
    selected = report(p, body)["availability"]["assignment"]
    assert selected["assigned"] == {"T001": "backend"}
    assert not selected.get("group_author")


def test_joint_prompt_limits_narrow_to_two_edits(tmp_path):
    p, body = select(tmp_path, count=3)
    for name in ("app", "other", "third"):
        (p[0] / (name + ".py")).write_text(SOURCE + "# " + "x " * 3900 + "\n")
    plan = report(p, body)["availability"]
    command = {**body, **plan["assignment"], "feature": FEATURE, "action": "assign"}
    assert command["assigned"] == {"T001": "backend", "T002": "backend"}
    preview = call(p, command)
    assert preview["plan_id"] == plan["plan_id"]
    assert len(preview["calls"]) == 1
    assert not call(p)["pending"]
