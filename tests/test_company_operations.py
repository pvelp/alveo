"""One reviewed company startup, and scoped local meeting assignments."""

from copy import deepcopy

import pytest
from test_office_operations import commit, preview, read, start
from test_universal_start import CASES, invoke

from alveo.orchestration.live_office import LiveOffice


@pytest.mark.parametrize(
    "idea,domain,department",
    CASES
    + [
        ("Launch a travel agency in Japan", "travel", "sales"),
        ("Set up a marketplace store", "marketplace", "catalogue"),
        ("Start a video production studio", "video", "production"),
        ("Run a design consultancy", "custom", "operations"),
    ],
)
def test_one_phrase_creates_useful_local_work(tmp_path, monkeypatch, idea, domain, department):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "empty"
    root.mkdir()
    request = dict(work=dict(action="company", idea=idea))
    plan = invoke(root, request)
    assert plan["state"] == "preview" and list(tmp_path.iterdir()) == [root]
    summary = plan["result"]
    assert summary["domain"] == domain and department in summary["departments"]
    assert summary["indicator"] and summary["work"] and summary["people"]
    if domain != "custom":
        assert summary["rules"]
    assert not any(person["grants"] for person in summary["people"])
    invoke(root, {"work": dict(action="company", idea=idea + "!")}, plan["digest"], False)
    saved = invoke(root, request, plan["digest"])
    assert saved["state"] == "saved" and saved["result"] == summary
    invoke(root, request, plan["digest"], False)
    again = invoke(root, {"work": dict(action="company", idea="Different business")})
    assert again["state"] == "resume" and again["result"] == summary
    session = LiveOffice(root)
    state = read(session)
    assert not list(root.iterdir()) and state["revision"] == 1
    assert {t["id"] for t in state["tasks"]} == {t["id"] for t in summary["work"]}
    assert all(t["status"] == "open" and "draft" not in t for t in state["tasks"])
    assert not state["stages"]
    session.close()


def test_preserve_existing_work_and_privacy(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    before = deepcopy(read(page))
    result = invoke(root, dict(work=dict(action="company", idea="A video studio")))
    assert result["state"] == "resume" and result["result"]["domain"] == "travel"
    assert read(page) == before and "workspace" not in result
    page.close()


def test_meeting_exact_scope_and_no_grants(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    before = read(page)
    args = dict(id="sale", attendees="travel-agent,marketer", title="Review tour launch")
    for attendees in (
        "travel-agent",
        "marketer,marketer",
        "coordinator,marketer",
        "marketer,unknown",
    ):
        assert "error" in preview(page, "meeting", **(args | dict(attendees=attendees)))
    plan = preview(page, "meeting", **args)
    assert "travel-agent" in plan["title"] and "marketer" in plan["title"]
    assert read(page) == before
    commit(page, "meeting", **args)
    assert "error" in page(dict(op="confirm", digest=plan["digest"]))
    assert "error" in preview(page, "meeting", **args)
    new = read(page)["tasks"][len(before["tasks"]) :]
    assert len(new) == 2 and all(t["status"] == "open" and not t.get("draft") for t in new)
    assert {t["role"] for t in new} == {"travel-agent", "marketer"}
    page.close()


def test_room_parity_and_public_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    state = read(page)
    rooms = state["rooms"]
    assert set(rooms) == {"owner", "library", "training", "analytics", "work", "meeting"}
    for kind in rooms:
        request = dict(work=dict(action="company-view", room=kind))
        assert invoke(root, request) == page(dict(op="room", room=kind))
        invoke(root, request | {}, "0" * 64, False)
        assert "error" in page(dict(op="room", room=kind, path="read"))
    for bad in ("send", "office-codex", "stage", "due", "claim", "accept", "advance"):
        invoke(root, dict(work=dict(action="company-work", command=bad)), ok=False)
    assert read(page) == state
    page.close()


def test_shared_meeting_preview_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    other = start(tmp_path, "other")
    page = LiveOffice(root)
    args = dict(id="dates", title="Review tour dates", attendees="sales-manager,travel-agent")
    request = dict(work=dict(action="company-work", command="meeting", **args))
    plan = invoke(root, request)
    assert plan["digest"] == preview(page, "meeting", **args)["digest"]
    invoke(other, request, plan["digest"], False)
    invoke(root, request, plan["digest"])
    view = read(page)
    assert view["rooms"]["meeting"] == 1
    assert {r["role"] for r in page(dict(op="room", room="meeting"))["members"]} == {
        "travel-agent",
        "sales-manager",
    }
    assert "workspace" not in plan
    page.close()


def test_company_brief_never_overwrites_manual_task(tmp_path, monkeypatch):
    from test_office_operations import save

    monkeypatch.setenv("HOME", str(tmp_path))
    tmp_path = tmp_path / "local"
    tmp_path.mkdir()
    req = dict(work=dict(action="company", idea="Launch a travel agency"))
    invoke(tmp_path, req, invoke(tmp_path, req)["digest"])
    previous = save(
        tmp_path,
        action="assign",
        id="first",
        project="sales",
        role="travel-agent",
        title="Unrelated task",
    )
    state = save(tmp_path, action="brief", answers=dict(outcome="New outcome"))
    assert state["tasks"] == previous["tasks"]


def test_stale_fact_reaches_owner_and_blocks_handoff(tmp_path, monkeypatch):
    from alveo.bootstrap.universal import workspace

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    page = LiveOffice(root)
    fact = dict(
        project="sales",
        id="terms",
        version="0",
        title="No cancellation fees",
        source="Terms",
        expires="2099-12-01",
    )
    commit(page, "fact", **fact)
    tid = commit(page, "fact-work", id="terms", project="sales", role="travel-agent", version="1")
    commit(page, "start", task=tid)
    handoff = dict(action="handoff", task=tid)
    assert workspace(root, handoff)["result"]["sent"] is False
    commit(page, "fact", **(fact | dict(version="1", title="Check cancellation fee")))
    with pytest.raises(ValueError):
        workspace(root, handoff)
    owner = page(dict(op="room", room="owner"))
    assert any(i["task"] == tid and i["kind"] == "risk" for i in owner["issues"])
    work = page(dict(op="room", room="work"))
    assert any(t["id"] == tid and t["blocked"] for t in work["work"])
    assert any(p["role"] == "travel-agent" and p["attention"] for p in work["people"])
    page.close()


def test_experiment_without_mission_link_fails_closed():
    from test_missions import EXPERIMENT, MISSION, SAMPLE, mission_action, studio

    from alveo.orchestration.office_plans import blocked

    state = studio()
    for req in (MISSION, SAMPLE, EXPERIMENT):
        mission_action(state, req)
    task = state["tasks"][-1]
    assert not blocked(state, task)
    del task["mission"]
    assert blocked(state, task)


def test_idle_preview_expires_on_refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    page = LiveOffice(start(tmp_path))
    monkeypatch.setattr("alveo.orchestration.live_office.monotonic", lambda: 1)
    token = preview(
        page, "teach", id="test", role="travel-agent", example="Price: 40 USD; Expiry: Friday"
    )["digest"]
    assert token in page.plans
    monkeypatch.setattr("alveo.orchestration.live_office.monotonic", lambda: 122)
    read(page)
    assert token not in page.plans
    page.close()


def test_connect_starters_explicitly_after_binding(tmp_path, monkeypatch):
    from test_operations_bounds import bind

    from alveo.bootstrap.universal import workspace
    from alveo.orchestration.office_plans import blocked
    from alveo.orchestration.workflow_rules import rule_view

    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    root.mkdir()
    req = dict(work=dict(action="company", idea="Launch a travel agency"))
    saved = invoke(root, req, invoke(root, req)["digest"])
    person = next(
        row
        for row in workspace(root, dict(action="status"))["workspace"]["employees"]
        if row["role"] == "travel-agent"
    )
    before = bind(root, person["id"], person["role"], 1)
    assert rule_view(before)["rules"][0]["blocked"]
    task = next(t for t in before["tasks"] if t["role"] == person["role"])
    assert blocked(before, task)
    page = LiveOffice(root)
    review = preview(page, "connect-starters")
    assert "travel-agent" in review["title"] and task["title"] in review["title"]
    assert workspace(root, dict(action="status"))["workspace"] == before
    commit(page, "connect-starters")
    after = workspace(root, dict(action="status"))["workspace"]
    assert not blocked(after, next(t for t in after["tasks"] if t["id"] == task["id"]))
    assert [r["blocked"] for r in rule_view(after)["rules"]] == [False]
    assert len(after["tasks"]) == len(saved["result"]["work"]) and not after.get("drafts")
    assert "error" in preview(page, "connect-starters")
    bind(root, person["id"], person["role"], 2)
    assert "error" in preview(page, "connect-starters")
    page.close()


def test_room_counts_exclude_foreign_records():
    from test_missions import studio

    from alveo.ui.company_office import room

    s = studio()
    foreign = dict(id="secret", workspace="other")
    s.update(teaching={"secret": foreign}, missions={"secret": foreign})
    for name in ("training", "analytics"):
        assert room(s, name)["count"] == 0


def test_foreign_fact_never_contributes_to_library_count():
    from test_missions import studio

    from alveo.ui.company_office import map_office

    state = studio()
    state["facts"] = {
        "production": {"price": [dict(workspace="other", project="production", id="price")]}
    }
    assert map_office(state)["rooms"]["library"] == 0


def test_reject_ambiguous_meeting_staff():
    from test_missions import studio

    from alveo.bootstrap.company import meeting

    state = studio()
    state["employees"][1]["id"] = state["employees"][0]["id"]
    request = dict(id="event", title="Review terms", attendees="producer,video-editor")
    before = deepcopy(state)
    with pytest.raises(ValueError):
        meeting(state, request, set())
    assert state == before


def test_studio_hides_modified_starters(tmp_path):
    from alveo.bootstrap.company import company_plan
    from alveo.ui.company_office import room

    state = company_plan(tmp_path, "local", dict(idea="Travel agency"))
    task = state["tasks"][0]
    state["chat_bindings"] = {task["role"]: dict(employee=task["office_owner"], thread="demo")}
    assert room(state, "work")["starters"]
    task["title"] = "Different plan"
    assert not room(state, "work")["starters"]
