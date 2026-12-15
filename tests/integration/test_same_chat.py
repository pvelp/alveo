"""Read-only coordinator checks against the existing synthetic chat protocol."""

import json

import pytest
from test_balanced import advance, configured, start
from test_chat_delivery import LATER, change, order, result, runner, setup_team
from test_coordinator import run, view
from test_team_chat import (
    ARCH,
    COORD,
    DEV,
    NEXT,
    PROJECT,
    approve,
    assign,
    bind,
    call,
    site,
    thread,
)


def test_pending_and_returned_stale_task_stay_with_the_original_role(tmp_path):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    assert view(p)["context"] == []
    (p[0] / "change.md").write_text("Private new objective")
    before = call(p)
    report = view(p)
    assert report["next"]["action"] == "reconcile"
    (issue,) = report["context"]
    assert issue["signal"] == "stale-input"
    assert (issue["role"], issue["task"]) == ("backend", "change.md")
    assert "same chat" in run(p)
    assert call(p) == before
    assert result(p, op, "Private answer")["state"] == "stale"
    assert view(p)["context"] == [issue]
    assert view(p)["next"]["action"] == "inspect"
    for private in (COORD, DEV, PROJECT, op["token"], "Private", "fictional blog"):
        assert private not in run(p, "--json")
    # Only a fresh, reviewed assignment can use the changed request.
    body = assign(p)
    body["assigned"] = {"change.md": "backend"}
    body["threads"] = [thread(p, t["id"], call(p)["last_turns"][t["id"]]) for t in body["threads"]]
    (fresh,) = approve(p, body)["calls"]
    assert fresh["args"]["threadId"] == DEV and fresh["token"] != op["token"]
    assert result(p, fresh, "Revised proposal", LATER)["state"] == "review"
    assert view(p)["context"] == [] and call(p)["members"] == before["members"]


@pytest.mark.parametrize(
    ("marker", "task", "signal"),
    [
        (None, None, "missing-marker"),
        ("ALVEO-" + "0" * 24, None, "wrong-marker"),
        ("correct", "other.md", "wrong-task"),
    ],
)
def test_check_only_a_correlated_turn_without_recording_or_resending(
    tmp_path, marker, task, signal
):
    p = site(tmp_path)
    bind(p)
    (op,) = approve(p, assign(p))["calls"]
    check = {
        "coordinator": COORD,
        "thread": thread(p, DEV, NEXT),
        "turnStatus": "completed",
        "marker": op["token"] if marker == "correct" else marker,
        "task": task,
    }
    run(p, "--check-turn", body=check, deny=True)
    call(p, {"action": "observe", "thread": thread(p, DEV, NEXT, "active"), "token": op["token"]})
    before = call(p)
    report = view(p, "--check-turn", body=check)
    (issue,) = report["context"]
    assert issue["signal"] == signal and issue["task"] == "change.md"
    assert report["next"]["action"] == "reconcile" and not report["accepted"]
    for private in (COORD, DEV, PROJECT, op["token"], "other.md", "ALVEO-"):
        assert private not in json.dumps(report)
    for invalid in (
        {"coordinator": ARCH},
        {"thread": thread(p, ARCH, NEXT)},
        {"thread": thread(p, DEV, LATER)},
        {"reply": "Private unrelated answer"},
        {"thread": thread(p, DEV, NEXT, "active")},
        {"turnStatus": "inProgress"},
    ):
        run(p, "--check-turn", body={**check, **invalid}, deny=True)
    correct = {**check, "marker": op["token"], "task": "change.md"}
    assert view(p, "--check-turn", body=correct)["context"] == []
    assert call(p) == before and view(p)["context"] == []
    assert result(p, op, "Proposal")["state"] == "review"
    run(p, "--check-turn", body=check, deny=True)


def test_failed_checks_only_recur_in_one_repair_lineage(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "failed", "failed")
    group, op = start(p)
    result(p, op, change(2))
    advance(p, group, op, "test")
    assert view(p)["context"] == []
    (repair,) = advance(p, group, op, "repair")["calls"]
    result(p, repair, change(3), LATER)
    advance(p, group, repair, "test")
    before = call(p)
    report = view(p)
    (issue,) = report["context"]
    assert issue["signal"] == "repeated-test-failure"
    assert "tests failed" in issue["checkpoint"] and "repair" in issue["checkpoint"]
    assert report["delivery"][0]["state"] == "exhausted"
    assert call(p) == before
    advance(p, group, repair, "repair", deny=True)


def test_omitted_creation_is_advisory_and_existing_targets_are_optional(tmp_path):
    p = setup_team(tmp_path)
    body = order(p)
    body["code"] = {"change.md": {"editable": ["app.py"], "create": ["new.py"]}}
    (op,) = approve(p, body)["calls"]
    result(p, op, change())
    report = view(p)
    (issue,) = report["context"]
    assert issue["signal"] == "omitted-create"
    assert "1 editable, 1 new, 0 read-only" in issue["checkpoint"]
    assert issue["checkpoint"] in run(p)
    assert report["delivery"][0]["state"] == "test"
    assert "return 1" not in json.dumps(report)
    (p[0] / "app.py").write_text("Different source")
    assert [i["signal"] for i in view(p)["context"]] == ["stale-input"]


def test_unchanged_editable_file_does_not_count_as_an_omission(tmp_path):
    p = setup_team(tmp_path)
    body = order(p)
    body["code"] = {"change.md": {"editable": ["app.py"], "create": ["new.py"]}}
    (op,) = approve(p, body)["calls"]
    result(p, op, change(path="new.py"))
    assert view(p)["context"] == []


def test_watch_notices_changed_code_and_recovery_without_another_turn(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    (op,) = approve(p, order(p))["calls"]
    call(p, {"action": "observe", "thread": thread(p, DEV, NEXT, "active"), "token": op["token"]})
    before = call(p)
    source = p[0] / "app.py"
    original = source.read_bytes()
    ticks = iter([b"Private edit", b"Private edit", original])

    def tick(seconds):
        assert seconds >= 1
        data = next(ticks, None)
        if data is None:
            raise KeyboardInterrupt
        source.write_bytes(data)

    monkeypatch.setattr("time.sleep", tick)
    initial, changed, recovered = [
        json.loads(line) for line in run(p, "--watch", "--json").splitlines()
    ]
    assert initial == recovered and initial["context"] == []
    (issue,) = changed["context"]
    assert issue["signal"] == "stale-input"
    assert changed["next"]["action"] == "reconcile"
    assert "unittest" in issue["checkpoint"] and "running" in issue["checkpoint"]
    for private in (DEV, op["token"], "Private edit", "app.py"):
        assert private not in json.dumps(issue)
    assert call(p) == before
