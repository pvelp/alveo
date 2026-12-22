"""Owner-scoped author turns and extra local checks in a real Balanced journal."""

import pytest
from test_balanced import (
    APPROVE,
    LATER,
    REQUEST,
    REVIEW,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
)
from test_team_chat import COORD, DEV, approve


def assignment(p, **extra):
    return {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}, **extra}


def test_only_explicit_approval_enables_one_local_author_turn(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed", "passed")
    body = assignment(p, coordinator_author=True)
    old = call(p, assignment(p))
    assert old["calls"][0]["args"]["threadId"] == DEV
    call(p, body, old["digest"], deny=True)
    started = approve(p, body)
    group = started["group"]
    (op,) = started["calls"]
    assert op["args"]["threadId"] == COORD
    assert op["tool"] == "propose_in_coordinator"
    assert started["operation"]["grant"]["coordinator_author"]
    assert "Keep this role" not in op["args"]["prompt"]
    spoof = {**op, "args": {**op["args"], "threadId": DEV}}
    result(p, spoof, change(), deny=True)
    result(p, op, change())
    result(p, op, change(), deny=True)
    advance(p, group, op, "review", deny=True)
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    assert review["args"]["threadId"] == REVIEW
    result(p, {**review, "args": op["args"]}, APPROVE, LATER, deny=True)
    result(p, review, APPROVE, LATER)
    patch = call(p, {**integrate(op), "group": group})
    assert patch["patch"] and not patch["accepted"] and len(runs) == 2
    assert call(p)["members"]["backend"] == DEV


@pytest.mark.parametrize("reason", ["risk", "override"])
def test_worker_fallback(tmp_path, reason):
    p = configured(tmp_path)
    body = assignment(p, coordinator_author=True)
    if reason == "risk":
        (p[0] / REQUEST).write_text("Adjust payment rounding")
    else:
        body["code"][REQUEST] = {"editable": ["app.py", "test_app.py"]}
    plan = call(p, body)
    assert plan["calls"][0]["args"]["threadId"] == DEV
    assert "coordinator_author" not in plan["operation"]["grant"]


def test_repair_stays_on_original_coordinator(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "failed", "passed", "passed")
    started = approve(p, assignment(p, coordinator_author=True))
    group = started["group"]
    (op,) = started["calls"]
    result(p, op, change(2))
    advance(p, group, op, "test")
    (repair,) = advance(p, group, op, "repair")["calls"]
    assert repair["args"]["threadId"] == COORD
    assert repair["tool"] == "propose_in_coordinator"
    result(p, repair, change(), LATER)
    advance(p, group, repair, "test")
    (review,) = advance(p, group, repair, "review")["calls"]
    result(p, review, APPROVE)
    assert call(p, {**integrate(repair), "group": group})["patch"]


def test_coordinator_cycle_uses_isolated_author_again_and_owner_boundary(tmp_path, monkeypatch):
    from test_chat_accept import invoke
    from test_chat_cycle import cycle, deliver

    p = configured(tmp_path)
    runner(monkeypatch, "failed", "passed", "passed")
    started = approve(p, assignment(p, coordinator_author=True))
    group = started["group"]
    (op,) = started["calls"]
    result(p, op, change(2))
    refresh = cycle(p)
    assert refresh["role"] == "coordinator"
    repair = deliver(p, group, refresh)
    assert repair["tool"] == "propose_in_coordinator"
    result(p, repair, change(), LATER)
    review = deliver(p, group, cycle(p))
    result(p, review, APPROVE)
    assert cycle(p)["state"] == "patch"
    assert invoke(p)["state"] == "preview"


def test_invalid_local_grant_or_unsolicited_mutation_evidence_rejected(tmp_path, monkeypatch):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Board, Claim, Execution

    p = configured(tmp_path)
    started = approve(p, assignment(p))
    claim = Claim.model_validate(started["operation"])
    for fields in (
        {"coordinator_author": True},
        {"mutation_checks": True},
        {"mutation_profile": "a" * 64},
    ):
        with pytest.raises(ValueError):
            Board().apply(claim.model_copy(update={"grant": claim.grant.model_copy(update=fields)}))
    (op,) = started["calls"]
    result(p, op, change())
    runner(monkeypatch, "passed")
    event = advance(p, started["group"], op, "test")
    with chat_history(*p) as log:
        board = replay(log)
    test = board.attempts[op["token"]].test
    assert isinstance(test, Execution) and event["state"] == "passed"
    with pytest.raises(ValueError):
        board.apply(test.model_copy(update={"mutations": []}))


def test_local_author_does_not_initialize_or_credit_the_bound_worker(tmp_path):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_strategy import introduction
    from alveo.orchestration.worker_quality import quality

    p = configured(tmp_path)
    started = approve(p, assignment(p, coordinator_author=True))
    result(p, started["calls"][0], change())
    with chat_history(*p) as log:
        board = replay(log)
    assert introduction(board, "backend")
    assert [g["role"] for g in quality(*p, None)["groups"]] == ["coordinator"]


def test_wait_for_local_author_turn_and_resume(tmp_path, monkeypatch):
    from test_chat_cycle import cycle
    from test_foreground_coordinator import drive, request
    from test_team_chat import NEXT, thread

    p = configured(tmp_path)
    started = approve(p, assignment(p, coordinator_author=True))
    (op,) = started["calls"]
    call(p, {"action": "observe", "thread": thread(p, COORD, NEXT, "active"), "token": op["token"]})
    assert cycle(p)["state"] == "waiting"
    runner(monkeypatch, "passed")
    monkeypatch.setattr("alveo.orchestration.foreground.sleep", lambda _: result(p, op, change()))
    assert [r["state"] for r in drive(p, request(p, started["group"]))] == ["waiting", "refresh"]
