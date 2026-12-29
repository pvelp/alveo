"""Replay only attributed local evidence from fictional workspaces."""

import json
from copy import deepcopy

import pytest
from test_missions import EXPERIMENT, MISSION, SAMPLE, accept, studio

from alveo.bootstrap.professions import Record
from alveo.knowledge.project_brain import brain_action
from alveo.orchestration.company_replay import replay
from alveo.orchestration.missions import mission_action


def recorded() -> Record:
    state = studio()
    for version in ("0", "1"):
        brain_action(
            state,
            dict(
                command="fact",
                project="production",
                id="turnaround",
                title="Private rule " + version,
                source="Private decision",
                version=version,
                expires="2099-12-31",
            ),
        )
    for request in (MISSION, SAMPLE, EXPERIMENT):
        mission_action(state, request)
    accept(state)
    mission_action(state, dict(SAMPLE, sample="earlier-name", value="6", minutes=""))
    mission_action(state, EXPERIMENT)
    return state


def test_separate_journals_use_recorded_order_and_trial_sample_counts() -> None:
    state = recorded()
    before = deepcopy(state)
    result = replay(state)
    assert replay(state) == result and state == before
    assert not result["incomplete"]
    histories = {(row["kind"], row["project"], row["id"]): row for row in result["histories"]}
    fact = histories["fact", "production", "turnaround"]
    assert [(e["kind"], e["version"]) for e in fact["events"]] == [
        ("revision", 1),
        ("revision", 2),
    ]
    history = histories["mission", "production", "turnaround"]
    first, reviewed, second, pending = history["events"]
    assert [(e["order"], e["kind"]) for e in history["events"]] == [
        (1, "observation"),
        (2, "experiment"),
        (3, "observation"),
        (4, "experiment"),
    ]
    assert first["sample"] == "week-one" and first["value"] == 7
    assert first["verified"] is False
    assert reviewed["status"] == "accepted" and reviewed["sample"] == first["sample"]
    assert pending["status"] == "pending-review" and pending["sample"] == second["sample"]
    assert second["sample"] == "earlier-name" and second["minutes"] is None
    assert "unknown" in second["detail"]
    assert pending["date"] is None and "unknown" in pending["detail"]
    encoded = json.dumps(result, allow_nan=False)
    for private in (
        "Private",
        SAMPLE["source"],
        MISSION["title"],
        MISSION["hypothesis"],
        state["tasks"][-1]["id"],
        state["tasks"][-2]["draft_accepted"],
        state["drafts"][state["tasks"][-2]["id"]]["answer"],
    ):
        assert private not in encoded


def test_absent_observation_is_unknown_and_cannot_be_simulated() -> None:
    state = studio()
    assert replay(state)["histories"] == []
    mission_action(state, MISSION)
    result = replay(state)
    (history,) = result["histories"]
    assert history["events"] == [] and "unknown" in history["detail"]
    assert result["scenarios"] == []


@pytest.mark.parametrize(
    ("baseline", "target", "value", "toward", "away"),
    [("10", "4", "7", 5.5, 8.5), ("0.1", "0.3", "0.2", 0.25, 0.15), ("-2", "2", "0", 1, -1)],
)
def test_conditional_arithmetic_is_selectable_and_separate_from_observations(
    baseline: str, target: str, value: str, toward: float, away: float
) -> None:
    state = studio()
    mission_action(state, dict(MISSION, baseline=baseline, target=target))
    mission_action(state, dict(SAMPLE, value=value))
    before = deepcopy(state)
    result = replay(state)
    better, worse = result["scenarios"]
    assert better["id"] != worse["id"]
    for row in (better, worse):
        assert row["mission"] == "turnaround" and row["project"] == "production"
        assert row["latest"] == float(value) and row["progress"] == 50
        assert row["assumption"] and row["assumption"] in row["detail"]
    assert (better["simulated"], better["simulated_progress"]) == (toward, 75)
    assert (worse["simulated"], worse["simulated_progress"]) == (away, 25)
    assert "simulated" not in json.dumps(result["histories"])
    assert state == before


@pytest.mark.parametrize("reason", ["workspace", "chain", "project", "ambiguous", "unsafe"])
def test_failed_revision_checks_are_isolated_to_the_affected_history(reason: str) -> None:
    state = recorded()
    facts = state["facts"]["production"]
    first, last = facts["turnaround"]
    if reason == "workspace":
        last["workspace"] = "elsewhere"
    elif reason == "chain":
        first["title"] = "Changed"
    elif reason == "project":
        last["project"] = "audio"
    elif reason == "unsafe":
        facts["<unsafe>"] = facts.pop("turnaround")
    else:
        state["projects"].append(dict(state["projects"][0]))
    result = replay(state)
    assert result["incomplete"]
    assert [h["kind"] for h in result["histories"]] == (
        [] if reason == "ambiguous" else ["mission"]
    )


@pytest.mark.parametrize(
    "reason",
    ["workspace", "binding", "trial", "receipt", "duplicate", "unsafe", "foreign", "nan", "bool"],
)
def test_no_comparisons_from_compromised_mission_evidence(reason: str) -> None:
    state = recorded()
    mission = state["missions"]["turnaround"]
    sample = mission["samples"][-1]
    if reason == "workspace":
        mission["workspace"] = "elsewhere"
    elif reason == "binding":
        mission["binding"] = "changed"
    elif reason == "trial":
        mission["experiments"][-1]["count"] = 1
    elif reason == "receipt":
        state["drafts"][state["tasks"][-2]["id"]]["answer"] = "Changed"
    else:
        # Without a trial there is no experiment digest to detect a changed sample.
        mission["experiments"].pop()
        state["tasks"].pop()
        if reason == "duplicate":
            sample["sample"] = "week-one"
        elif reason == "unsafe":
            sample["sample"] = "<unsafe>"
        elif reason == "foreign":
            sample["workspace"] = "elsewhere"
        elif reason == "nan":
            sample["value"] = float("nan")
        else:
            sample["value"] = True
    result = replay(state)
    assert result["incomplete"]
    assert [h["kind"] for h in result["histories"]] == ["fact"]
    assert result["scenarios"] == []


def test_unrepresentable_half_step_never_claims_the_target_is_met() -> None:
    state = studio()
    mission_action(state, dict(MISSION, baseline="9007199254740990", target="9007199254740992"))
    mission_action(state, dict(SAMPLE, value="9007199254740991"))
    result = replay(state)
    assert result["histories"][0]["events"][0]["value"] == 9007199254740991
    assert result["scenarios"] == [] and result["incomplete"]


def test_foreign_experiment_assignment_never_appears_in_replay() -> None:
    state = recorded()
    state["tasks"][-1]["workspace"] = "elsewhere"
    result = replay(state)
    assert [h["kind"] for h in result["histories"]] == ["fact"]
    assert result["incomplete"] and not result["scenarios"]


def test_duplicate_sample_across_missions_keeps_only_unambiguous_journals() -> None:
    state = studio()
    for mid in ("first", "second", "third"):
        mission_action(state, dict(MISSION, id=mid))
        mission_action(state, dict(SAMPLE, id=mid, sample=mid))
    state["missions"]["second"]["samples"][0]["sample"] = "first"
    result = replay(state)
    assert result["incomplete"]
    assert [row["id"] for row in result["histories"]] == ["third"]
    assert {row["mission"] for row in result["scenarios"]} == {"third"}
