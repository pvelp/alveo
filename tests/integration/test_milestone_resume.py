"""Re-enter a specific grant without storing a mutable cursor outside the journal."""

import json
import os

from test_balanced import APPROVE, FIXED, LAST, LATER, result, runner
from test_foreground_coordinator import args, request
from test_group_advance import advance
from test_milestone_delivery import begin, module, project
from test_team_chat import COORD, NEXT, call
from typer.testing import CliRunner

from alveo.cli import app


def resume(p, group, deny=False, **fields):
    body = {"coordinator": COORD, "group": group, **fields}
    output = CliRunner().invoke(app, [*args(p), "--resume"], input=json.dumps(body))
    assert output.exit_code == (2 if deny else 0), (output.output, output.exception)
    assert "No such option" not in output.output
    assert all(value not in output.output for value in (COORD, group, str(p[0]), "base.py"))
    if not deny:
        return json.loads(output.stdout)


def test_resume_milestone_from_durable_receipts_at_each_host_boundary(tmp_path, monkeypatch):
    p = project(tmp_path)
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        checks = runner(monkeypatch, "passed", "passed", "passed")
    group, op = begin(p)
    for wave, name, turn, verdict in [(1, "base", NEXT, LATER), (2, "ext", FIXED, LAST)]:
        before = call(p)
        assert resume(p, group)["state"] == "reconcile"
        assert call(p) == before
        result(p, op, module(name), turn)
        status = resume(p, group)
        assert status["wave"] == wave and status["waves"] == 2
        assert status["step"] == "review" and status["accepted"] is False
        assert resume(p, group) == status
        (review,) = call(p, advance(p, group, refresh=True))["calls"]
        assert review["role"] == "quality-reviewer"
        assert resume(p, group)["state"] == "reconcile"
        result(p, review, APPROVE, verdict)
        if wave == 1:
            assert resume(p, group)["step"] == "wave"
            (op,) = call(p, advance(p, group, refresh=True))["calls"]
    assert resume(p, group)["state"] == "patch"
    assert resume(p, group)["state"] == "patch"
    assert not (p[0] / "base.py").exists()
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        assert len(checks) == 3


def test_resume_rejects_stale_identity_and_cannot_replay_a_test(tmp_path, monkeypatch):
    p = project(tmp_path)
    group, op = begin(p)
    resume(p, group, deny=True, coordinator=NEXT)
    resume(p, group, deny=True, cursor="a" * 64)
    resume(p, group, deny=True, threads=[])
    result(p, op, module("base"), NEXT)
    runner(monkeypatch)
    calls = []

    def interrupted(*args):
        calls.append(True)
        raise KeyboardInterrupt

    monkeypatch.setattr("alveo.orchestration.chat_delivery.execute", interrupted)
    output = CliRunner().invoke(
        app, [*args(p), "--resume"], input=json.dumps({"coordinator": COORD, "group": group})
    )
    assert output.exit_code == 130
    assert resume(p, group)["state"] == "reconcile"
    assert calls == [True]
    call(p, {"action": "revoke", **request(p, group)})
    assert resume(p, group)["state"] == "blocked"


def test_changed_later_scope_stops_before_requesting_a_host_refresh(tmp_path, monkeypatch):
    from test_milestone_delivery import verify

    p = project(tmp_path)
    runner(monkeypatch, "passed")
    group, op = begin(p)
    verify(p, group, op, "base", NEXT, LATER)
    (p[0] / "ext.py").write_text("private owner data")
    assert resume(p, group)["state"] == "stale"
    assert not call(p)["pending"]
