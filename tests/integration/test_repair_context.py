"""A short task checkpoint travels only with an eligible repair."""

import hashlib
import json

import pytest
from test_balanced import (
    FEATURE,
    FIXED,
    LATER,
    REQUEST,
    REVISE,
    approve,
    call,
    change,
    configured,
    result,
    roster,
    runner,
    setup_team,
    start,
    step,
)
from test_group_advance import advance

from alveo.orchestration.chat_events import chat_history


def test_repair_reanchors_only_the_original_task_and_stops_after_retest(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    runner(monkeypatch, "failed", "failed")
    initial = approve(
        paths,
        {
            "action": "assign",
            "threads": roster(paths),
            "request": REQUEST,
            "assigned": {REQUEST: "backend"},
            "mode": "balanced",
            "code": {REQUEST: {"create": ["src/api.py", "test_api.py", "helper.py"]}},
        },
    )
    group = initial["group"]
    (author,) = initial["calls"]
    (original,) = initial["operation"]["pending"]
    result(paths, author, change(path="src/api.py"))
    assert not call(paths, advance(paths, group))["calls"]
    command = advance(paths, group, refresh=True)
    reserved = call(paths, command)
    (repair,) = reserved["calls"]
    (pin,) = reserved["operation"]["pending"]
    prompt = repair["args"]["prompt"]
    assert repair["args"]["threadId"] == author["args"]["threadId"]
    assert pin["parent"] == original["parent"]
    assert pin["code"] == {**original["code"], "previous": author["token"], "stage": "repair"}
    assert pin["prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()
    assert REQUEST not in prompt and "test run failed" in prompt
    assert "2 omitted new files" in prompt and "same chat" in prompt
    assert author["token"] not in prompt and "T002" not in prompt
    assert all(prompt.count(name) == 1 for name in ("test_api.py", "helper.py"))
    call(paths, command, deny=True)
    result(paths, repair, change(2, path="src/api.py"), FIXED)
    stop = call(paths, advance(paths, group))
    assert stop["state"] == "exhausted" and not stop["calls"]
    assert not call(paths)["pending"]
    with chat_history(*paths) as log:
        assert "omitted new files" not in json.dumps(log.records)


def test_review_changes_do_not_repeat_findings_or_request_path(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, author = start(paths)
    result(paths, author, change(2))
    call(paths, advance(paths, group))
    (review,) = call(paths, advance(paths, group, refresh=True))["calls"]
    assert "same chat" not in review["args"]["prompt"]
    result(paths, review, REVISE, LATER)
    (repair,) = call(paths, advance(paths, group, refresh=True))["calls"]
    prompt = repair["args"]["prompt"]
    assert "reviewer requested changes" in prompt and "same chat" in prompt
    assert "test run failed" not in prompt and "omitted" not in prompt
    assert REQUEST not in prompt and prompt.count("Expected one.") == 1
    assert review["token"] not in prompt and group not in prompt


@pytest.mark.parametrize(("outcome", "expected"), [("failed", "exhausted"), ("passed", "refresh")])
def test_omission_cannot_create_a_repair_allowance(tmp_path, monkeypatch, outcome, expected):
    paths = configured(tmp_path, limit=0)
    runner(monkeypatch, outcome)
    group, author = start(paths, code={REQUEST: {"editable": ["app.py"], "create": ["helper.py"]}})
    result(paths, author, change())
    report = call(paths, advance(paths, group, refresh=True))
    assert report["state"] == expected and not report["calls"]
    if outcome == "passed":
        assert report["step"] == "review"
        (review,) = call(paths, advance(paths, group, refresh=True))["calls"]
        assert review["role"] == "quality-reviewer"
        assert "omitted new file" not in review["args"]["prompt"]
    else:
        assert not call(paths, advance(paths, group, refresh=True))["calls"]
    assert not call(paths)["groups"][group]["repairs"]


@pytest.mark.parametrize("stale", [False, True])
def test_guided_reminder_stays_in_a_reviewed_current_preview(tmp_path, monkeypatch, stale):
    paths = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "failed")
    (author,) = approve(
        paths,
        {
            "action": "assign",
            "threads": roster(paths),
            "feature": FEATURE,
            "assigned": {"T001": "backend"},
            "code": {"T001": {"editable": ["app.py"], "context": ["test_app.py"]}},
        },
    )["calls"]
    result(paths, author, change())
    approve(paths, step(paths, author))
    command = step(paths, author)
    before = call(paths)
    plan = call(paths, command)
    (repair,) = plan["calls"]
    prompt = repair["args"]["prompt"]
    assert "T001" in prompt and "T002" not in prompt and "test run failed" in prompt
    assert plan["state"] == "preview" and call(paths) == before
    if stale:
        (paths[0] / FEATURE / "spec.md").write_text("Different objective")
        call(paths, command, plan["digest"], deny=True)
        assert not call(paths)["pending"]
    else:
        reserved = call(paths, command, plan["digest"])
        assert reserved["calls"] == [repair]


def test_stale_author_binding_cannot_redirect_repair(tmp_path, monkeypatch):
    from test_team_chat import COORD

    from alveo.orchestration.chat_delivery import follow, replay
    from alveo.orchestration.chat_protocol import Next

    paths = configured(tmp_path)
    runner(monkeypatch, "failed")
    group, op = start(paths)
    result(paths, op, change())
    call(paths, advance(paths, group))
    command = Next(coordinator=COORD, group=group, step="repair", **step(paths, op))
    with chat_history(*paths) as log:
        board = replay(log)
        board.members["backend"] = board.members["architect"]
        with pytest.raises(ValueError):
            follow(log, paths[1], board, command, "ALVEO-" + "0" * 24)
