"""Opt-in task memory through the installed coordinator's JSON protocol."""

import json
from uuid import UUID

import pytest
from test_balanced import pair as balanced_pair
from test_chat_accept import invoke, ready
from test_chat_delivery import (
    FEATURE,
    FIXED,
    LAST,
    LATER,
    REQUEST,
    SOURCE,
    change,
    integrate,
    pair,
    proposal,
    result,
    roster,
    runner,
    setup_team,
    step,
)
from test_group_advance import advance
from test_milestone_delivery import plan, project, verify
from test_team_chat import DEV, NEXT, approve, assign, bind, call, site, thread
from typer.testing import CliRunner

from alveo.cli import app
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.runs import cancel_run, enqueue_request_run


def memory(paths):
    root, store = paths
    output = CliRunner().invoke(
        app,
        ["team", "chat", "--root", str(root), "--store", str(store)],
        input=json.dumps({"action": "status", "memory": True}),
    )
    assert output.exit_code == 0, (output.output, output.exception)
    view = json.loads(output.stdout)
    assert view.keys() == {"memory", "accepted"} and view["accepted"] is False
    return view["memory"]


@pytest.mark.parametrize("damage", ["request", "cancel"])
def test_text_review_is_private_read_only_and_rechecked(tmp_path, damage):
    paths = site(tmp_path)
    bind(paths)
    plan = approve(paths, assign(paths))
    job = plan["operation"]["pending"][0]
    assert not memory(paths)
    call(
        paths,
        {
            "action": "observe",
            "thread": thread(paths, DEV, NEXT),
            "token": job["token"],
            "reply": job["token"] + "\nSensitive draft and private notes",
        },
    )
    before = call(paths)
    assert "memory" not in before
    with chat_history(*paths) as log:
        head = log.last
    assert memory(paths) == [
        {
            "feature": None,
            "task": REQUEST,
            "role": "backend",
            "outcome": "received",
            "next": "review",
        }
    ]
    assert call(paths) == before
    with chat_history(*paths) as log:
        assert log.last == head
    if damage == "request":
        (paths[0] / REQUEST).write_text("New request")
    else:
        enqueue_request_run(paths[0], REQUEST, paths[1], job["parent"])
        cancel_run(*paths, job["parent"], provider="none")
    assert memory(paths) == []


def test_stale_guided_work_does_not_hide_unrelated_tasks(tmp_path, monkeypatch):
    paths = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "passed", "passed", "passed")
    jobs = pair(paths)
    other = paths[0] / "other.py"
    other.write_text("new version")
    assert memory(paths) == [
        {
            "feature": FEATURE,
            "task": "T001",
            "role": "backend",
            "outcome": "approve",
            "next": "integrate",
        }
    ]
    other.write_text(SOURCE)
    approve(paths, integrate(*jobs))
    assert {(row["task"], row["next"]) for row in memory(paths)} == {
        ("T001", "patch"),
        ("T002", "patch"),
    }
    other.write_text("new version")
    assert memory(paths) == []


def test_superseded_group_cannot_return_when_old_source_reappears(tmp_path):
    paths = setup_team(tmp_path, spec=True)
    balanced_pair(paths)
    assert {row["task"] for row in memory(paths)} == {"T001", "T002"}
    other = paths[0] / "other.py"
    other.write_text("# revised")
    assert memory(paths) == []
    replacement = approve(
        paths,
        {
            "action": "assign",
            "threads": roster(paths),
            "feature": FEATURE,
            "assigned": {"T002": "architect"},
            "code": {"T002": {"editable": ["other.py"], "context": ["test_other.py"]}},
        },
    )
    result(paths, replacement["calls"][0], change(3, "other.py"), LATER)
    assert [row["task"] for row in memory(paths)] == ["T002"]
    other.write_text(SOURCE)
    assert memory(paths) == []


@pytest.mark.parametrize("damage", ["source", "context", "proposal"])
def test_only_latest_verified_repair_survives(tmp_path, monkeypatch, damage):
    paths = setup_team(tmp_path)
    runner(monkeypatch, "failed", "passed")
    op = proposal(paths)
    result(paths, op, change(2))
    approve(paths, step(paths, op))
    assert memory(paths)[0]["next"] == "repair"
    (repair,) = approve(paths, step(paths, op))["calls"]
    assert memory(paths) == []
    receipt = result(paths, repair, change(), LATER)
    assert memory(paths)[0]["next"] == "test"
    approve(paths, step(paths, repair))
    assert memory(paths) == [
        {"feature": None, "task": REQUEST, "role": "backend", "outcome": "passed", "next": "review"}
    ]
    root, store = paths
    selected = {
        "source": root / "app.py",
        "context": root / "test_app.py",
        "proposal": store / f"task-{receipt['reply_sha256']}.md",
    }
    selected[damage].write_text("changed")
    assert memory(paths) == []


def test_stale_grandparent_invalidates_entire_milestone(tmp_path, monkeypatch):
    paths = project(tmp_path)
    tasks = paths[0] / FEATURE / "tasks.md"
    tasks.write_text(tasks.read_text().replace("After owner approval", "After T002"))
    runner(monkeypatch, "passed", "passed", "passed")
    first = approve(paths, {**plan(paths), "waves": 3})
    group = first["group"]
    verify(paths, group, first["calls"][0], "base", NEXT, LATER)
    assert memory(paths)[0]["next"] == "wave"
    (child,) = call(paths, advance(paths, group, refresh=True))["calls"]
    verify(paths, group, child, "ext", FIXED, LAST)
    (last,) = call(paths, advance(paths, group, refresh=True))["calls"]
    verify(paths, group, last, "safe", str(UUID(int=20)), str(UUID(int=21)))
    assert {(row["task"], row["next"]) for row in memory(paths)} == {
        ("T001", "integrate"),
        ("T002", "integrate"),
        ("T003", "integrate"),
    }
    # The source tree and child handoff bytes are unchanged. Only the original
    # reviewed proposal is damaged, so checking each child in isolation fails.
    parent = next(r for r in call(paths)["results"] if r["state"] == "proposed")
    (paths[1] / f"task-{parent['reply_sha256']}.md").write_text("changed")
    assert memory(paths) == []


@pytest.mark.parametrize("change_state", ["tamper", "apply"])
def test_only_intact_unapplied_patch_can_be_previewed(tmp_path, monkeypatch, change_state):
    paths, receipt = ready(tmp_path, monkeypatch)
    assert memory(paths) == [
        {
            "feature": None,
            "task": REQUEST,
            "role": "backend",
            "outcome": "integrated",
            "next": "patch",
        }
    ]
    if change_state == "tamper":
        (paths[1] / f"task-{receipt['patch_sha256']}.md").write_text("edited")
    else:
        invoke(paths, approval=invoke(paths)["digest"])
    assert memory(paths) == []


def test_rebound_child_needs_retesting_instead_of_its_old_approval(tmp_path, monkeypatch):
    from test_balanced import APPROVE
    from test_chat_cycle import cycle, deliver
    from test_milestone_delivery import begin, module
    from test_post_review import probe, repair_project

    paths = repair_project(tmp_path, monkeypatch)
    runner(monkeypatch, "passed", "passed", "passed", "failed", "passed", "passed")
    group, first = begin(paths)
    verify(paths, group, first, "base", NEXT, LATER)
    child = deliver(paths, group, cycle(paths))
    verify(paths, group, child, "ext", FIXED, LAST)
    assert cycle(paths)["state"] == "patch"
    approve(paths, probe(paths, group, first, "test_base.py"))
    fixed = module("base")
    fixed["files"][0]["content"] += "# corrected\n"
    result(paths, deliver(paths, group, cycle(paths)), fixed, str(UUID(int=101)))
    result(paths, deliver(paths, group, cycle(paths)), APPROVE, str(UUID(int=102)))
    assert {(row["task"], row["outcome"], row["next"]) for row in memory(paths)} == {
        ("T001", "approve", "wait"),
        ("T002", "proposed", "test"),
    }
