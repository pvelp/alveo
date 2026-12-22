"""Run a real independent coordinator process against a disposable journal."""

import json
import subprocess
import sys
import time

import pytest
from test_balanced import call, configured, start
from test_foreground_coordinator import args, request, running
from test_team_chat import COORD


def invoke(p, command, body, *extra, code=0, executable=None):
    cmd = [executable] if executable else [sys.executable, "-I", "-m", "alveo"]
    proc = subprocess.run(
        [*cmd, *args(p), command, *extra],
        input=json.dumps(body),
        text=True,
        capture_output=True,
        cwd=p[0],
        timeout=15,
    )
    assert proc.returncode == code, (proc.stderr, proc.stdout)
    for private in (COORD, str(p[0]), str(p[1]), "app.py", "ALVEO-"):
        assert private not in proc.stdout + proc.stderr
    if not code:
        return json.loads(proc.stdout)


def wait(p, select, state):
    deadline = time.monotonic() + 12
    while True:
        response = invoke(p, "--status", select)
        if response["state"] == state and not response["active"]:
            assert not response["accepted"]
            return response
        assert time.monotonic() < deadline, response
        time.sleep(0.15)


def test_detach_wait_stop_restart_and_revoke(tmp_path):
    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    body = request(p, group)
    select = {"group": group, "coordinator": COORD}
    before = call(p)
    assert invoke(p, "--status", select)["state"] == "idle"
    assert invoke(p, "--detach", body, "--seconds", "25")["active"]
    try:
        # The launching CLI has exited. No stdin or hosting chat is alive.
        assert invoke(p, "--status", select)["active"]
        assert invoke(p, "--detach", body)["state"] == "already-running"
        assert call(p) == before
    finally:
        invoke(p, "--stop", select)
    wait(p, select, "stopped")
    assert call(p) == before
    assert invoke(p, "--detach", select, "--resume", "--seconds", "20")["active"]
    call(p, {"action": "revoke", **body})
    wait(p, select, "blocked")
    invoke(p, "--detach", body, code=2)
    assert not invoke(p, "--status", select)["active"]


def test_unknown_send_cannot_be_retried_in_background(tmp_path):
    p = configured(tmp_path)
    group, _ = start(p)
    before = call(p)
    body = request(p, group)
    select = {"group": group, "coordinator": COORD}
    invoke(p, "--detach", body)
    assert "Never resend" in wait(p, select, "reconcile")["next_action"]
    assert call(p) == before

    invoke(p, "--detach", {**body, "cursor": "0" * 64}, code=2)
    invoke(p, "--detach", body, "--seconds", "0", code=2)
    invoke(p, "--detach", body, "--stop", code=2)
    invoke(p, "--status", {**select, "approved": True}, code=2)
    assert call(p) == before


def test_restart_after_completed_check_leaves_review_for_host(tmp_path, monkeypatch):
    from test_balanced import change, result, runner
    from test_group_advance import advance

    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change())
    checks = runner(monkeypatch, "passed")
    assert call(p, advance(p, group))["step"] == "review"
    select = {"group": group, "coordinator": COORD}
    before = call(p)
    invoke(p, "--detach", select, "--resume")
    assert "original chat" in wait(p, select, "refresh")["next_action"]
    assert len(checks) == 1 and call(p) == before


def test_foreground_and_detached_share_one_slot_and_crash_is_visible(tmp_path):
    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    body = request(p, group)
    select = {"group": group, "coordinator": COORD}
    before = call(p)
    with subprocess.Popen(
        [sys.executable, "-I", "-m", "alveo", *args(p)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        cwd=p[0],
        start_new_session=True,
    ) as process:
        try:
            import selectors

            process.stdin.write(json.dumps(body))
            process.stdin.close()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(timeout=10)
            assert json.loads(process.stdout.readline())["state"] == "waiting"
            assert invoke(p, "--status", select)["active"]
            assert invoke(p, "--detach", body, "--seconds", "3")["state"] == "already-running"
        finally:
            if process.poll() is None:
                process.kill()
    wait(p, select, "reconcile")
    invoke(p, "--detach", select, "--resume", "--seconds", "1")
    wait(p, select, "expired")
    assert call(p) == before


@pytest.mark.parametrize("unrelated", [True, False])
def test_recover_only_matching_receipts_during_child_startup(tmp_path, monkeypatch, unrelated):
    from test_balanced import LATER, REVIEW, change, result, runner, thread

    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.foreground import Start, coordinate, watch

    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    checks = runner(monkeypatch, "passed")
    body = Start.model_validate(request(p, group))
    with chat_history(*p) as log:
        baseline = watch(log, replay(log), group)
    if unrelated:
        call(p, {"action": "observe", "thread": thread(p, REVIEW, LATER)})
    result(p, op, change())
    rows = list(coordinate(*p, body, baseline=baseline))
    assert rows[-1]["state"] == ("reconcile" if unrelated else "refresh")
    assert len(checks) == (0 if unrelated else 1)


@pytest.mark.parametrize("event", ["expired", "stale"])
def test_worker_stops_at_deadline_or_when_owner_changes_scope(tmp_path, event):
    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    body = request(p, group)
    select = {"group": group, "coordinator": COORD}
    invoke(p, "--detach", body, "--seconds", "2" if event == "expired" else "15")
    if event == "stale":
        (p[0] / "app.py").write_text("# owner edit")
    wait(p, select, event)
    assert request(p, group) == body


def test_installed_worker_stops_before_host_call(wheel_cli, tmp_path):
    p = configured(tmp_path)
    group, _ = start(p)
    before = call(p)
    invoke(p, "--detach", request(p, group), executable=wheel_cli)
    wait(p, {"group": group, "coordinator": COORD}, "reconcile")
    assert call(p) == before


def test_replaced_status_file_is_never_followed(tmp_path):
    p = configured(tmp_path)
    group, _ = start(p)
    select = {"group": group, "coordinator": COORD}
    invoke(p, "--detach", request(p, group))
    wait(p, select, "reconcile")
    (lease,) = p[1].glob(".runner-*")
    marker = tmp_path / "outside"
    marker.write_bytes(lease.read_bytes())
    marker.chmod(0o600)
    original = marker.read_bytes()
    lease.rename(tmp_path / "saved")
    lease.symlink_to(marker)
    invoke(p, "--status", select, code=2)
    invoke(p, "--detach", select, "--resume", code=2)
    assert marker.read_bytes() == original
