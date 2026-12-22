"""Foreground, redacted notices from real coordinator decisions."""

import json

import pytest
from test_balanced import FIXED, LAST, LATER, runner
from test_chat_accept import combined
from test_coordinator import run, view
from test_group_advance import advance
from test_milestone_delivery import FEATURE, NEXT, begin, call, project, verify
from test_team_chat import COORD


def test_milestone_identity_ignores_unrelated_batch_order():
    from alveo.orchestration.notifications import notices

    done = {
        "features": ["example"],
        "tasks": ["T001"],
        "waves": 2,
        "wave": 2,
        "steps": {"applied": 1},
    }

    def report(batches):
        return {
            "decision": {"checkpoints": batches, "owner_required": False, "action": "observe"},
            "feature": None,
        }

    first, second = notices([report([{"wave": None}, done]), report([done])])
    assert first[0]["kind"] == "milestone" and not second


def test_applied_milestone_not_patch_or_checkbox_makes_completion(tmp_path, monkeypatch):
    p = project(tmp_path)
    runner(monkeypatch, "passed", "passed", "passed")
    group, op = begin(p)
    args = "--feature", FEATURE, "--notify"
    assert "notifications" not in view(p, "--feature", FEATURE)
    assert view(p, *args)["notifications"][0]["kind"] == "blocked"
    verify(p, group, op, "base", NEXT, LATER)
    assert not view(p, *args)["notifications"]
    (child,) = call(p, advance(p, group, refresh=True))["calls"]
    verify(p, group, child, "ext", FIXED, LAST)
    patch = call(p, advance(p, group))
    notices = view(p, *args)["notifications"]
    assert [item["kind"] for item in notices] == ["decision"]
    assert "patch" in run(p, *args, "--quiet").lower()
    preview = combined(p)
    combined(p, "--approve-plan", preview["digest"])
    before = call(p)
    actual = view(p, *args)
    assert sum(n["count"] for n in actual["notifications"] if n["kind"] == "milestone") == 1
    assert "milestone" not in str(view(p, *args, "--quiet"))
    for private in (COORD, group, FEATURE, patch["patch_sha256"], "base.py", "T001", str(p[0])):
        assert private not in str(actual)
    assert call(p) == before


def test_watch_notices_remain_private_and_deduplicate_until_cleared(tmp_path, monkeypatch):
    from alveo.orchestration import coordinator

    p = project(tmp_path)
    report = view(p, "--feature", FEATURE)
    blocked = {
        **report["decision"],
        "action": "inspect",
        "owner_required": True,
        "blockers": ["Private customer number"],
        "detail": "secret text",
    }
    clear = {**blocked, "owner_required": False, "blockers": [], "action": "wait"}

    def stream(*args, **kwargs):
        assert kwargs["watch"]
        for decision in [blocked, blocked, {**blocked, "detail": "another secret"}, clear, blocked]:
            yield {**report, "decision": decision}

    monkeypatch.setattr(coordinator, "observations", stream)
    output = run(p, "--notify", "--watch", "--json")
    assert "Private" not in output and "secret" not in output
    rows = [json.loads(line)["notifications"] for line in output.splitlines()]
    assert len(rows) == 2 and rows[0] == rows[1]
    assert rows[0][0]["kind"] == "blocked"


@pytest.mark.parametrize(
    "opts",
    [
        ("--quiet",),
        ("--notify", "--quality"),
        ("--notify", "--decisions"),
        ("--notify", "--office"),
        ("--notify", "--roster"),
    ],
)
def test_notification_mode_never_accepts_actions(tmp_path, opts):
    run(project(tmp_path), *opts, deny=True)


def test_owner_alert_identity_ignores_background_work_and_order(tmp_path):
    from alveo.orchestration.notifications import notices

    base = view(project(tmp_path), "--feature", FEATURE)
    running = {"role": "frontend", "task": "T009", "feature": FEATURE, "state": "running"}
    reserved = {**running, "role": "backend", "state": "reserved"}

    def report(action, *, pending=(), blockers=(), patches=(), ready=(), review=()):
        decision = {
            **base["decision"],
            "action": action,
            "owner_required": True,
            "blockers": blockers,
            "patches": patches,
        }
        return {**base, "pending": pending, "ready": ready, "review": review, "decision": decision}

    private = ["private A", "private B"]
    reports = [
        report("reconcile", pending=[reserved], blockers=private),
        report("reconcile", pending=[running, reserved], blockers=private[::-1]),
        report("reconcile", pending=[{**reserved, "task": "T005"}], blockers=private),
        report("inspect", blockers=private),
        report("inspect", blockers=private[::-1], pending=[running]),
        report("inspect", blockers=[*private, "private C"]),
        report("patch", patches=["one", "two"]),
        report("patch", patches=["two", "one"], ready=["T005"]),
        report("patch", patches=["three"]),
        report("review", review=[running]),
        report("review", review=[running], ready=["T005"]),
        report("review", review=[reserved]),
        report("assign", ready=["T003", "T002"]),
        report("assign", ready=["T002", "T003"]),
        report("assign", ready=["T004"]),
    ]
    events = list(notices(reports, quiet=True))
    assert [i for i, batch in enumerate(events) if batch] == [0, 2, 3, 5, 6, 8, 9, 11, 12, 14]
    assert "private" not in str(events) and FEATURE not in str(events)


def test_notification_watch_observes_grace_before_escalating_silence(tmp_path, monkeypatch):
    from alveo.orchestration import coordinator

    p = project(tmp_path)
    begin(p)
    clock = [0]

    def tick(_):
        clock[0] += 10
        assert clock[0] <= 40

    monkeypatch.setattr(
        coordinator, "time", type("Clock", (), {"sleep": tick, "monotonic": lambda: clock[0]})
    )
    reports = coordinator.observations(*p, FEATURE, watch=True, notify=True)
    alert = next(reports)
    assert clock[0] == 30
    assert alert["decision"]["owner_required"]
    assert alert["decision"]["action"] == "reconcile"
