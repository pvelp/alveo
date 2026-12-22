"""A single host turn can cover multiple tasks or end at a review correction."""

import pytest
from test_balanced import FEATURE, REVIEW, call, result, runner
from test_coordinator import view
from test_foreground_coordinator import drive, request, running
from test_grouped_proposals import prepared, proposals
from test_review_reference import setup
from test_team_chat import NEXT, approve, thread

from alveo.orchestration.chat_events import chat_history


@pytest.mark.parametrize("count", [2, 3])
def test_one_turn_holds_all_assigned_tasks(tmp_path, count):
    paths, job = prepared(tmp_path)
    if count == 3:
        tasks = paths[0] / FEATURE / "tasks.md"
        tasks.write_text(tasks.read_text() + "- [ ] T003 [P] Fix third.py to return one\n")
        for prefix in ("", "test_"):
            (paths[0] / f"{prefix}third.py").write_text(
                (paths[0] / f"{prefix}app.py").read_text().replace("from app", "from third")
            )
        job["assigned"]["T003"] = "backend"
        job["code"]["T003"] = {"editable": ["third.py"], "context": ["test_third.py"]}
    (op,) = approve(paths, job)["calls"]
    for state in ("reserved", "running"):
        if state == "running":
            running(paths, op)
        assert len(call(paths)["pending"]) == 1
        report = view(paths, "--feature", FEATURE)
        assert report["in_progress"] == sorted(job["assigned"]) and not report["ready"]
        (batch,) = report["decision"]["checkpoints"]
        assert batch["steps"] == {state: count}
        assert report["decision"]["summary"]["code_tasks"] == count
    (paths[0] / "test_other.py").write_text("# changed")
    assert view(paths, "--feature", FEATURE)["decision"]["owner_required"]


def test_foreground_accepts_only_watched_group_receipt(tmp_path, monkeypatch):
    paths, job = prepared(tmp_path)
    reserved = approve(paths, job)
    (op,) = reserved["calls"]
    running(paths, op)
    runs = runner(monkeypatch, "passed", "passed")
    monkeypatch.setattr(
        "alveo.orchestration.foreground.sleep", lambda _: result(paths, op, proposals())
    )
    rows = drive(paths, request(paths, reserved["group"]))
    assert rows == [
        {"state": "waiting", "running": 1, "accepted": False},
        {"state": "refresh", "step": "review", "role": "quality-reviewer", "accepted": False},
    ]
    assert len(runs) == 2
    with chat_history(*paths) as log:
        assert not log.running_since


def test_missing_reference_is_an_owner_boundary_even_after_running(tmp_path, monkeypatch):
    paths, runs, group, _, review, missing, body = setup(tmp_path, monkeypatch)
    call(
        paths,
        {
            "action": "observe",
            "thread": thread(paths, REVIEW, NEXT, "active"),
            "token": review["token"],
        },
    )
    result(paths, review, missing)
    before = call(paths)
    report = view(paths)
    assert report["decision"]["owner_required"]
    assert report["decision"]["action"] == "inspect"
    assert "reference" in report["decision"]["detail"]
    assert report["decision"]["checkpoints"][0]["steps"] == {"reference-required": 1}
    assert report["pending"][0]["state"] == "reference-required"
    monkeypatch.setattr("alveo.orchestration.foreground.sleep", lambda _: pytest.fail("wait"))
    assert drive(paths, request(paths, group)) == [{"state": "reconcile", "accepted": False}]
    with chat_history(*paths) as log:
        assert not log.running_since
    assert call(paths) == before and len(runs) == 1
    approve(paths, body)
    assert view(paths)["decision"]["action"] == "reconcile"
