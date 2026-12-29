"""Owner-reported observations and separately accepted Office work on fictional data."""

import json
from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest

from alveo.bootstrap.professions import Record, digest, proposal
from alveo.orchestration.missions import current_experiment, mission_action, mission_view

MISSION = dict(
    action="office-plan",
    command="mission",
    id="turnaround",
    project="production",
    role="producer",
    title="Reduce review time in days",
    baseline="10",
    target="4",
    deadline="2099-12-31",
    hypothesis="A storyboard review reduces revision time.",
)
SAMPLE = dict(
    action="office-plan",
    command="measure",
    id="turnaround",
    sample="week-one",
    source="Owner time log",
    value="7",
    minutes="30",
)
EXPERIMENT = dict(action="office-plan", command="experiment", id="turnaround")


def studio() -> Record:
    return proposal("studio", dict(domain="video", idea="Video production"))


def reject(state: Record, req: Record) -> None:
    before = deepcopy(state)
    with pytest.raises(ValueError):
        mission_action(state, req)
    assert state == before


def test_private_mission_has_no_implied_result_and_preserves_old_workspaces() -> None:
    state = studio()
    before = deepcopy(state)
    assert mission_view(state) == []
    assert state == before
    preview = mission_action(state, MISSION)
    assert preview["recipient"] == "producer"
    assert MISSION["hypothesis"] in preview["title"]
    assert state == dict(before, missions=state["missions"])
    snapshot = deepcopy(state)
    (row,) = mission_view(state)
    assert state == snapshot
    assert row["direction"] == "decrease"
    assert row["status"] == "needs-measurement"
    assert row["progress"] is row["latest"] is row["accepted_per_hour"] is None
    assert row["can_measure"] and not row["can_experiment"]
    reject(state, MISSION)
    reject(state, EXPERIMENT)


@pytest.mark.parametrize(
    "change",
    [
        dict(title=" "),
        dict(hypothesis="api_key=xyz"),
        dict(hypothesis=""),
        dict(id="../elsewhere"),
        dict(project="audio"),
        dict(role="sound-designer"),
        dict(role="unknown"),
        dict(target="10.0"),
        dict(target="1e309"),
        dict(baseline="NaN"),
        dict(baseline=0),
        dict(deadline="2020-01-01"),
        dict(deadline="20991231"),
        dict(deadline="2099-02-29"),
        dict(owner="unapproved"),
    ],
)
def test_requires_valid_scoped_objective(change: Record) -> None:
    reject(studio(), dict(MISSION, **change))


@pytest.mark.parametrize("reason", ["duplicate", "closed", "skill", "assignment", "native"])
def test_unavailable_owner_or_project(reason: str) -> None:
    state = studio()
    if reason == "duplicate":
        state["employees"].append(dict(state["employees"][0]))
    elif reason == "closed":
        state["projects"][0]["status"] = "closed"
    elif reason == "skill":
        del state["skills"]["producer"]
    elif reason == "assignment":
        state["employees"][0]["assignable"] = False
    else:
        state["domain"] = "software"
    reject(state, MISSION)


def test_progress_is_signed_reproducible_and_attributed_to_owner_samples() -> None:
    state = studio()
    mission_action(state, MISSION)
    mission_action(state, SAMPLE)
    (row,) = mission_view(state)
    assert row["latest"] == 7 and row["progress"] == 50
    assert row["status"] == "ready" and row["can_experiment"]
    assert row["accepted_per_hour"] == 0
    assert row["samples"][0]["source"] == "Owner time log"
    assert row["samples"][0]["sample"] == "week-one"
    assert row["samples"][0]["verified"] is False
    mission_action(state, dict(SAMPLE, sample="week-two", value="13", minutes=""))
    (row,) = mission_view(state)
    assert row["latest"] == 13 and row["progress"] == -50
    assert row["accepted_per_hour"] is None
    assert row["missing_minutes"] == ["week-two"]
    mission_action(state, dict(SAMPLE, sample="week-three", value="3"))
    (row,) = mission_view(state)
    assert row["status"] == "target-reached" and not row["can_experiment"]
    reject(state, EXPERIMENT)


def test_decimal_increase_and_unique_measurements_across_workspace() -> None:
    state = studio()
    mission_action(state, dict(MISSION, baseline="0.1", target="0.3"))
    mission_action(state, dict(SAMPLE, value="0.2"))
    (row,) = mission_view(state)
    assert row["direction"] == "increase" and row["progress"] == 50
    reject(state, SAMPLE)
    mission_action(state, dict(MISSION, id="other"))
    reject(state, dict(SAMPLE, id="other"))


@pytest.mark.parametrize(
    "change",
    [
        dict(id="other"),
        dict(sample=""),
        dict(source=""),
        dict(source="/private/file"),
        dict(minutes="0"),
        dict(minutes="-1"),
        dict(minutes="inf"),
        dict(value="NaN"),
        dict(value="1e309"),
        dict(accepted="100"),
    ],
)
def test_requires_screened_and_explicit_sample(change: Record) -> None:
    state = studio()
    mission_action(state, MISSION)
    reject(state, dict(SAMPLE, **change))


def planned() -> Record:
    state = studio()
    mission_action(state, MISSION)
    mission_action(state, SAMPLE)
    mission_action(state, EXPERIMENT)
    return state


def completed(state: Record) -> Record:
    task = state["tasks"][-1]
    task["status"] = "active"
    row = dict(
        workspace=state["id"],
        employee=task["office_owner"],
        name="Producer",
        task=task["id"],
        role=task["role"],
        text=task["title"],
        status="completed",
        answer="Review scene order before editing.",
    )
    state.setdefault("drafts", {})[task["id"]] = row
    return row


def accept(state: Record) -> None:
    from alveo.orchestration.office_plans import operate

    row = completed(state)
    operate(state, dict(action="office-plan", command="accept", task=row["task"], seen=digest(row)))


def test_one_reviewed_local_draft_per_observation_and_rate_per_reported_hour() -> None:
    state = planned()
    task = state["tasks"][-1]
    assert task["project"] == "production" and task["role"] == "producer"
    assert task["mission"] == "turnaround" and task["status"] == "open"
    assert task["office_owner"] == state["employees"][0]["id"]
    assert MISSION["hypothesis"] in task["title"] and SAMPLE["source"] not in task["title"]
    assert not state.get("drafts") and not state.get("grants")
    assert mission_view(state)[0]["status"] == "pending-review"
    reject(state, EXPERIMENT)
    reject(state, dict(SAMPLE, sample="week-two"))
    completed(state)
    assert mission_view(state)[0]["accepted_per_hour"] == 0
    accept(state)
    (row,) = mission_view(state)
    assert row["status"] == "needs-measurement"
    assert row["accepted_per_hour"] == 2 and row["accepted"] == 1
    reject(state, EXPERIMENT)
    mission_action(state, dict(SAMPLE, sample="week-two", value="6"))
    assert mission_view(state)[0]["accepted_per_hour"] == 1
    mission_action(state, EXPERIMENT)
    accept(state)
    mission_action(state, dict(SAMPLE, sample="week-three", value="5", minutes=""))
    mission_action(state, EXPERIMENT)
    accept(state)
    mission_action(state, dict(SAMPLE, sample="week-four", value="4.5"))
    (row,) = mission_view(state)
    assert row["accepted"] == 3 and row["accepted_per_hour"] is None
    assert row["status"] == "review-limit"
    reject(state, EXPERIMENT)


def test_stale_receipt_or_unrelated_work_cannot_inflate_accepted_rate() -> None:
    state = planned()
    accept(state)
    first = state["tasks"][-1]
    state["tasks"][0].update(status="done", draft_accepted=first["draft_accepted"])
    assert mission_view(state)[0]["accepted"] == 1
    mission_action(state, dict(SAMPLE, sample="week-two"))
    mission_action(state, EXPERIMENT)
    state["drafts"][first["id"]]["answer"] = "Different result"
    (row,) = mission_view(state)
    assert row["accepted"] == 0 and row["accepted_per_hour"] is None
    assert row["status"] == "blocked"
    assert not current_experiment(state, state["tasks"][-1])
    reject(state, EXPERIMENT)


@pytest.mark.parametrize("reason", ["binding", "closed", "decision", "sample", "project", "skill"])
def test_changed_input_stops_pending_work(reason: str) -> None:
    state = planned()
    task = state["tasks"][-1]
    assert current_experiment(state, task)
    if reason == "binding":
        state["chat_bindings"] = {"producer": dict(thread="other", employee=task["office_owner"])}
    elif reason == "closed":
        state["projects"][0]["status"] = "closed"
    elif reason == "decision":
        state["decisions"].append(dict(task=task["id"], status="pending"))
    elif reason == "sample":
        state["missions"]["turnaround"]["samples"][0]["value"] = 9
    elif reason == "project":
        task["project"] = "audio"
    else:
        del state["skills"]["producer"]
    assert not current_experiment(state, task)
    assert mission_view(state)[0]["status"] == "blocked"
    reject(state, EXPERIMENT)
    reject(state, dict(SAMPLE, sample="week-two"))


def test_expiry_stops_unreviewed_work(monkeypatch: pytest.MonkeyPatch) -> None:
    state = planned()
    monkeypatch.setattr("alveo.orchestration.missions._today", lambda: date(2100, 1, 1))
    assert not current_experiment(state, state["tasks"][-1])
    assert mission_view(state)[0]["status"] == "expired"
    reject(state, EXPERIMENT)
    reject(state, dict(SAMPLE, sample="week-two"))


def test_foreign_missions_remain_invisible() -> None:
    state = planned()
    state["id"] = "other"
    assert mission_view(state) == []
    assert not current_experiment(state, state["tasks"][-1])
    reject(state, EXPERIMENT)
    reject(state, dict(SAMPLE, sample="week-two"))


def test_chat_and_office_share_confirmations_and_simulated_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_operations_bounds import apply, bind, preview, save
    from typer.testing import CliRunner

    from alveo.cli import app
    from alveo.orchestration.live_office import LiveOffice

    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "studio"
    root.mkdir()
    person = save(root, domain="video", idea="Video production")["employees"][0]
    state = bind(root, person["id"], "producer", 1)
    thread = dict(id=state["chat_bindings"]["producer"]["thread"], cwd=str(root), title="Agent")
    office = LiveOffice(root)

    def chat(req: Record, approval: str | None = None) -> Record:
        args = ["start", "--root", str(root), "--chat"]
        if approval:
            args.extend(["--approve-plan", approval])
        result = CliRunner().invoke(app, args, input=json.dumps({"work": req}))
        assert result.exit_code == 0, (result.output, result.exception)
        report: Record = json.loads(result.stdout)
        return report

    def analytics() -> Record:
        room = chat(dict(action="company-view", room="analytics"))
        assert room == office(dict(op="room", room="analytics"))
        return room

    try:
        for req in (MISSION, SAMPLE, EXPERIMENT):
            before = analytics()
            command = dict(req, action="company-work")
            plan = chat(command)
            args = {k: v for k, v in req.items() if k not in ("command", "action")}
            token = preview(office, req["command"], **args)["digest"]
            assert plan["digest"] == token and analytics() == before
            if req is SAMPLE:
                assert office(dict(op="confirm", digest=token))["ok"]
            else:
                assert chat(command, token)["state"] == "saved"
            assert "error" in office(dict(op="confirm", digest=token))

        view = office(dict(op="state"))
        task = view["tasks"][-1]
        assert task["status"] == "open" and not task.get("draft")
        assert SAMPLE["source"] not in str(view)
        tid = task["id"]
        apply(office, "start", task=tid)
        draft = preview(office, "send", task=tid, provider="chat")
        assert SAMPLE["source"] not in draft["title"]
        assert office(dict(op="confirm", digest=draft["digest"]))["ok"]
        claim = save(root, action="office-claim-chat", task=tid, thread=thread)["drafts"][tid]
        save(
            root,
            action="office-report-chat",
            task=tid,
            thread=thread,
            correlation=claim["correlation"],
            answer="Check the storyboard first.",
        )
        assert analytics()["missions"][0]["accepted"] == 0
        assert "error" in preview(office, "accept", task=tid)
        assert office(dict(op="answer", task=tid))["answer"] == "Check the storyboard first."
        apply(office, "accept", task=tid)
        (row,) = analytics()["missions"]
        assert row["accepted_per_hour"] == 2 and row["progress"] == 50
        assert "error" in preview(office, "experiment", id="turnaround")
    finally:
        office.close()


def test_measurement_precision_and_draft_budget_are_validated_up_front() -> None:
    state = studio()
    reject(state, dict(MISSION, baseline="9007199254740993"))
    reject(state, dict(MISSION, title="a" * 510, hypothesis="b" * 150))
    mission_action(state, MISSION)
    reject(state, dict(SAMPLE, value="9007199254740993"))


@pytest.mark.parametrize("change", [dict(title="Other work"), dict(due="2099-12-30")])
def test_changed_draft_cannot_be_started(change: Record) -> None:
    from alveo.orchestration.office_plans import blocked

    state = planned()
    task = state["tasks"][-1]
    task.update(change)
    assert blocked(state, task)
    assert mission_view(state)[0]["status"] == "blocked"


def test_owner_correction_keeps_original_experiment_and_single_review() -> None:
    from alveo.orchestration.office_plans import operate

    state = planned()
    row = completed(state)
    operate(
        state,
        dict(
            action="office-plan",
            command="return",
            task=row["task"],
            seen=digest(row),
            text="Cover timing.",
        ),
    )
    assert mission_view(state)[0]["accepted"] == 0
    assert current_experiment(state, state["tasks"][-1])
    accept(state)
    assert mission_view(state)[0]["accepted"] == 1


def test_changed_procedure_or_unplanned_dependency_invalidates_experiment() -> None:
    from alveo.orchestration.office_plans import blocked

    state = planned()
    first = state["tasks"][-1]
    accept(state)
    mission_action(state, dict(SAMPLE, sample="later"))
    mission_action(state, EXPERIMENT)
    second = state["tasks"][-1]
    first["needs"] = [second["id"]]
    assert blocked(state, first)
    assert blocked(state, second)
    first["needs"] = []
    assert not blocked(state, second)
    state["skills"]["producer"]["procedure"] = "Changed."
    assert blocked(state, second)
    assert mission_view(state)[0]["progress"] is None


def test_accepted_component_is_scoped_to_its_original_experiment() -> None:
    import hashlib

    from alveo.orchestration.office_handoff import outgoing, referenced_deliveries
    from alveo.orchestration.office_plans import operate

    state = planned()
    task = state["tasks"][-1]
    text = "Reviewed production schedule."
    item = dict(
        status="accepted",
        version=1,
        task="first",
        assignments={},
        components=dict(brief=dict(sha256=hashlib.sha256(text.encode()).hexdigest())),
    )
    state["office_text"] = {task["id"]: text}
    state["deliverables"] = {"schedule": [item]}
    task.update(
        reference=dict(delivery="schedule", version="1", component="brief", receipt=digest(item))
    )
    for command in ("return", "accept"):
        row = completed(state)
        row["text"] = outgoing(state, task)
        assert text in row["text"]
        req = dict(action="office-plan", command=command, task=task["id"], seen=digest(row))
        if command == "return":
            req["text"] = "Check duration."
        operate(state, req)
    assert mission_view(state)[0]["accepted"] == 1
    mission_action(state, dict(SAMPLE, sample="later"))
    mission_action(state, EXPERIMENT)
    second = state["tasks"][-1]
    assert text not in second["title"]
    assert referenced_deliveries(state, dict(action="office-claim-chat", task=second["id"])) == {
        "schedule"
    }
    item["status"] = "stale"
    assert not current_experiment(state, second)
    assert mission_view(state)[0]["accepted_per_hour"] is None


def test_changed_handoff_receipt_blocks_only_affected_mission() -> None:
    from alveo.orchestration.office_handoff import handoff, outgoing

    state = planned()
    accept(state)
    prior = state["tasks"][-1]
    mission_action(state, dict(SAMPLE, sample="next"))
    mission_action(state, EXPERIMENT)
    task = state["tasks"][-1]
    handoff(state, task["id"], prior["id"], attach=True)
    receipt = completed(state)
    receipt["text"] = outgoing(state, task)
    task.update(status="done", draft_accepted=digest(receipt))
    assert mission_view(state)[0]["accepted"] == 2
    task["reference"]["receipt"] = "0" * 64
    report = mission_view(state)[0]
    assert report["status"] == "blocked" and report["accepted"] == 1
