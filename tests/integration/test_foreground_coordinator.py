"""One explicit local coordinator, no host access or speculative redispatch."""

import json

import pytest
from test_balanced import (
    APPROVE,
    DEV,
    LATER,
    REVIEW,
    SOURCE,
    call,
    change,
    configured,
    result,
    runner,
    start,
    thread,
)
from test_group_advance import advance
from test_team_chat import COORD, NEXT
from typer.testing import CliRunner

from alveo.cli import app


def request(p, group):
    return {"coordinator": COORD, "group": group, "cursor": call(p)["groups"][group]["cursor"]}


def args(p):
    return ["team", "coordinate", "--root", str(p[0]), "--store", str(p[1])]


def drive(p, body, *, code=0):
    output = CliRunner().invoke(app, args(p), input=json.dumps(body))
    assert output.exit_code == code, (output.output, output.exception)
    assert "No such command" not in output.output
    for private in (COORD, DEV, REVIEW, str(p[0]), str(p[1]), "app.py", "return 1", "ALVEO-"):
        assert private not in output.output
    return [json.loads(line) for line in output.stdout.splitlines()]


def running(p, op):
    call(p, {"action": "observe", "thread": thread(p, DEV, NEXT, "active"), "token": op["token"]})


def test_unconfirmed_reservation_returns_for_reconciliation_even_on_restart(tmp_path):
    p = configured(tmp_path)
    group, _ = start(p)
    before = call(p)
    for _ in range(2):
        assert drive(p, request(p, group)) == [{"state": "reconcile", "accepted": False}]
    assert call(p) == before


def test_foreground_waits_for_receipt_and_drives_only_local_steps(tmp_path, monkeypatch):
    p = configured(tmp_path)
    group, author = start(p)
    running(p, author)
    checks = runner(monkeypatch, "passed", "passed")
    ticks = []

    def finish(seconds):
        assert seconds > 0 and len(ticks) < 2
        ticks.append(seconds)
        if len(ticks) == 2:
            result(p, author, change())

    monkeypatch.setattr("alveo.orchestration.foreground.sleep", finish)
    original = request(p, group)
    assert drive(p, original) == [
        {"state": "waiting", "running": 1, "accepted": False},
        {"state": "refresh", "step": "review", "role": "quality-reviewer", "accepted": False},
    ]
    assert len(checks) == 1 and not call(p)["pending"]
    assert drive(p, original, code=2) == []
    assert drive(p, request(p, group))[0]["state"] == "refresh"
    assert len(checks) == 1
    (review,) = call(p, advance(p, group, refresh=True))["calls"]
    result(p, review, APPROVE, LATER)
    for _ in range(2):
        assert drive(p, request(p, group)) == [{"state": "patch", "accepted": False}]
    assert len(checks) == 2 and (p[0] / "app.py").read_text() == SOURCE


@pytest.mark.parametrize("event", ["stop", "revoke", "stale", "unrelated"])
def test_observation_stops_before_new_effects(tmp_path, monkeypatch, event):
    p = configured(tmp_path)
    group, author = start(p)
    running(p, author)
    checks = runner(monkeypatch)
    before = call(p)
    ticks = []

    def interrupt(seconds):
        assert not ticks
        ticks.append(seconds)
        if event == "stop":
            raise KeyboardInterrupt
        if event == "revoke":
            call(p, {"action": "revoke", **request(p, group)})
        elif event == "stale":
            (p[0] / "app.py").write_text("# owner edit")
        else:
            call(p, {"action": "observe", "thread": thread(p, REVIEW, LATER)})
            result(p, author, change())

    monkeypatch.setattr("alveo.orchestration.foreground.sleep", interrupt)
    rows = drive(p, request(p, group), code=130 if event == "stop" else 0)
    assert rows[0]["state"] == "waiting"
    expected = {
        "stop": "interrupted",
        "revoke": "blocked",
        "stale": "stale",
        "unrelated": "reconcile",
    }
    assert rows[-1] == {"state": expected[event], "accepted": False}
    assert not checks
    if event == "stop":
        assert call(p) == before
    if event == "revoke":
        assert drive(p, request(p, group)) == [{"state": "blocked", "accepted": False}]


def test_interrupted_local_check_is_never_replayed(tmp_path, monkeypatch):
    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change())
    runner(monkeypatch)
    attempts = []

    def stop(*args):
        attempts.append(1)
        raise KeyboardInterrupt

    monkeypatch.setattr("alveo.orchestration.chat_delivery.execute", stop)
    assert drive(p, request(p, group), code=130)[0]["state"] == "interrupted"
    assert drive(p, request(p, group))[0]["state"] == "reconcile"
    assert attempts == [1]


@pytest.mark.parametrize(
    "change_request",
    [
        {"coordinator": NEXT},
        {"group": "ALVEO-" + "0" * 24},
        {"cursor": "0" * 64},
        {"threads": []},
        {"action": "assign"},
        {"approved": True},
    ],
)
def test_start_never_accepts_foreign_or_expanded_input(tmp_path, monkeypatch, change_request):
    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change())
    before = call(p)
    checks = runner(monkeypatch)
    assert drive(p, {**request(p, group), **change_request}, code=2) == []
    assert call(p) == before and not checks


def test_installed_foreground_command_stops_at_uncertain_delivery(
    tmp_path, wheel_cli, installed_command
):
    p = configured(tmp_path)
    group, _ = start(p)
    text = installed_command(wheel_cli, *args(p), answers=json.dumps(request(p, group)))
    assert json.loads(text) == {"state": "reconcile", "accepted": False}


def test_installed_process_takes_sigint_then_honors_durable_revocation(tmp_path, wheel_cli):
    import selectors
    import signal
    import subprocess

    p = configured(tmp_path)
    group, author = start(p)
    running(p, author)
    before = call(p)
    for revoke in (False, True):
        start_data = request(p, group)
        with subprocess.Popen(
            [wheel_cli, *args(p)],
            cwd=tmp_path,
            env={"HOME": str(tmp_path), "PATH": str(wheel_cli.parent)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        ) as process:
            try:
                process.stdin.write(json.dumps(start_data))
                process.stdin.close()
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    assert selector.select(timeout=15), "No initial foreground progress"
                assert json.loads(process.stdout.readline())["state"] == "waiting"
                if revoke:
                    call(p, {"action": "revoke", **start_data})
                else:
                    process.send_signal(signal.SIGINT)
                assert process.wait(timeout=10) == (0 if revoke else 130)
                expected = "blocked" if revoke else "interrupted"
                assert json.loads(process.stdout.read()) == {"state": expected, "accepted": False}
                assert not process.stderr.read()
            finally:
                if process.poll() is None:
                    process.kill()
        if not revoke:
            assert call(p) == before
    assert drive(p, request(p, group)) == [{"state": "blocked", "accepted": False}]


def test_wait_stops_on_changed_later_milestone_scope(tmp_path, monkeypatch):
    from test_milestone_delivery import begin, project

    p = project(tmp_path)
    group, op = begin(p)
    call(
        p,
        {
            "action": "observe",
            "thread": thread(p, op["args"]["threadId"], NEXT, "active"),
            "token": op["token"],
        },
    )
    checks = runner(monkeypatch)
    ticks = []

    def edit_later(seconds):
        assert not ticks, "Continuing to wait after a milestone input changed"
        ticks.append(seconds)
        (p[0] / "ext.py").write_text("# owner edit")

    monkeypatch.setattr("alveo.orchestration.foreground.sleep", edit_later)
    rows = drive(p, request(p, group))
    assert [row["state"] for row in rows] == ["waiting", "stale"]
    from test_chat_cycle import cycle
    from test_coordinator import view

    assert cycle(p)["state"] == "reconcile"
    assert view(p)["decision"]["action"] == "inspect"
    assert not checks


@pytest.mark.parametrize("offset", [-60, 310])
def test_foreground_observer_returns_to_chat_when_clock_is_uncertain_or_overdue(
    tmp_path, monkeypatch, offset
):
    from datetime import UTC, datetime, timedelta

    from test_chat_cycle import cycle
    from test_coordinator import view

    from alveo.orchestration import coordinator

    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    before = call(p)
    now = datetime.now(UTC)
    observations = iter([now, now + timedelta(seconds=offset)])
    monkeypatch.setattr(coordinator, "_observed_at", lambda: next(observations))
    waits = []

    def tick(seconds):
        assert not waits, "Polling must stop when the watch window expires"
        waits.append(seconds)

    monkeypatch.setattr("alveo.orchestration.foreground.sleep", tick)
    assert drive(p, request(p, group)) == [
        {"state": "waiting", "running": 1, "accepted": False},
        {"state": "reconcile", "accepted": False},
    ]
    monkeypatch.setattr(coordinator, "_observed_at", lambda: now + timedelta(seconds=offset))
    assert view(p)["decision"]["action"] == cycle(p)["state"] == "reconcile"
    assert call(p) == before
