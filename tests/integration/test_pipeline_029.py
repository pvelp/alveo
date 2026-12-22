"""Liveness and pipelined review through the coordinator in a project chat."""

import json
from datetime import datetime, timedelta

import pytest
from test_balanced import APPROVE, LATER, call, change, configured, result, roster, runner, start
from test_chat_cycle import cycle
from test_coordinator import view
from test_overlap_scope import active
from test_team_chat import NEXT

from alveo.orchestration import coordinator
from alveo.orchestration.chat_events import chat_history


@pytest.mark.parametrize("stage", ["change", "review"])
def test_wait_guidance_retains_single_turn_and_accepts_matching_late_receipt(
    tmp_path, monkeypatch, stage
):
    paths = configured(tmp_path)
    checked = runner(monkeypatch, "passed", "passed")
    group, op = start(paths)
    if stage == "review":
        result(paths, op, change())
        progress = cycle(paths)
        (op,) = cycle(paths, group=group, cursor=progress["cursor"], threads=roster(paths))["calls"]
    active(paths, op)
    before = call(paths)
    with chat_history(*paths) as log:
        clock = datetime.fromisoformat(log.running_since[op["token"]])
    for seconds, reason, state in (
        (59, None, "waiting"),
        (60, "slow", "waiting"),
        (299, "slow", "waiting"),
        (300, "overdue", "reconcile"),
        (-1, "unknown", "reconcile"),
        (345, "overdue", "reconcile"),
    ):
        now = clock + timedelta(seconds=seconds)
        monkeypatch.setattr(coordinator, "_observed_at", lambda: now)
        progress = cycle(paths)
        report = view(paths)
        assert not progress.get("calls") and progress["state"] == state
        if not reason:
            assert "wait_guidance" not in progress and "wait_guidance" not in report
            continue
        guidance = progress["wait_guidance"]
        assert guidance == report["wait_guidance"]
        assert guidance["detail"] in report["decision"]["detail"]
        assert guidance["turns"] == [{"role": op["role"], "stage": stage, "reason": reason}]
        assert "observe" in guidance["detail"] and "never resend" in guidance["detail"]
        for private in (op["token"], op["args"]["threadId"], NEXT, str(paths[0])):
            assert private not in json.dumps(guidance)
        assert report["decision"]["owner_required"] == (state == "reconcile")
    assert before == call(paths)
    reply = APPROVE if stage == "review" else change()
    result(paths, op, reply, LATER, deny=True)
    assert before == call(paths)
    result(paths, op, reply)
    assert "wait_guidance" not in view(paths)
    result(paths, op, reply, deny=True)
    if stage == "change":
        assert cycle(paths)["step"] == "review" and len(checked) == 1
    else:
        assert cycle(paths)["state"] == "patch" and len(checked) == 2


def pipeline(paths, body):
    from test_milestone import ARGS, activity

    report = view(paths, *ARGS, "--availability", body=activity(body))
    return report["availability"]


@pytest.mark.parametrize("first", [0, 1])
def test_auto_group_pipeline_tests_and_reviews_the_first_finished_author(
    tmp_path, monkeypatch, first
):
    import os

    from test_balanced import ROLES
    from test_chat_planning import batch
    from test_milestone_delivery import module
    from test_team_chat import QA

    monkeypatch.setitem(ROLES, "qa", QA)

    paths, body = batch(tmp_path)
    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        checks = runner(monkeypatch, "passed", "passed", "passed")
    before = call(paths)
    plan = pipeline(paths, body)
    standard = call(paths, body)
    assert plan["plan_id"] == standard["plan_id"]
    option = plan["pipeline"]
    assert option["reviewers"] == {"T001": "quality-reviewer", "T002": "qa"}
    assert option["settings"] == {"parallel_review": True, "overlap": True}
    command = dict(body, **option["settings"])
    preview = call(paths, command)
    assert option["plan_id"] == preview["plan_id"] != plan["plan_id"]
    assert preview["overlap"] is True
    assert preview["calls"] == standard["calls"]
    for secret in (preview["digest"], "ALVEO-", "api.py", "prompt"):
        assert secret not in json.dumps(plan)
    call(paths, command, standard["digest"], deny=True)
    call(paths, command, option["plan_id"], deny=True)
    assert call(paths) == before

    reserved = call(paths, command, preview["digest"])
    ops = reserved["calls"]
    active(paths, ops[first])
    active(paths, ops[1 - first])
    names = ["api", "model"]
    result(paths, ops[first], module(names[first]))
    progress = cycle(paths)
    assert progress["step"] == "review"
    args = dict(group=reserved["group"], cursor=progress["cursor"])
    cycle(paths, **args, threads=roster(paths), deny=True)
    snapshots = active(paths, ops[1 - first])
    (review,) = cycle(paths, **args, threads=snapshots)["calls"]
    assert review["role"] == option["reviewers"][ops[first]["task"]]
    result(paths, review, APPROVE)
    assert cycle(paths)["state"] == "waiting"
    result(paths, ops[1 - first], module(names[1 - first]))
    progress = cycle(paths)
    (other,) = cycle(
        paths, group=reserved["group"], cursor=progress["cursor"], threads=roster(paths)
    )["calls"]
    assert other["role"] == option["reviewers"][ops[1 - first]["task"]]
    result(paths, other, APPROVE)
    assert cycle(paths)["state"] == "patch"
    if not live:
        assert len(checks) == 3


@pytest.mark.parametrize("reason", ["busy", "dependent", "shared"])
def test_auto_group_pipeline_respects_available_independent_pair(tmp_path, reason):
    from test_chat_planning import batch
    from test_team_chat import QA

    if reason == "busy":
        paths, body = batch(tmp_path)
        next(t for t in body["threads"] if t["id"] == QA)["status"] = "active"
    else:
        paths, body = batch(
            tmp_path,
            "After T001 create other.py and test_other.py"
            if reason == "dependent"
            else "Architect creates api.py and test_api.py",
        )
    report = pipeline(paths, body)
    assert report["plan_id"] and "pipeline" not in report
    call(paths, dict(body, parallel_review=True, overlap=True), deny=True)
    assert not call(paths)["pending"]


def test_pipeline_hold_on_target_appearing_during_alternate_preview(tmp_path, monkeypatch):
    from test_chat_planning import batch
    from test_coordinator import run
    from test_milestone import ARGS, activity

    from alveo.orchestration import coordinator_waves

    paths, body = batch(tmp_path)
    before = call(paths)
    original = coordinator_waves._coordinate

    def change_target(log, store, command, **kw):
        report = original(log, store, command, **kw)
        if command.overlap:
            (paths[0] / "model.py").write_text("private owner data")
        return report

    monkeypatch.setattr(coordinator_waves, "_coordinate", change_target)
    run(paths, *ARGS, "--availability", "--json", body=activity(body), deny=True)
    assert call(paths) == before
