"""Staffing recommendations from disposable business snapshots."""

import json
from copy import deepcopy

import pytest

from alveo.bootstrap.professions import Record, digest, proposal
from alveo.bootstrap.role_library import playbook
from alveo.bootstrap.team_advice import _canonical, staff
from alveo.bootstrap.workforce import workforce


def _roles(rows: list[Record]) -> set[str]:
    return {row["role"] for row in rows}


@pytest.mark.parametrize(
    ("domain", "optional"),
    [("travel", "travel-analyst"), ("marketplace", "seo"), ("video", "director")],
)
def test_catalogue_options_are_distinct_from_preset_vacancies(domain: str, optional: str) -> None:
    state = proposal("demo", dict(idea="Local project", domain=domain, size=1))
    for skill in state["skills"].values():
        skill["availability"] = "unverified"
    before = deepcopy(state)
    result = workforce(state)
    vacancies = {_canonical(role) for role in state["unfilled"]}
    assert _roles(result["gaps"]) == vacancies
    assert _roles(result["reuse"]) == set(state["roles"])
    assert _roles(result["suggestions"]) == vacancies | {optional}
    for row in result["suggestions"]:
        role = row["role"]
        assert ("optional" in row["reason"].lower()) == (role == optional)
        assert row["procedure"] == playbook(role)["procedure"]
        assert row["tools"] == playbook(role)["tools"]
        if role in {"editor", "coordinator"}:
            assert not row["addable"] and "brief" not in row
            assert "unavailable" in row["reason"].lower()
            continue
        assert row["addable"] and "permission" in row["reason"]
        candidate = deepcopy(state)
        staff(candidate, row["brief"])
        assert len(candidate["employees"]) == len(state["employees"]) + 1
        actual = candidate["roles"][-1]
        assert _canonical(actual) == role
        assert candidate["skills"][actual]["grants"] == []
        assert role not in _roles(workforce(candidate)["suggestions"])
        saved = deepcopy(candidate)
        with pytest.raises(ValueError):
            staff(candidate, row["brief"])
        assert candidate == saved
    assert workforce(state) == result and state == before


def test_aliases_and_capability_gaps_keep_private_payloads_local(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = proposal("private-id", dict(idea="Video production", name="private-name"))
    state["employees"][0]["name"] = "private-person"
    state["tasks"][0]["title"] = "private-task"
    state["skills"]["animator"]["availability"] = "missing"
    state["skills"]["designer"]["procedure"] = "private-method"
    del state["skills"]["sound-designer"]
    state["chat_bindings"] = {
        "reviewer": dict(thread="private-chat", employee=state["employees"][4]["id"])
    }
    before = deepcopy(state)
    monkeypatch.setattr("shutil.which", lambda _: pytest.fail("unexpected tool probe"))
    result = workforce(state)
    assert "private-" not in json.dumps(result)
    assert "quality-reviewer" in _roles(result["reuse"])
    assert _roles(result["suggestions"]) == {"director"}
    gaps = {row["role"]: row["reason"].lower() for row in result["gaps"]}
    assert "missing" in gaps["motion-designer"] and "remotion" in gaps["motion-designer"]
    assert "procedure" in gaps["sound-designer"] and "procedure" in gaps["designer"]
    assert not _roles(result["reuse"]) & {"sound-designer", "designer"}
    assert state == before


def test_alias_already_staffed_keeps_existing_person_and_stale_chat_unbound() -> None:
    state = proposal("demo", dict(idea="Video production"))
    state["unfilled"].append("motion-designer")
    state["chat_bindings"] = {"animator": dict(employee="previous", thread="private-thread")}
    result = workforce(state)
    (row,) = [row for row in result["reuse"] if row["role"] == "motion-designer"]
    assert "Chat unbound" in row["reason"]
    assert "motion-designer" not in _roles(result["suggestions"])
    assert "private-thread" not in json.dumps(result)


@pytest.mark.parametrize("conflict", ["alias", "id", "empty", "project", "unfilled"])
def test_ambiguous_staging_is_unavailable(conflict: str) -> None:
    state = proposal("demo", dict(idea="Video production"))
    if conflict == "alias":
        state["employees"].append(dict(state["employees"][3], role="motion-designer", id="two"))
    elif conflict == "id":
        state["employees"][1]["id"] = state["employees"][0]["id"]
    elif conflict == "empty":
        state["employees"][1]["id"] = None
    elif conflict == "project":
        state["projects"].append(state["projects"][0])
    else:
        state["unfilled"] = ["sales", "sales-manager"]
    result = workforce(state)
    assert result["gaps"] and "ambiguous" in result["gaps"][0]["reason"].lower()
    assert not result["reuse"] and not result["suggestions"]


def test_busy_closed_unassignable_and_unsupported_roles_are_not_promised() -> None:
    state = proposal("demo", dict(idea="Video production", size=2))
    state["tasks"][0]["status"] = "active"
    state["employees"][1]["assignable"] = False
    state["projects"][1]["status"] = "closed"
    state["unfilled"].append("private-role")
    state["chat_bindings"] = {"motion-designer": dict(thread="private-thread")}
    state["employees"][0]["id"] = "person-" + digest([state["id"], "director"])[:16]
    result = workforce(state)
    assert not result["reuse"]
    assert {"producer", "video-editor", "unknown"} <= _roles(result["gaps"])
    assert "private-" not in json.dumps(result)
    for row in result["suggestions"]:
        if row["role"] in {"director", "motion-designer", "sound-designer"}:
            assert not row["addable"] and "brief" not in row
