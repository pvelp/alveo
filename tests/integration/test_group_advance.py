"""One reviewed Balanced group can progress without guessing tokens or steps."""

from pathlib import Path

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
    LATER,
    REVISE,
    SOURCE,
    call,
    change,
    configured,
    pair,
    result,
    roster,
    runner,
    setup_team,
    start,
)
from test_team_chat import NEXT


def advance(p, group, *, refresh=False):
    return {
        "action": "advance",
        "group": group,
        "cursor": call(p)["groups"][group]["cursor"],
        "threads": roster(p) if refresh else [],
    }


def test_parallel_checks_and_serial_review_until_owner_boundary(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "passed", "passed", "passed")
    group, first, second = pair(p)
    original = advance(p, group)
    checked = call(p, original)
    assert checked["state"] == "refresh" and checked["step"] == "review"
    assert [r["task"] for r in checked["checks"]] == [first["task"], second["task"]]
    assert not checked["calls"] and not call(p)["pending"]
    call(p, original, deny=True)
    for turn, op in [(LATER, first), (FIXED, second)]:
        command = advance(p, group, refresh=True)
        sent = call(p, command)
        assert sent["state"] == "reserved"
        (review,) = sent["calls"]
        assert review["role"] == "quality-reviewer" and review["task"] == op["task"]
        call(p, command, deny=True)
        assert call(p, advance(p, group))["state"] == "waiting"
        result(p, review, APPROVE, turn)
    patch = call(p, advance(p, group))
    assert patch["state"] == "passed" and patch["stage"] == "integrate"
    assert not patch["accepted"] and Path(patch["artifact"]).is_file()
    stopped = call(p, advance(p, group))
    assert stopped["state"] == "patch" and not stopped["calls"]
    assert (p[0] / "app.py").read_text() == SOURCE
    (p[0] / "app.py").write_text("# concurrent edit")
    assert call(p, advance(p, group))["state"] == "stale"


def test_repair_uses_original_recipient_then_stops(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "failed")
    group, author = start(p)
    result(p, author, change())
    checked = call(p, advance(p, group, refresh=True))
    assert checked["state"] == "refresh" and not checked["calls"]
    (review,) = call(p, advance(p, group, refresh=True))["calls"]
    result(p, review, REVISE, LATER)
    (repair,) = call(p, advance(p, group, refresh=True))["calls"]
    assert repair["args"]["threadId"] == author["args"]["threadId"]
    result(p, repair, change(2), FIXED)
    stop = call(p, advance(p, group))
    assert stop["state"] == "exhausted" and not stop["calls"]
    assert call(p, advance(p, group, refresh=True))["state"] == "exhausted"


@pytest.mark.parametrize(
    "damage", ["coordinator", "group", "approval", "caller_step", "source", "snapshot"]
)
def test_invalid_advance_never_executes(tmp_path, monkeypatch, damage):
    p = configured(tmp_path)
    runner(monkeypatch)
    group, op = start(p)
    result(p, op, change())
    cmd = advance(p, group, refresh=True)
    before = call(p)
    if damage == "group":
        cmd["group"] = "ALVEO-" + "0" * 24
    elif damage == "coordinator":
        cmd["coordinator"] = NEXT
    elif damage == "caller_step":
        cmd["step"] = "test"
    elif damage == "snapshot":
        cmd["threads"][0]["cwd"] = "/foreign"
    elif damage == "source":
        (p[0] / "app.py").write_text("Owner edit")
    call(p, cmd, "a" * 64 if damage == "approval" else None, deny=True)
    assert call(p) == before


def test_busy_reviewer_never_reserved(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    call(p, advance(p, group))
    cmd = advance(p, group, refresh=True)
    for t in cmd["threads"]:
        t["status"] = "active"
    assert call(p, cmd)["state"] == "wait"
    assert not call(p)["pending"]


@pytest.mark.parametrize("interrupt", [False, True])
def test_abort_before_next_peer_and_never_repeat(tmp_path, monkeypatch, interrupt):
    from alveo.providers.runtimes import testbox

    p = setup_team(tmp_path, spec=True)
    group, _, _ = pair(p)
    runner(monkeypatch)
    attempts = []

    def interrupted(files, profile, *, current):
        attempts.append(profile)
        if interrupt:
            raise ValueError("interrupted")
        (p[0] / "other.py").write_text("# concurrent owner edit")
        current()
        pytest.fail("missed peer change")

    monkeypatch.setattr(testbox, "run_tests", interrupted)
    original = advance(p, group)
    call(p, original, deny=True)
    call(p, original, deny=True)
    assert call(p, advance(p, group))["state"] == "blocked"
    assert attempts == ["unittest"] and not call(p)["pending"]


def test_activity_during_execution_requires_fresh_cursor(tmp_path, monkeypatch):
    from test_balanced import REVIEW, thread

    from alveo.providers.runtimes import testbox

    p = setup_team(tmp_path, spec=True)
    group, _, second = pair(p)
    runner(monkeypatch)
    attempts = []

    def interrupted(files, profile, *, current):
        attempts.append(set(files))
        if len(attempts) == 1:
            call(p, {"action": "observe", "thread": thread(p, REVIEW, LATER)})
        current()
        return {"status": "passed", "tests": 1}

    monkeypatch.setattr(testbox, "run_tests", interrupted)
    original = advance(p, group)
    call(p, original, deny=True)
    call(p, original, deny=True)
    assert len(attempts) == 1
    resumed = call(p, advance(p, group))
    assert [r["task"] for r in resumed["checks"]] == [second["task"]]
    assert len(attempts) == 2 and "other.py" in attempts[1]


def test_lost_process_cannot_replay_an_unconfirmed_local_run(tmp_path, monkeypatch):
    from test_team_chat import COORD

    from alveo.orchestration import chat_delivery
    from alveo.orchestration.chat_protocol import Advance
    from alveo.orchestration.project_chats import coordinate

    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change())
    runner(monkeypatch)
    original = advance(p, group)

    def lost(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(chat_delivery, "execute", lost)
    with pytest.raises(KeyboardInterrupt):
        coordinate(*p, Advance(coordinator=COORD, **original))
    call(p, original, deny=True)
    assert call(p, advance(p, group))["state"] == "checking"
