"""Small fictional Office snapshots for the read-only company graph."""

import json
from copy import deepcopy

import pytest

from alveo.bootstrap.professions import Record, digest, proposal
from alveo.knowledge.project_brain import brain_action, brain_view
from alveo.orchestration.business_twin import twin
from alveo.orchestration.missions import mission_action
from alveo.orchestration.office_plans import bind_task


def _studio() -> Record:
    state = proposal("studio", dict(idea="Private brief", domain="video"))
    state["employees"][0]["name"] = "Private name"
    state["tasks"] = [
        dict(id="production", role="producer", project="production", status="active"),
        dict(id="mix", role="sound-designer", project="audio", status="open", needs=["production"]),
        dict(id="check", role="producer", project="production", status="waiting", needs=["mix"]),
        dict(id="past", role="producer", project="production", status="done"),
    ]
    for task in state["tasks"]:
        task.update(title="Private instructions")
    return state


def _graph(state: Record) -> Record:
    before = deepcopy(state)
    view = twin(state)
    assert state == before
    assert "Private" not in json.dumps(view)
    ids = {n["id"] for n in view["nodes"]}
    assert len(ids) == len(view["nodes"])
    for edge in view["edges"]:
        assert edge["source"] in ids and edge["target"] in ids
    for row in view["impacts"]:
        assert row["id"] in ids and set(row["downstream"]) <= ids - {row["id"]}
        assert row["count"] == len(set(row["downstream"]))
    return view


def _downstream(view: Record, source: str) -> set[str]:
    return {tid for i in view["impacts"] if i["id"] == source for tid in i["downstream"]}


def _fact(state: Record, project: str = "production", **fields: str) -> None:
    req = dict(
        command="fact",
        project=project,
        id="production",
        title="Private fact",
        source="Private source",
        expires="2099-12-31",
        version="0",
    )
    brain_action(state, dict(req, **fields))


def test_typed_graph_and_real_role_load_across_departments() -> None:
    state = _studio()
    view = _graph(state)
    assert view["coverage"]["complete"]
    nodes = {n["id"]: n for n in view["nodes"]}
    assert nodes["project:production"]["kind"] == "project"
    assert nodes["task:production"]["kind"] == "task"
    workers = {n["role"]: n for n in view["nodes"] if n["kind"] == "employee"}
    assert workers["producer"]["load"] == 2
    assert workers["sound-designer"]["load"] == 1
    assert workers["animator"]["load"] == 0
    assert _downstream(view, "task:production") == {"task:mix", "task:check"}
    assert _downstream(view, "task:mix") == {"task:check"}
    assert _downstream(view, workers["producer"]["id"]) == {
        "task:production",
        "task:mix",
        "task:check",
    }


def test_cycle_and_missing_prerequisites_are_explicit_and_never_dangle() -> None:
    state = _studio()
    state["tasks"][0]["needs"] = ["check", "missing", "check"]
    view = _graph(state)
    assert not view["coverage"]["complete"]
    assert "missing" in str(view["coverage"]["issues"]).lower()
    assert {row["id"] for row in view["impacts"] if row["cycle"]} == {
        "task:production",
        "task:mix",
        "task:check",
    }
    assert _downstream(view, "task:check") == {"task:production", "task:mix"}


@pytest.mark.parametrize("collection", ["projects", "employees", "tasks"])
def test_ambiguous_identity_cannot_supply_a_link(collection: str) -> None:
    state = _studio()
    state[collection].append(dict(state[collection][0]))
    view = _graph(state)
    assert not view["coverage"]["complete"]
    assert not _downstream(view, "task:production") or collection == "employees"
    if collection == "employees":
        assert not any(
            n.get("role") == "producer" for n in view["nodes"] if n["kind"] == "employee"
        )


def test_foreign_rows_invalid_identifiers_and_changed_bindings_are_not_attributed() -> None:
    state = _studio()
    bind_task(state, state["tasks"][0])
    state["chat_bindings"] = {"producer": dict(thread="Private chat")}
    state["tasks"].append(dict(state["tasks"][0], id="outside", workspace="foreign"))
    state["tasks"].append(dict(state["tasks"][0], id="<malicious>"))
    view = _graph(state)
    assert not view["coverage"]["complete"]
    assert "outside" not in str(view) and "malicious" not in str(view)
    assert next(n["load"] for n in view["nodes"] if n.get("role") == "producer") == 1


def test_facts_are_project_scoped_even_when_ids_match_and_versions_change() -> None:
    state = _studio()
    _fact(state)
    _fact(state, "audio")
    state["tasks"][1]["title"] = "Private [fact:production]"
    task = brain_action(
        state,
        dict(
            command="fact-work", project="production", id="production", version="1", role="producer"
        ),
    )["task"]
    view = _graph(state)
    assert view["coverage"]["complete"]
    assert _downstream(view, "fact:production:production") == {f"task:{task}"}
    assert _downstream(view, "fact:audio:production") == {"task:mix", "task:check"}
    _fact(state, version="1")
    view = _graph(state)
    assert not view["coverage"]["complete"]
    assert not _downstream(view, "fact:production:production")
    state["facts"]["audio"]["production"][0]["workspace"] = "foreign"
    assert "fact:audio:production" not in str(_graph(state))


def test_changed_draft_invalidates_task_sourced_fact() -> None:
    state = _studio()
    task = state["tasks"][-1]
    bind_task(state, task)
    receipt = dict(
        workspace="studio",
        employee=task["office_owner"],
        role="producer",
        task="past",
        status="completed",
        text=task["title"],
        answer="Private reply",
    )
    state["drafts"] = {"past": receipt}
    task["draft_accepted"] = digest(receipt)
    _fact(state, source=brain_view(state)["suggestions"][0]["source"])
    state["tasks"][0]["title"] = "Private [fact:production]"
    view = _graph(state)
    assert view["coverage"]["complete"]
    assert "task:production" in _downstream(view, "task:past")
    receipt["answer"] = "Private edited reply"
    view = _graph(state)
    assert not view["coverage"]["complete"]
    assert "fact:production:production" not in str(view)
    assert not _downstream(view, "task:past")


def test_mission_links_only_current_local_experiments() -> None:
    state = _studio()
    mission_action(
        state,
        dict(
            command="mission",
            id="production",
            role="producer",
            project="production",
            title="Private metric",
            baseline="5",
            target="9",
            hypothesis="Private reasoning",
            deadline="2099-12-31",
        ),
    )
    mission_action(
        state,
        dict(
            command="measure",
            id="production",
            source="Private log",
            sample="report",
            value="6",
            minutes="",
        ),
    )
    trial = mission_action(state, dict(command="experiment", id="production"))["task"]
    view = _graph(state)
    assert view["coverage"]["complete"] and trial not in str(view)
    assert len(_downstream(view, "mission:production")) == 1
    state["missions"]["production"]["samples"][0]["value"] = 7
    view = _graph(state)
    assert not view["coverage"]["complete"]
    assert not _downstream(view, "mission:production")
    state["missions"]["production"]["workspace"] = "foreign"
    assert "mission:production" not in str(_graph(state))


def test_large_graph_is_bounded_and_reports_incomplete_coverage() -> None:
    state = _studio()
    state["tasks"] = [dict(state["tasks"][0], id=f"task-{i}") for i in range(5000)]
    view = _graph(state)
    assert len(view["nodes"]) <= 256
    assert not view["coverage"]["complete"] and view["coverage"]["issues"]


def test_malformed_prerequisites_cannot_create_links_from_individual_letters() -> None:
    state = _studio()
    state["tasks"][0]["id"] = "p"
    state["tasks"][1]["needs"] = "production"
    view = _graph(state)
    assert not _downstream(view, "task:p")
    assert not view["coverage"]["complete"]


def test_foreign_accepted_receipt_cannot_supply_a_dependency() -> None:
    state = _studio()
    task = state["tasks"][-1]
    bind_task(state, task)
    receipt = dict(
        workspace="another",
        employee=task["office_owner"],
        role="producer",
        task="past",
        status="completed",
        text=task["title"],
        answer="Private reply",
    )
    state["drafts"] = {"past": receipt}
    task["draft_accepted"] = digest(receipt)
    state["tasks"][0]["needs"] = ["past"]
    view = _graph(state)
    assert not _downstream(view, "task:past")
    assert not view["coverage"]["complete"]


def test_bad_fact_history_does_not_hide_unrelated_work() -> None:
    state = _studio()
    _fact(state)
    brain_action(
        state,
        dict(
            command="fact-work", project="production", id="production", version="1", role="producer"
        ),
    )
    state["facts"]["production"]["production"][0]["workspace"] = "other"
    view = _graph(state)
    assert "fact:production:production" not in str(view)
    assert not view["coverage"]["complete"]
    assert _downstream(view, "task:mix") == {"task:check"}


def test_starter_work_is_distinguishable_without_private_titles_or_long_tokens() -> None:
    from alveo.orchestration.goal_plan import plan_goal

    state = _studio()
    state["tasks"] = []
    state["tasks"] = plan_goal(state, "Private company brief")
    for task in state["tasks"]:
        bind_task(state, task)
    view = _graph(state)
    assert view["coverage"]["complete"]
    labels = [node["label"] for node in view["nodes"] if node["kind"] == "task"]
    assert len(set(labels)) == len(state["tasks"])
    assert all(len(label) < 30 for label in labels)
    assert any("producer" in label for label in labels)
