"""One owner goal yields one setup or a read-only continuation."""

import json

import pytest
from test_milestone_delivery import FEATURE, begin, call, plan, project
from test_start import HOST
from test_start_stack import chat_route
from test_team_chat import COORD, NEXT

from alveo.bootstrap.start import StartRequest, start


def test_return_follows_only_registered_feature_marker(tmp_path):
    root, store = project(tmp_path)
    goal = StartRequest(idea="Продолжай")
    assert start(root, store, goal, chat=True)["status"]["feature"] is None
    marker = root / ".specify/feature.json"
    marker.write_text(json.dumps({"feature_directory": FEATURE}))
    entry = start(root, store, goal, chat=True)
    assert entry["status"]["feature"] == FEATURE
    assert entry["first_work"]["next_group"] == ["T001"]
    assert entry["handoff"]["action"] == "preview-milestone"
    assert entry["handoff"]["approval_required"]
    assert not entry["changed"] and not entry["task_sent"]
    assert "Implement API" not in json.dumps(entry["handoff"])
    assert json.loads(marker.read_text()) == {"feature_directory": FEATURE}
    begin((root, store))
    blocked = start(root, store, goal, chat=True)
    assert blocked["handoff"]["action"] == "reconcile"
    assert blocked["next_action"] == blocked["status"]["decision"]["detail"]
    assert "preview-milestone" not in json.dumps(blocked)


def test_one_confirmed_setup_includes_exact_host_and_no_task_send(tmp_path):
    root, store = tmp_path / "blog", tmp_path / "private"
    root.mkdir()
    body = {"idea": "Build a blog", "size": 3, "host": HOST}
    preview = json.loads(chat_route(root, store, body).stdout)
    assert preview["handoff"]["action"] == "review-setup"
    assert preview["handoff"]["chats"] == 2
    assert not list(root.iterdir())
    configured = json.loads(
        chat_route(root, store, body, "--approve-plan", preview["digest"]).stdout
    )
    assert configured["handoff"]["action"] == "verify-chats"
    assert not configured["task_sent"]
    bad = StartRequest(idea="Continue", host={**HOST, "coordinator": NEXT})
    with pytest.raises(ValueError):
        start(root, store, bad, chat=True)
    resumed = start(root, store, StartRequest(idea="Continue", host=HOST), chat=True)
    assert resumed["handoff"]["action"] == "reconcile"
    assert COORD not in json.dumps(resumed["handoff"])


def test_auto_milestone_selects_largest_complete_prefix_and_pins_it(tmp_path):
    p = project(tmp_path)
    command = {**plan(p), "waves": "auto"}
    before = call(p)
    preview = call(p, command)
    assert len(preview["waves"]) == 2 and call(p) == before
    task = p[0] / FEATURE / "tasks.md"
    task.write_text(task.read_text().replace("ext.py", "base.py"))
    call(p, command, preview["digest"], deny=True)
    narrowed = call(p, command)
    assert len(narrowed["waves"]) == 1
    assert narrowed["selection"]["more_work"] is True
    assert not call(p)["pending"]
    claimed = call(p, command, narrowed["digest"])
    assert len(claimed["calls"]) == 1 and claimed["calls"][0]["task"] == "T001"


def test_auto_milestone_never_skips_an_unsafe_first_wave(tmp_path):
    p = project(tmp_path)
    (p[0] / "base.py").write_text("owner bytes")
    call(p, {**plan(p), "waves": "auto"}, deny=True)
    assert not call(p)["pending"]


def test_completed_dependency_does_not_offer_ineligible_milestone(tmp_path):
    root, store = project(tmp_path)
    tasks = root / FEATURE / "tasks.md"
    tasks.write_text(tasks.read_text().replace("[ ] T001", "[x] T001"))
    entry = start(root, store, StartRequest(idea="Continue"), chat=True, feature=FEATURE)
    assert entry["handoff"]["action"] == "assign"


@pytest.mark.parametrize("pending", [False, True])
def test_implicit_feature_without_tasks_does_not_hide_outstanding_turns(tmp_path, pending):
    root, store = project(tmp_path)
    if pending:
        begin((root, store))
    (root / ".specify/feature.json").write_text(json.dumps({"feature_directory": FEATURE}))
    tasks = root / FEATURE / "tasks.md"
    tasks.rename(tasks.with_suffix(".draft"))
    goal = StartRequest(idea="Продолжай")
    entry = start(root, store, goal, chat=True)
    assert entry["handoff"]["action"] == ("reconcile" if pending else "prepare-tasks")
    if not pending:
        assert "tasks.md" in entry["next_action"]
    assert not tasks.exists() and not entry["task_sent"]
    with pytest.raises(ValueError):
        start(root, store, goal, chat=True, feature=FEATURE)
