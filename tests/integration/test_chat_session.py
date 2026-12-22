"""One real coordinator process, no provider or test runner needed."""

import json
import select
import subprocess
import sys
from contextlib import contextmanager
from time import perf_counter_ns

import pytest
from test_team_chat import ROSTER, call, site
from typer.testing import CliRunner

from alveo.cli import app

STATUS = {"action": "status"}


def args(paths):
    return ["team", "chat", "--root", str(paths[0]), "--store", str(paths[1]), "--session"]


def line(command, **options):
    return json.dumps({"command": command, **options}) + "\n"


def launcher():
    return [sys.executable, "-I", "-c", "from alveo.cli import main; main()"]


@contextmanager
def process(paths):
    with subprocess.Popen(
        [*launcher(), *args(paths)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            yield child
        finally:
            child.stdin.close()
            child.wait(timeout=15)


def exchange(child, command, **options):
    child.stdin.write(line(command, **options))
    child.stdin.flush()
    assert select.select([child.stdout], [], [], 15)[0], "Missing session receipt"
    reply = child.stdout.readline()
    assert reply, child.stderr.read()
    return json.loads(reply)


def test_same_session_real_read_preview_commit_and_no_approval_reuse(tmp_path):
    paths = site(tmp_path)
    expected = call(paths)
    plan = call(paths, ROSTER)
    with process(paths) as child:
        assert exchange(child, STATUS) == {"result": expected}
        assert exchange(child, ROSTER) == {"result": plan}
        assert exchange(child, ROSTER) == {"result": plan}
        assert call(paths) == expected
        receipt = exchange(child, ROSTER, approve_plan=plan["digest"], timings=True)
        assert 0 < receipt["timings_ns"]["journal_append"] <= receipt["timings_ns"]["total"]
        accepted = receipt["result"]
        assert accepted["state"] == "reserved"
        assert exchange(child, STATUS)["result"] == call(paths)
        assert call(paths)["pending"]
    assert child.returncode == 0


def test_session_uses_fresh_journal_after_another_host_commits(tmp_path):
    paths = site(tmp_path)
    with process(paths) as child:
        plan = exchange(child, ROSTER)["result"]
        call(paths, ROSTER, plan["digest"])
        changed = call(paths)
        assert exchange(child, STATUS)["result"] == changed
        child.stdin.write(line(ROSTER, approve_plan=plan["digest"]))
        child.stdin.flush()
        assert child.wait(timeout=15) == 2
        assert not child.stdout.read()
        assert call(paths) == changed


def test_replacement_during_session_closes_without_writes(tmp_path):
    paths = site(tmp_path)
    with process(paths) as child:
        plan = exchange(child, ROSTER)["result"]
        store = paths[1]
        store.rename(tmp_path / "moved")
        store.mkdir(mode=0o700)
        child.stdin.write(line(STATUS))
        child.stdin.flush()
        assert child.wait(timeout=15) == 2
        assert not child.stdout.read()
        assert plan["digest"] not in child.stderr.read()
        assert not list(store.iterdir())


@pytest.mark.parametrize(
    "bad",
    [
        line(STATUS).strip(),
        '{"command":{"action":"status"},"command":{}}\n',
        line(STATUS, root="/tmp/secret"),
        line(STATUS, approve_plan="0" * 64),
        line(STATUS, timings=1),
        line(STATUS, cycle={}),
        json.dumps({"cycle": {}, "approve_plan": "a" * 64}) + "\n",
        json.dumps({"cycle": {}}) + " " * 65536 + "\n",
        line(ROSTER, approve_plan="1" * 64),
        " " * 524289 + "\n",
        line({"action": "invalid", "token": "secret"}),
    ],
)
def test_bad_request_stops_stream_before_later_frames(tmp_path, bad):
    paths = site(tmp_path)
    result = CliRunner().invoke(
        app, args(paths), input=bad + (line(STATUS) if bad.endswith("\n") else "")
    )
    assert result.exit_code == 2 and not result.stdout
    assert "secret" not in result.stderr
    assert not call(paths)["pending"]


def test_session_options_are_per_request(tmp_path):
    paths = site(tmp_path)
    for flags in (["--status"], ["--approve-plan", "0" * 64]):
        r = CliRunner().invoke(app, args(paths) + flags, input=line(STATUS))
        assert r.exit_code == 2 and not r.stdout
    with process(paths) as child:
        started = perf_counter_ns()
        measured = exchange(child, STATUS, timings=True)
        elapsed = perf_counter_ns() - started
        timings = measured.pop("timings_ns")
        assert 0 < timings["history"] <= timings["coordinate"] <= timings["total"] <= elapsed
        assert timings["decode"] > 0
        assert all(type(v) is int for v in timings.values())
        assert measured == exchange(child, STATUS)
        assert "journal_append" not in timings
        assert set(timings) <= {"decode", "validate", "history", "coordinate", "replay", "total"}


def _check_budget(cold, warm):
    """Relative budget absorbs runner speed. Median absorbs single scheduling stalls."""
    from statistics import median

    assert len(cold) >= 3 and len(warm) >= 7
    assert 0 < median(warm) < median(cold) * 0.5, (cold, warm)


def test_latency_gate_detects_restarting_for_every_request():
    with pytest.raises(AssertionError):
        _check_budget([100, 100, 110], [100, 93, 120, 101, 100, 102, 125])


def test_repeated_status_budget(tmp_path):
    paths = site(tmp_path)
    expected = call(paths)
    cold = []
    warm = []
    with process(paths) as child:
        assert exchange(child, STATUS)["result"] == expected
        for _ in range(3):
            start = perf_counter_ns()
            result = subprocess.run(
                [*launcher(), *args(paths)[:-1], "--status"],
                capture_output=True,
                check=True,
                timeout=30,
            )
            cold.append(perf_counter_ns() - start)
            assert json.loads(result.stdout) == expected
            for _ in range(3):
                start = perf_counter_ns()
                assert exchange(child, STATUS)["result"] == expected
                warm.append(perf_counter_ns() - start)
    _check_budget(cold, warm)


def test_cycle_in_same_pipe_preserves_refresh_and_owner_gate(tmp_path, monkeypatch):
    from test_balanced import change, configured, result, roster, runner, start
    from test_team_chat import COORD

    paths = configured(tmp_path)
    group, op = start(paths)
    result(paths, op, change())
    checks = runner(monkeypatch, "passed")

    def cycle(**kwargs):
        frame = {"cycle": {"coordinator": COORD, "group": group, **kwargs}}
        r = CliRunner().invoke(app, args(paths), input=line(STATUS) + json.dumps(frame) + "\n")
        assert r.exit_code == 0, r.stderr
        return json.loads(r.stdout.splitlines()[1])["result"]

    first = cycle()
    assert first["state"] == "refresh" and first["step"] == "review" and len(checks) == 1
    assert cycle(host_unavailable=True)["state"] == "wait"
    response = cycle(cursor=first["cursor"], threads=roster(paths))
    assert response["state"] == "reserved" and not response["accepted"] and len(checks) == 1
    assert cycle()["state"] == "reconcile"


def test_replaced_project_directory_cannot_reuse_session(tmp_path):
    paths = site(tmp_path)
    with process(paths) as child:
        exchange(child, STATUS)
        root = paths[0]
        prior = tmp_path / "prior"
        root.rename(prior)
        root.mkdir()
        (prior / ".alveo").rename(root / ".alveo")
        (prior / "change.md").rename(root / "change.md")
        child.stdin.write(line(STATUS))
        child.stdin.flush()
        child.stdin.close()
        assert child.wait(timeout=15) == 2
