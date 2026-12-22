"""Resume the original chat's milestone without manual token selection."""

import json
import os
import subprocess

from test_balanced import (
    APPROVE,
    FIXED,
    LAST,
    LATER,
    REVISE,
    call,
    change,
    configured,
    result,
    roster,
    runner,
    start,
)
from test_chat_accept import combined
from test_foreground_coordinator import args, request, running
from test_milestone_delivery import FEATURE, begin, module, plan, project
from test_start import HOST
from test_team_chat import COORD, NEXT
from typer.testing import CliRunner

from alveo.bootstrap.start import StartRequest
from alveo.bootstrap.start import start as startup
from alveo.cli import app


def cycle(p, *, deny=False, flags=(), **body):
    out = CliRunner().invoke(
        app, [*args(p), "--chat", *flags], input=json.dumps({"coordinator": COORD, **body})
    )
    if deny:
        assert out.exit_code == 2 and "No such option" not in out.output, out.output
        assert COORD not in out.output and '"prompt"' not in out.output
        return
    assert out.exit_code == 0, (out.output, out.exception)
    item = json.loads(out.stdout)
    assert item["accepted"] is False
    return item


def deliver(p, group, refresh):
    assert refresh["state"] == "refresh" and not refresh.get("calls")
    assert refresh["group"] == group
    data = {"group": group, "cursor": refresh["cursor"], "threads": roster(p)}
    reserved = cycle(p, **data)
    assert reserved["state"] == "reserved"
    if refresh["step"] == "wave":
        assert reserved["wave"] == 2
    cycle(p, deny=True, **data)
    assert cycle(p)["state"] == "reconcile"
    return reserved["calls"][0]


def test_two_waves_and_one_owner_boundary(tmp_path, monkeypatch):
    p = project(tmp_path)
    (p[0] / ".specify/feature.json").write_text(json.dumps({"feature_directory": FEATURE}))

    def resume():
        return startup(*p, StartRequest(idea="Продолжай проект", host=HOST), chat=True)["handoff"]

    live = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        checks = runner(monkeypatch, "passed", "passed", "passed")
    route = resume()
    assert route["action"] == "preview-milestone" and route["approval_required"]
    cmd = {**plan(p), "feature": route["feature"], "waves": "auto"}
    preview = call(p, cmd)
    assert len(preview["waves"]) == 2 and preview["selection"]["more_work"]
    reservation = call(p, cmd, preview["digest"])
    g, first = reservation["group"], reservation["calls"][0]
    assert resume()["action"] == "reconcile"
    assert cycle(p)["state"] == "reconcile"
    running(p, first)
    assert cycle(p)["state"] == "waiting"
    result(p, first, module("base"), NEXT)
    assert resume()["action"] == "coordinate"
    review = cycle(p)
    assert review["step"] == "review" and review["wave"] == 1 and review["waves"] == 2
    result(p, deliver(p, g, review), APPROVE, LATER)
    assert resume()["action"] == "coordinate"
    wave = cycle(p)
    assert wave["step"] == "wave"
    second = deliver(p, g, wave)
    assert second["task"] == "T002" and "return 1" in second["args"]["prompt"]
    proposal = module("ext")
    proposal["files"][0]["content"] = (
        "from base import f as parent\ndef f():\n    return parent()\n"
    )
    result(p, second, proposal, FIXED)
    review = cycle(p)
    assert review["wave"] == 2
    result(p, deliver(p, g, review), APPROVE, LAST)
    for _ in range(2):
        patch = cycle(p)
        assert patch["state"] == "patch" and not patch.get("calls")
        assert "return parent" not in json.dumps(patch)
    if not live:
        assert len(checks) == 3
    assert not (p[0] / "base.py").exists()
    assert resume()["action"] == "patch"
    assert "[x]" not in (p[0] / FEATURE / "tasks.md").read_text()
    preview = combined(p)
    combined(p, "--approve-plan", preview["digest"])
    assert cycle(p)["state"] == "idle"


def test_stop_precedes_wave_reservation(tmp_path, monkeypatch):
    from alveo.orchestration import chat_cycle
    from alveo.orchestration.continuation import control
    from alveo.orchestration.foreground import Resume

    p = project(tmp_path)
    runner(monkeypatch, "passed")
    group, first = begin(p)
    result(p, first, module("base"), NEXT)
    result(p, deliver(p, group, cycle(p)), APPROVE, LATER)
    refresh = cycle(p)
    assert refresh["step"] == "wave"
    advance = chat_cycle.advance

    def stop_then_advance(*args, **kwargs):
        control(*p, Resume(coordinator=COORD, group=group), "stop")
        return advance(*args, **kwargs)

    monkeypatch.setattr(chat_cycle, "advance", stop_then_advance)
    stopped = cycle(p, group=group, cursor=refresh["cursor"], threads=roster(p))
    assert stopped["state"] == "stopped" and not call(p)["pending"]


def test_installed_cycle_can_reserve_once_after_client_restart(wheel_cli, tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    refresh = cycle(p)

    def restart(**extra):
        out = subprocess.run(
            [wheel_cli, *args(p), "--chat"],
            cwd=p[0],
            text=True,
            capture_output=True,
            timeout=30,
            check=True,
            input=json.dumps({"coordinator": COORD, **extra}),
            env={"HOME": str(tmp_path), "PATH": os.defpath, "UV_OFFLINE": "1"},
        )
        return json.loads(out.stdout)

    assert restart() == refresh
    reserved = restart(group=group, cursor=refresh["cursor"], threads=roster(p))
    assert reserved["state"] == "reserved" and len(reserved["calls"]) == 1
    assert restart()["state"] == "reconcile"


def test_stops_after_allowed_repair(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "failed")
    g, author = start(p)
    result(p, author, change(2))
    review = deliver(p, g, cycle(p))
    result(p, review, REVISE, LATER)
    repair = deliver(p, g, cycle(p))
    assert repair["args"]["threadId"] == author["args"]["threadId"]
    result(p, repair, change(), FIXED)
    assert cycle(p)["state"] == "exhausted"
    assert not call(p)["pending"]


def test_cycle_denies_stale_scope_and_unconfirmed_metadata(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    before = call(p)
    cycle(p, coordinator=NEXT, deny=True)
    cycle(p, threads=roster(p), deny=True)
    cycle(p, deny=True, flags=["--detach"])
    cycle(p, deny=True, flags=["--resume"])
    assert call(p) == before
    check = cycle(p)
    assert check["state"] == "refresh"
    cursor = check["cursor"]
    bad = roster(p)
    bad[0]["cwd"] = "/foreign"
    cycle(p, group=group, cursor=cursor, threads=bad, deny=True)
    cycle(p, group=group, cursor="0" * 64, threads=roster(p), deny=True)
    (p[0] / "app.py").write_text("owner edits")
    cycle(p, group=group, cursor=cursor, threads=roster(p), deny=True)
    assert not call(p)["pending"]


def test_revocation_disallows_stale_refresh(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    g, op = start(p)
    result(p, op, change())
    entry = cycle(p)
    call(p, {"action": "revoke", **request(p, g)})
    cycle(p, group=g, cursor=entry["cursor"], threads=roster(p), deny=True)
    assert cycle(p, group=g)["state"] == "blocked"
    assert not call(p)["pending"]


def test_ambiguous_grants_need_selection(tmp_path):
    from test_chat_delivery import SCOPE, SOURCE, TEST, setup_team
    from test_team_chat import approve

    p = setup_team(tmp_path, spec=True)
    (p[0] / "other.py").write_text(SOURCE)
    (p[0] / "test_other.py").write_text(TEST.replace("from app", "from other"))
    for task, role, scope, path in [
        ("T001", "backend", SCOPE, "app.py"),
        ("T002", "architect", {"editable": ["other.py"], "context": ["test_other.py"]}, "other.py"),
    ]:
        reserved = approve(
            p,
            {
                "action": "assign",
                "mode": "balanced",
                "threads": roster(p),
                "feature": FEATURE,
                "assigned": {task: role},
                "code": {task: scope},
            },
        )
        result(p, reserved["calls"][0], change(path=path))
    before = call(p)
    assert len(before["groups"]) == 2
    assert cycle(p) == {"state": "select", "accepted": False}
    entry = startup(*p, StartRequest(idea="Continue", host=HOST), chat=True, feature=FEATURE)
    assert entry["handoff"]["action"] == "select"
    assert entry["handoff"]["approval_required"]
    assert entry["status"]["decision"]["action"] == "select"
    from test_coordinator import run

    assert "group" in entry["next_action"]
    assert entry["next_action"] in run(p, "--feature", FEATURE)
    assert call(p) == before


def test_dependent_wave_waits_for_fresh_idle_roster_without_losing_grant(tmp_path, monkeypatch):
    from test_milestone_delivery import verify

    p = project(tmp_path)
    checks = runner(monkeypatch, "passed")
    group, first = begin(p)
    verify(p, group, first, "base", NEXT, LATER)
    refresh = cycle(p)
    assert refresh["step"] == "wave"
    before = call(p)
    busy = roster(p)
    busy[0]["status"] = "active"
    for _ in range(2):
        wait = cycle(p, group=group, cursor=refresh["cursor"], threads=busy)
        assert wait["state"] == "wait" and wait["step"] == "wave"
        assert not wait.get("calls") and wait["cursor"] == refresh["cursor"]
        assert call(p) == before
    assert deliver(p, group, cycle(p))["task"] == "T002"
    assert len(checks) == 1


def test_resume_never_continues_another_feature_or_revoked_work(tmp_path):
    import shutil

    from test_coordinator import view

    p = project(tmp_path)
    other = "specs/002-docs"
    shutil.copytree(p[0] / FEATURE, p[0] / other)
    group, op = begin(p)
    goal = StartRequest(idea="Continue", host=HOST)

    def resume(feature):
        before = call(p)
        entry = startup(*p, goal, chat=True, feature=feature)
        assert not entry["changed"] and not entry["task_sent"]
        assert group not in str(entry) and call(p) == before
        assert entry["status"]["decision"] == view(p, "--feature", feature, "--decisions")
        return entry["handoff"]["action"]

    assert resume(FEATURE) == "reconcile"
    running(p, op)
    assert resume(FEATURE) == "coordinate"
    assert resume(other) == "select"
    assert cycle(p)["state"] == "waiting"
    result(p, op, module("base"))
    assert resume(other) == "select"
    assert resume(FEATURE) == "coordinate"
    call(p, {"action": "revoke", **request(p, group)})
    assert resume(FEATURE) == "inspect"
    assert cycle(p)["state"] == "idle"


def test_host_outage_completes_independent_checks_then_requires_fresh_observations(
    tmp_path, monkeypatch
):
    from test_balanced import pair, setup_team

    p = setup_team(tmp_path, spec=True)
    checks = runner(monkeypatch, "passed", "passed", "passed")
    group, first, second = pair(p)
    for _ in range(2):
        wait = cycle(p, group=group, host_unavailable=True)
        assert wait["state"] == "wait" and wait["reason"] == "host-unavailable"
        assert not wait.get("calls") and "cursor" not in wait
        assert not call(p)["pending"] and len(checks) == 2
    for op, turn in ((first, LATER), (second, FIXED)):
        refresh = cycle(p, group=group)
        assert refresh["step"] == "review"
        cycle(
            p,
            group=group,
            host_unavailable=True,
            threads=roster(p),
            cursor=refresh["cursor"],
            deny=True,
        )
        review = deliver(p, group, refresh)
        assert review["task"] == op["task"]
        before = call(p)
        assert cycle(p, host_unavailable=True)["state"] == "reconcile"
        assert call(p) == before
        result(p, review, APPROVE, turn)
    assert cycle(p, host_unavailable=True)["state"] == "patch"
    assert len(checks) == 3


def test_outage_never_retries_an_observed_call_or_crosses_a_revocation(tmp_path):
    p = configured(tmp_path)
    group, op = start(p)
    running(p, op)
    before = call(p)
    offline = cycle(p, host_unavailable=True)
    assert offline["state"] == "reconcile" and not offline.get("calls")
    assert cycle(p)["state"] == "waiting" and call(p) == before
    result(p, op, change())
    call(p, {"action": "revoke", **request(p, group)})
    assert cycle(p, group=group, host_unavailable=True)["state"] == "blocked"
