"""Operation-local checks through the real Balanced coordinator and private journal."""

from threading import Barrier, BrokenBarrierError, Event
from time import perf_counter_ns

import pytest
from test_balanced import (
    APPROVE,
    LATER,
    advance,
    call,
    change,
    configured,
    pair,
    result,
    runner,
    setup_team,
    start,
)
from test_group_advance import advance as auto
from test_team_chat import COORD

from alveo.orchestration import balanced, batch_selection, chat_delivery
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.chat_protocol import Next
from alveo.orchestration.chat_session import Session, request
from alveo.orchestration.project_chats import coordinate
from alveo.providers.runtimes import chat_code, testbox


@pytest.mark.parametrize("stage", ["review", "repair"])
def test_reply_reads_source_once_and_detects_next_edit(tmp_path, monkeypatch, stage):
    p = configured(tmp_path)
    runner(monkeypatch, "passed" if stage == "review" else "failed")
    group, op = start(p)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (followup,) = advance(p, group, op, stage)["calls"]
    snapshot = chat_code.snapshot
    reads = []

    def measured(root, scope):
        reads.append(scope.targets)
        return snapshot(root, scope)

    monkeypatch.setattr(chat_code, "snapshot", measured)
    reply = result(p, followup, APPROVE if stage == "review" else change(), LATER)
    assert reply["state"] == ("approve" if stage == "review" else "proposed")
    assert reads == [("app.py",)]
    (p[0] / "app.py").write_text("# changed between steps")
    call(p, auto(p, group), deny=True)
    assert reads == [("app.py",), ("app.py",)]


def test_advance_replays_each_locked_history_once(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    replay = chat_delivery.replay
    logs = []

    def measured(log):
        logs.append(log)
        return replay(log)

    monkeypatch.setattr(chat_delivery, "replay", measured)
    assert call(p, auto(p, group))["state"] == "refresh"
    assert logs and len(set(logs)) == len(logs)


@pytest.mark.parametrize("drift", [False, True])
def test_single_final_validation_after_runner_returns(tmp_path, monkeypatch, drift):
    p = configured(tmp_path)
    runner(monkeypatch)
    group, op = start(p)
    result(p, op, change())
    snapshot = chat_code.snapshot
    reads = []

    def measured(root, scope):
        reads.append(scope.targets)
        return snapshot(root, scope)

    def run(files, profile, *, current):
        current()
        monkeypatch.setattr(chat_code, "snapshot", measured)
        if drift:
            (p[0] / "test_app.py").write_text("# edited during test")
        return {"status": "passed", "tests": 1}

    monkeypatch.setattr(testbox, "run_tests", run)
    advance(p, group, op, "test", deny=drift)
    assert call(p)["code"][op["token"]]["next"] == ("blocked" if drift else "review")
    assert reads == [("app.py",)]


def test_group_revalidates_one_policy_and_binds_both_tasks(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    group, first, second = pair(p)
    policies = []
    policy = batch_selection._policy

    def measured(root, **kwargs):
        policies.append(root)
        return policy(root, **kwargs)

    monkeypatch.setattr(batch_selection, "_policy", measured)
    with chat_history(*p) as log:
        checked = balanced.recheck(log, p[1], chat_delivery.replay(log), group)
    assert policies == [p[0]]
    assert list(checked.revisions) == [first["token"], second["token"]]
    assert checked.revisions[second["token"]].objective == b"Test contract in tests/run.py"
    (p[0] / "other.py").write_text("# stale peer")
    with chat_history(*p) as log, pytest.raises(ValueError, match="changed"):
        balanced.recheck(log, p[1], chat_delivery.replay(log), group)
    assert policies == [p[0], p[0]]


def test_parallel_validation_keeps_each_proposal_in_its_own_scope(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    group, first, second = pair(p)
    snapshot = chat_code.snapshot
    ready = Barrier(2, timeout=3)

    def overlap(root, scope):
        try:
            ready.wait()
        except BrokenBarrierError:
            pytest.fail("The independent source checks did not overlap")
        return snapshot(root, scope)

    monkeypatch.setattr(chat_code, "snapshot", overlap)
    with chat_history(*p) as log:
        checked = balanced.recheck(log, p[1], chat_delivery.replay(log), group)
    a, b = checked.revisions[first["token"]], checked.revisions[second["token"]]
    assert set(a.files) == {"app.py", "test_app.py"}
    assert set(b.files) == {"other.py", "test_other.py"}
    assert set(a.changes) == {"app.py"} and set(b.changes) == {"other.py"}


@pytest.mark.parametrize("both", [False, True])
def test_failed_checks_block_reservation_in_task_order(tmp_path, monkeypatch, both):
    p = setup_team(tmp_path, spec=True)
    group, first, _ = pair(p)
    before = call(p)
    snapshot = chat_code.snapshot
    second_checked = Event()

    def fail_peer(root, scope):
        if scope.targets == ("other.py",):
            second_checked.set()
            raise ValueError("Second task failed")
        assert second_checked.wait(3), "First task finished before the second even started"
        if both:
            raise ValueError("First task failed")
        return snapshot(root, scope)

    monkeypatch.setattr(chat_code, "snapshot", fail_peer)
    monkeypatch.setattr(testbox, "preflight", lambda *_: pytest.fail("unexpected preflight"))
    command = Next(action="next", coordinator=COORD, group=group, token=first["token"], step="test")
    with pytest.raises(ValueError, match="First task failed" if both else "Second task failed"):
        coordinate(*p, command)
    assert call(p) == before


def test_execution_measures_checks_and_replay_only_on_request(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    times = {}
    with request(Session(), times):
        started = perf_counter_ns()
        receipt = advance(p, group, op, "test")
        elapsed = perf_counter_ns() - started
    assert receipt["state"] == "passed" and "timings_ns" not in receipt
    assert 0 < times.get("checks", 0) <= elapsed
    assert 0 < times.get("replay", 0) <= elapsed
