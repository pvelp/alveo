"""Approved local team composition and selective dependencies on fictional work."""

from pathlib import Path

import pytest

from alveo.bootstrap.company import company_plan, summary
from alveo.bootstrap.portfolio import build_portfolio
from alveo.bootstrap.professions import Record, digest, key
from alveo.bootstrap.role_library import playbook
from alveo.bootstrap.universal import _work
from alveo.orchestration.employee_profile import assignment
from alveo.orchestration.office_handoff import outgoing
from alveo.orchestration.office_plans import blocked, operate
from alveo.orchestration.office_stage import stage_plan

AGENCY = "Run a fictional travel agency with a website and social channels"
APP = "Build a fictional wedding planning app"


def test_preview_preserves_ordinary_startup_and_honors_explicit_scope(tmp_path: Path) -> None:
    plain = company_plan(tmp_path, "one", dict(idea=AGENCY))
    assert "marketing" in plain["departments"]
    assert plain["workflow_rules"] and all(t["id"].startswith("goal-") for t in plain["tasks"])

    teams = ["social", "website", "sales"]
    request = dict(idea=AGENCY, teams=teams)
    state = company_plan(tmp_path, "one", request)
    assert state["departments"] == ["management", *teams]
    assert company_plan(tmp_path, "one", request) == state
    preview = summary(state)
    assert preview["leads"] == state["leads"]
    assert all(t["deliverable"] and t["criterion"] and "needs" in t for t in preview["work"])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "teams",
    [[], "sales", None, ["sales", "sales"], ["video", "unknown"], [" social"], [{}], ["lead"]],
)
def test_invalid_selections_cannot_silently_change_the_team(tmp_path: Path, teams: object) -> None:
    with pytest.raises(ValueError):
        company_plan(tmp_path, "one", dict(idea=AGENCY, teams=teams))


@pytest.mark.parametrize(
    "idea,teams,domain",
    [
        (AGENCY, ["sales", "website", "social"], "travel"),
        (APP, ["product", "marketing", "sales", "social", "video"], "custom"),
        (APP, ["website", "sales", "marketing", "social", "video", "product"], "custom"),
        (AGENCY, ["social"], "travel"),
        ("Create a video about a fictional store", ["video"], "custom"),
    ],
)
def test_professional_guides_and_local_bindings(idea: str, teams: list[str], domain: str) -> None:
    state = build_portfolio("one", idea, teams)
    assert state["domain"] == domain
    assert [p["id"] for p in state["projects"]] == ["management", *teams]
    staff = {p["role"]: p for p in state["employees"]}
    assert len(staff) == len(state["employees"]) == len({p["id"] for p in staff.values()})
    assert list(staff) == state["roles"] and staff["coordinator"]["department"] == "management"
    assert set(state["leads"]) == set(state["departments"])
    for department, lead in state["leads"].items():
        assert staff[lead]["department"] == department
    for role in staff:
        book = playbook(role)
        skill = state["skills"][role]
        assert skill["sha256"] == digest(book) and not skill["grants"]
        assert skill["procedure"] == book["procedure"]
        assert skill["criteria"] == " ".join(book["criteria"])
    tasks = state["tasks"]
    assert {t["role"] for t in tasks} == staff.keys() - {"coordinator"}
    assert {t["project"] for t in tasks} == set(teams)
    ids = {key(t["id"]) for t in tasks}
    assert len(ids) == len(tasks)
    assert not state["starter_rules"] and not state.get("stages") and not state.get("chat_bindings")
    assert not state.get("progress") and not state.get("drafts")
    for task in tasks:
        person = staff[task["role"]]
        assert task["project"] == person["department"]
        assert task["office_owner"] == person["id"]
        assert task["office_binding"] == assignment(state, person, task["project"])
        assert task["status"] == "open" and not task["id"].startswith("goal-")
        assert task["deliverable"] and task["criterion"] and idea in task["title"]
        assert set(task["needs"]) <= ids - {task["id"]}
        assert blocked(state, task) == bool(task["needs"])
        assert not {"wave", "stage", "reference", "grant", "code"}.intersection(task)
    with pytest.raises(ValueError, match="planned goal"):
        stage_plan(state, tasks[0]["id"])


def _start(root: Path, state: Record, task: Record) -> None:
    req = dict(action="task", task=task["id"], role=task["role"], command="start")
    _work(root, state, req, {state["id"]: state})


def _accept(state: Record, task: Record) -> None:
    row = dict(
        name=task["role"],
        workspace=state["id"],
        task=task["id"],
        role=task["role"],
        employee=task["office_owner"],
        status="completed",
        answer="PRIVATE FICTIONAL TERMS",
    )
    state.setdefault("drafts", {})[task["id"]] = row
    operate(state, dict(action="office-plan", command="accept", task=task["id"], seen=digest(row)))


def test_offer_gates_claims_without_copying_its_contents(tmp_path: Path) -> None:
    state = build_portfolio("one", AGENCY, ["sales", "website", "social"])
    tasks = {t["role"]: t for t in state["tasks"]}
    offer = tasks["travel-agent"]
    for role in ("travel-agent", "frontend", "designer"):
        _start(tmp_path, state, tasks[role])
    copy = tasks["copywriter"]
    assert copy["needs"] == tasks["technical-writer"]["needs"] == [offer["id"]]
    with pytest.raises(ValueError, match="prerequisites"):
        _start(tmp_path, state, copy)
    _accept(state, offer)
    assert not blocked(state, copy)
    _start(tmp_path, state, copy)
    assert outgoing(state, copy) == copy["title"] and "PRIVATE" not in copy["title"]
    assert "reference" not in copy
    packet = _work(tmp_path, state, dict(action="handoff", task=copy["id"]), {})
    assert not packet["sent"] and not packet["grants"] and "PRIVATE" not in str(packet)
    assert copy["deliverable"] in packet["brief"]["outcome"]
    state["drafts"][offer["id"]]["answer"] = "Changed after review"
    assert blocked(state, copy)


def test_product_and_campaign_can_start_together_and_both_gate_claims(tmp_path: Path) -> None:
    state = build_portfolio("one", APP, ["product", "marketing", "sales", "social", "video"])
    tasks = {t["role"]: t for t in state["tasks"]}
    product, campaign, post = tasks["architect"], tasks["strategist"], tasks["copywriter"]
    assert "brief" in product["deliverable"].lower() and "test" in tasks["qa"]["criterion"].lower()
    assert set(post["needs"]) == {product["id"], campaign["id"]}
    for task in (product, campaign, tasks["producer"]):
        _start(tmp_path, state, task)
    _accept(state, product)
    assert blocked(state, post)
    _accept(state, campaign)
    assert not blocked(state, post)
    assert "PRIVATE" not in outgoing(state, post)
    assert blocked(state, tasks["video-editor"])
    _accept(state, tasks["producer"])
    assert not blocked(state, tasks["video-editor"])


def test_connect_only_unchanged_starters(tmp_path: Path) -> None:
    state = build_portfolio("one", AGENCY, ["sales"])
    original, changed = state["tasks"]
    state["chat_bindings"] = {
        t["role"]: dict(thread=f"chat-{t['role']}", employee=t["office_owner"])
        for t in state["tasks"]
    }
    changed["criterion"] = "Changed privately"
    assert blocked(state, original)
    req = dict(action="office-plan", command="connect-starters")
    operate(state, req, root=tmp_path)
    assert not blocked(state, original) and blocked(state, changed)
    assert list(state["company_starters"]) == [changed["id"]]
    with pytest.raises(ValueError, match="untouched"):
        operate(state, req, root=tmp_path)


def test_custom_sales_offer_is_used_when_no_product_team_is_selected() -> None:
    state = build_portfolio("one", "Fictional studio", ["social", "sales", "website", "video"])
    tasks = {t["role"]: t for t in state["tasks"]}
    for role in ("copywriter", "technical-writer", "video-editor"):
        assert tasks["analyst"]["id"] in tasks[role]["needs"]
    assert not blocked(state, tasks["analyst"])


def test_closed_department_preserves_links(tmp_path):
    from alveo.orchestration.business_twin import twin

    s = build_portfolio("local", APP, ["sales"])
    _work(tmp_path, s, dict(action="close", id="management"), {"local": s})
    assert not twin(s)["coverage"]["issues"]


def test_withdrawn_handoff_cannot_start(tmp_path):
    from alveo.orchestration.office_handoff import handoff

    s = build_portfolio("local", APP, ["sales", "social"])
    tasks = {t["role"]: t for t in s["tasks"]}
    source, target = tasks["analyst"], tasks["copywriter"]
    _start(tmp_path, s, source)
    _accept(s, source)
    handoff(s, target["id"], source["id"], attach=True)
    assert not blocked(s, target)
    del s["skills"]["analyst"]
    assert blocked(s, target)
    with pytest.raises(ValueError):
        _start(tmp_path, s, target)


def test_closed_goal_preserves_evidence_without_stopping_other_teams(tmp_path):
    from test_missions import MISSION, SAMPLE

    from alveo.orchestration.company_intelligence import brief
    from alveo.orchestration.missions import mission_action, mission_view

    s = build_portfolio("local", APP, ["sales", "social"])
    for t in s["tasks"]:
        if t["project"] == "sales":
            _start(tmp_path, s, t)
            _accept(s, t)
    for project, role, value in [("sales", "analyst", "5"), ("social", "copywriter", "3")]:
        mission_action(
            s, dict(MISSION, project=project, role=role, id=project, baseline="0", target="5")
        )
        mission_action(s, dict(SAMPLE, id=project, sample=project, value=value))
    assert brief(s)["selected"] == ["social"]
    _work(tmp_path, s, dict(action="close", id="sales"), {"local": s})
    assert not brief(s)["stop"] and brief(s)["selected"] == ["social"]
    row = next(r for r in mission_view(s) if r["id"] == "sales")
    assert row["status"] == "archived" and row["progress"] == 100
    assert not row["can_measure"] and not row["can_experiment"]
    with pytest.raises(ValueError):
        mission_action(s, dict(SAMPLE, id="sales", sample="extra"))
    s["missions"]["sales"]["binding"] = "stale"
    assert brief(s)["stop"]


def test_closed_fact_follow_up_remains_read_only_and_scoped(tmp_path, monkeypatch):
    from datetime import date

    from test_missions import MISSION, SAMPLE

    from alveo.knowledge import project_brain as brain
    from alveo.orchestration.company_intelligence import brief
    from alveo.orchestration.missions import mission_action

    s = build_portfolio("local", APP, ["sales", "social"])
    brain.brain_action(
        s,
        dict(
            command="fact",
            project="sales",
            id="terms",
            version="0",
            title="Offer",
            source="Owner",
            expires="2099-12-31",
        ),
    )
    work = dict(command="fact-work", project="sales", id="terms", version="1", role="analyst")
    task = brain.brain_action(s, work)["task"]
    for t in s["tasks"]:
        if t["project"] == "sales":
            _start(tmp_path, s, t)
            _accept(s, t)
    mission_action(
        s, dict(MISSION, project="social", role="copywriter", id="social", baseline="0", target="5")
    )
    mission_action(s, dict(SAMPLE, id="social", sample="social", value="3"))
    assert brief(s)["selected"] == ["social"]
    _work(tmp_path, s, dict(action="close", id="sales"), {"local": s})
    assert not brief(s)["stop"] and brief(s)["selected"] == ["social"]
    with pytest.raises(ValueError):
        brain.brain_action(s, work)
    follow = next(t for t in s["tasks"] if t["id"] == task)
    original = next(t for t in s["tasks"] if t["project"] == "sales" and t != follow)
    for t in (follow, original):
        t["status"] = "open"
        assert not brain.current_fact(s, follow)
        t["status"] = "done"
    assert brain.current_fact(s, follow)
    monkeypatch.setattr(brain, "_today", lambda: date(2100, 1, 1))
    assert not brain.current_fact(s, follow)
