"""Private Office goal previews, using only synthetic workspaces."""

from copy import deepcopy

import pytest

from alveo.bootstrap.professions import Record, key, proposal
from alveo.orchestration.goal_plan import plan_goal, validate_plan


def software() -> Record:
    # project_state has no universal roles list and excludes the coordinator from skills.
    roles = ["coordinator", "architect", "backend", "qa"]
    return dict(
        id="office-sample",
        revision=1,
        domain="software",
        projects=[dict(id="software", department="software", status="open")],
        employees=[dict(id=f"person-{role}", role=role, department="software") for role in roles],
        skills={role: {} for role in roles[1:]},
        tasks=[],
    )


def test_draft_for_bound_software_team_is_pure_and_branched() -> None:
    state = software()
    before = deepcopy(state)
    title = "Add a search endpoint"
    tasks = plan_goal(state, title)
    assert tasks == plan_goal(state, title)
    assert state == before
    assert [t["role"] for t in tasks] == ["architect", "backend", "qa"]
    assert [t["wave"] for t in tasks] == [1, 1, 2]
    first, second, check = tasks
    assert first["needs"] == second["needs"] == []
    assert check["needs"] == [first["id"], second["id"]]
    assert len({key(t["id"]) for t in tasks}) == len(tasks)
    assert all(t["status"] == "open" and t["due"] == "" for t in tasks)
    assert all(title in t["title"] and t["project"] == "software" for t in tasks)
    assert "contract" in second["criterion"].lower()
    assert len({t["criterion"] for t in tasks}) == len(tasks)


def test_marketplace_drafts_verify_facts_before_copy_and_design() -> None:
    state = proposal("shop", dict(domain="marketplace", idea="Product listing"))
    plan = plan_goal(state, "Prepare a travel mug listing", "2030-07-14")
    tasks = {t["role"]: t for t in plan}
    assert all(t["due"] == "2030-07-14" and t["project"] == "catalogue" for t in plan)
    assert all(
        tasks["product-analyst"]["id"] in tasks[role]["needs"]
        for role in ("copywriter", "designer")
    )
    assert set(tasks["editor"]["needs"]) == {tasks[r]["id"] for r in ("copywriter", "designer")}
    assert "SKU" in tasks["product-analyst"]["criterion"]


def test_travel_website_is_scoped_to_goals_that_need_it() -> None:
    state = proposal("trips", dict(domain="travel", idea="Travel agency with website"))
    quote = plan_goal(state, "Prepare a quote for a June trip")
    assert all(t["project"] != "website" and t["role"] != "coordinator" for t in quote)
    web = plan_goal(state, "Draft a website offer for June trips")
    assert any(t["role"] == "developer" and t["project"] == "website" for t in web)
    assert any(t["role"] == "travel-agent" and t["project"] == "sales" for t in web)


def test_video_dependencies_and_available_people() -> None:
    state = proposal("studio", dict(domain="video", idea="Video production"))
    state["tasks"].append(dict(id="busy", role="designer", status="active"))
    del state["skills"]["producer"]
    tasks = {t["role"]: t for t in plan_goal(state, "Prepare a short teaser")}
    assert "producer" not in tasks and "designer" not in tasks
    assert tasks["sound-designer"]["project"] == "audio"
    assert tasks["sound-designer"]["needs"] == [tasks["video-editor"]["id"]]
    assert tasks["animator"]["needs"] == tasks["sound-designer"]["needs"]
    assert set(tasks["reviewer"]["needs"]) == {
        tasks[r]["id"] for r in ("animator", "sound-designer")
    }


def test_no_implicit_coordinator_or_ambiguous_employee() -> None:
    state = software()
    state["employees"].append(dict(state["employees"][1], id="replacement"))
    with pytest.raises(ValueError):
        plan_goal(state, "Draft an overview")
    state = software()
    state["projects"][0]["status"] = "closed"
    with pytest.raises(ValueError):
        plan_goal(state, "Draft an overview")
    state = proposal("single", dict(domain="custom", idea="Overview", roles=["coordinator"]))
    with pytest.raises(ValueError):
        plan_goal(state, "Draft an overview")


@pytest.mark.parametrize("title", ["", "x" * 601, "one\ntwo", "credentials: hidden"])
def test_short_screened_goal(title: str) -> None:
    with pytest.raises(ValueError):
        plan_goal(software(), title)


@pytest.mark.parametrize("due", ["2029-02-29", "20300102", " 2030-01-02", "2030-01-02T10:00", None])
def test_deadline_is_optional_or_canonical_calendar_date(due: str) -> None:
    with pytest.raises(ValueError):
        plan_goal(software(), "Make a proposal", due)


@pytest.mark.parametrize(
    "change",
    [
        dict(needs=["foreign"]),
        dict(wave=True),
        dict(wave=3),
        dict(criterion=" "),
        dict(criterion="Another valid line"),
        dict(project="other"),
        dict(status="done"),
        dict(role="coordinator"),
        dict(due="2030-01-01"),
        dict(id="old"),
        dict(native=True),
    ],
)
def test_invalid_or_edited_draft_is_rejected(change: Record) -> None:
    state = software()
    tasks = plan_goal(state, "Plan search", "2032-02-29")
    validate_plan(state, tasks)
    tasks[0].update(change)
    with pytest.raises(ValueError):
        validate_plan(state, tasks)


def test_reject_cyclic_incomplete_reordered_or_duplicate_plans() -> None:
    state = software()
    a, b, c = plan_goal(state, "Plan search")
    for plan in (
        [],
        [a, b],
        [a, b, a, c],
        [a, c, b],
        [dict(a, needs=[c["id"]]), b, c],
        [a, b, dict(c, needs=[c["id"]])],
        [a, b, dict(c, needs=[a["id"], a["id"]])],
        [a, b, dict(c, needs=[b["id"]])],
    ):
        with pytest.raises(ValueError):
            validate_plan(state, plan)


def test_reject_replay_foreign_or_rebound_plan() -> None:
    state = software()
    tasks = plan_goal(state, "Plan search")
    rebound = deepcopy(state)
    rebound["employees"][1]["id"] = "new-person"
    for other in (dict(state, id="foreign"), dict(state, revision=2), rebound):
        assert plan_goal(other, "Plan search")[0]["id"] != tasks[0]["id"]
        with pytest.raises(ValueError):
            validate_plan(other, tasks)
    state["tasks"].append(tasks[0])
    with pytest.raises(ValueError):
        plan_goal(state, "Plan search")


def test_custom_role_uses_project_criteria_and_respects_assignment() -> None:
    state = proposal("single", dict(domain="custom", idea="Overview"))
    criterion = "List dated sources by category."
    state["skills"]["specialist"] = {"criteria": criterion}
    state["employees"][-1]["assignable"] = False
    (draft,) = plan_goal(state, "Prepare a report")
    assert draft["role"] == "specialist"
    assert draft["criterion"] == criterion


def test_reject_ambiguous_department_and_invalid_revision() -> None:
    state = software()
    with pytest.raises(ValueError):
        plan_goal(dict(state, revision=True), "Prepare a report")
    state["projects"].append(dict(state["projects"][0]))
    with pytest.raises(ValueError):
        plan_goal(state, "Prepare a report")
