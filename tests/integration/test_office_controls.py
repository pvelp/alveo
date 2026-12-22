"""Office selections cross an explicit two-step host boundary."""

import pytest
from test_balanced import (
    advance,
    change,
    configured,
    result,
    roster,
    runner,
    start,
)
from test_office_assignments import FEATURE, assign, call, setup
from test_team_chat import COORD, DEV, NEXT

from alveo.ui.office import snapshots


def control(p, action, role="backend", feature=FEATURE):
    from alveo.orchestration.office_controls import Selection, Transaction

    data = next(snapshots(*p, watch=True, feature=feature))
    item = {"action": action, "role": role, "pin": data["chat"][role]}
    if action == "assign":
        item.update(data["queue"][0])
    return Transaction(*p, feature, Selection.model_validate(item))


def host(p):
    from alveo.orchestration.office_controls import Host

    return Host.model_validate(
        {
            "coordinator": COORD,
            "threads": [dict(row, archived=False) for row in assign(p)["threads"]],
        }
    )


def test_one_confirmed_assignment_does_not_send_or_replay(tmp_path):
    p = setup(tmp_path)
    before = call(p)
    op = control(p, "assign")
    state = host(p)
    plan = op.prepare(state)
    assert plan["state"] == "preview" and plan["calls"][0]["args"]["threadId"] == DEV
    assert call(p) == before
    with pytest.raises(ValueError):
        op.confirm(state, "0" * 64)
    assert call(p) == before
    op = control(p, "assign")
    plan = op.prepare(state)
    reservation = op.confirm(state, plan["digest"])
    assert reservation["state"] == "reserved" and reservation["calls"] == plan["calls"]
    with pytest.raises(ValueError):
        op.confirm(state, plan["digest"])


@pytest.mark.parametrize(
    "event", ["wrong-host", "scope", "turn", "expired", "foreign", "no-preview"]
)
def test_changed_host_or_task_blocks_effect(tmp_path, monkeypatch, event):
    from alveo.orchestration import office_controls as controls

    p = setup(tmp_path)
    before = call(p)
    state = host(p)
    op = control(p, "assign")
    digest = "b" * 64 if event == "no-preview" else op.prepare(state)["digest"]
    if event == "scope":
        (p[0] / FEATURE / "plan.md").write_text("Revised")
    if event == "wrong-host":
        state = state.model_copy(update={"coordinator": NEXT})
    if event == "turn":
        state = state.model_copy(
            update={"threads": [t.model_copy(update={"turn": NEXT}) for t in state.threads]}
        )
    if event == "foreign":
        state = state.model_copy(
            update={"threads": [t.model_copy(update={"cwd": "/private"}) for t in state.threads]}
        )
    if event == "expired":
        monkeypatch.setattr(controls, "monotonic", lambda: 10**15)
    with pytest.raises(ValueError):
        op.confirm(state, digest)
    assert call(p) == before


def test_open_only_matching_employee_after_approval(tmp_path):
    p = setup(tmp_path)
    before = call(p)
    op = control(p, "open-chat")
    state = host(p)
    plan = op.prepare(state)
    assert not plan["opened"] and not plan["calls"] and "tool" not in plan
    target = op.confirm(state, plan["digest"])
    assert target["target"] == DEV and target["tool"] == "navigate_to_codex_page"
    assert not target["opened"] and call(p) == before


def test_review_needs_passed_tests_and_independent_reviewer(tmp_path, monkeypatch):
    from alveo.orchestration.office_controls import Host

    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change())
    state = Host.model_validate(
        {"coordinator": COORD, "threads": [dict(row, archived=False) for row in roster(p)]}
    )
    with pytest.raises(ValueError):
        control(p, "review", feature=None).prepare(state)
    runner(monkeypatch, "passed")
    advance(p, group, op, "test")
    before = call(p)
    review = control(p, "review", feature=None)
    plan = review.prepare(state)
    assert call(p) == before and plan["calls"][0]["role"] == "quality-reviewer"
    receipt = review.confirm(state, plan["digest"])
    assert receipt["state"] == "reserved" and receipt["calls"] == plan["calls"]


def test_pause_stops_one_live_runner_without_revocation(tmp_path):
    from test_detached_coordinator import invoke, wait
    from test_foreground_coordinator import request, running

    from alveo.orchestration.office_controls import Host

    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    before = call(p)
    threads = roster(p)
    next(t for t in threads if t["id"] == DEV).update(turn=NEXT, status="active")
    state = Host.model_validate(
        {"coordinator": COORD, "threads": [dict(row, archived=False) for row in threads]}
    )
    select = {"coordinator": COORD, "group": group}
    invoke(p, "--detach", request(p, group), "--seconds", "25")
    try:
        pause = control(p, "pause", feature=None)
        plan = pause.prepare(state)
        assert pause.confirm(state, plan["digest"])["state"] == "stopping"
        wait(p, select, "stopped")
        assert call(p) == before
    finally:
        invoke(p, "--stop", select)


def test_navigation_refuses_archived_or_missing_metadata(tmp_path):
    from alveo.orchestration.office_controls import Host

    p = setup(tmp_path)
    for extra in ({}, {"archived": True}, {"archived": 0}):
        rows = [dict(row, archived=False) for row in assign(p)["threads"]]
        rows[0] = {**assign(p)["threads"][0], **extra}
        with pytest.raises(ValueError):
            Host.model_validate({"coordinator": COORD, "threads": rows})
