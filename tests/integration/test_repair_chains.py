"""Balanced continuation across independent CLI invocations and journal replay."""

import hashlib
from copy import deepcopy
from uuid import UUID

import pytest
from test_balanced import (
    APPROVE,
    DEV,
    FIXED,
    LAST,
    LATER,
    REVIEW,
    REVISE,
    SOURCE,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
    start,
)
from test_chat_accept import invoke
from test_chat_cycle import cycle, deliver
from test_post_review import probe


def test_legacy_request_keeps_one_reservation_even_when_project_allows_more(tmp_path, monkeypatch):
    p = configured(tmp_path, limit=3)
    runner(monkeypatch, "failed", "failed")
    group, op = start(p)
    result(p, op, change(2))
    first = deliver(p, group, cycle(p))
    result(p, first, change(2), LATER, deny=True)
    assert call(p)["groups"][group]["state"] == "waiting"
    result(p, first, change(3), LATER)
    assert cycle(p)["state"] == "exhausted"
    advance(p, group, first, "repair", deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "invalid", ["recipient", "scope", "fork", "overspend", "orphan", "new-grant"]
)
def test_replay_rejects_invalid_repair_links(tmp_path, monkeypatch, invalid):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.chat_protocol import Claim

    p = configured(tmp_path)
    runner(monkeypatch, "failed", "failed")
    group, op = start(p)
    result(p, op, change(2))
    advance(p, group, op, "test")
    if invalid in {"fork", "overspend"}:
        first = deliver(p, group, cycle(p))
        result(p, first, change(3), LATER)
        advance(p, group, first, "test")
        if invalid == "overspend":
            op = first
    with chat_history(*p) as log:
        board = replay(log)
    prior = board.attempts[op["token"]].job
    code = prior.code.model_copy(update={"stage": "repair", "previous": prior.token})
    if invalid == "orphan":
        code = code.model_copy(update={"previous": "ALVEO-" + "f" * 24})
    if invalid == "scope":
        code = code.model_copy(update={"scope": code.scope.model_copy(update={"context": []})})
    repair = prior.model_copy(
        update={
            "code": code,
            "token": "ALVEO-" + "0" * 24,
            "thread": REVIEW if invalid == "recipient" else DEV,
        }
    )
    event = Claim(
        project=board.project, coordinator=board.coordinator, members={}, pending=[repair]
    )
    if invalid == "new-grant":
        grant = board.grants[group].grant.model_copy(update={"group": "ALVEO-" + "a" * 24})
        event = event.model_copy(update={"grant": grant})
    with pytest.raises(ValueError):
        board.apply(event)


def test_findings_fit_with_inherited_checks_before_recording(tmp_path, monkeypatch):
    from alveo.providers.runtimes import code_contract

    p = configured(tmp_path, limit=2)
    runner(monkeypatch, "passed", "passed", "failed", "passed", "passed")
    group, op = start(p, repair_limit=2)
    result(p, op, change(2))
    result(p, deliver(p, group, cycle(p)), APPROVE, LATER)
    assert cycle(p)["state"] == "patch"
    cmd = probe(p, group, op)
    cmd["suite"] += "#" * 2500
    call(p, cmd, call(p, cmd)["digest"])
    repair = deliver(p, group, cycle(p))
    result(p, repair, change(3), FIXED)
    review = deliver(p, group, cycle(p))
    monkeypatch.setattr(code_contract, "_LIMIT", 3100)
    verdict = deepcopy(REVISE)
    verdict["findings"][0]["evidence"]["excerpt"] = "return 3"
    result(p, review, verdict, LAST, deny=True)
    assert call(p)["pending"]


@pytest.mark.parametrize(("cap", "requested", "effective"), [(0, 2, 0), (1, 2, 1), (3, 0, 0)])
def test_lower_bound_wins(tmp_path, monkeypatch, cap, requested, effective):
    p = configured(tmp_path, limit=cap)
    runner(monkeypatch, "failed", "failed")
    group, op = start(p, repair_limit=requested)
    assert call(p)["groups"][group]["max_repair_attempts"] == effective
    result(p, op, change(2))
    if effective:
        op = deliver(p, group, cycle(p))
        result(p, op, change(3), LATER)
    assert cycle(p)["state"] == "exhausted"
    advance(p, group, op, "repair", deny=True)


def test_second_attempt_requires_new_preview(tmp_path):
    p = configured(tmp_path, limit=3)
    body = {**order(p), "mode": "balanced"}
    original = call(p, body)
    for limit in (2, 3, -1):
        call(p, {**body, "repair_limit": limit}, original["digest"], deny=True)
    revised = call(p, {**body, "repair_limit": 2})
    assert revised["group"] != original["group"]
    assert revised["operation"]["grant"]["max_repair_attempts"] == 2
    assert not call(p)["pending"]


def test_repeated_first_repair_stops_even_with_an_unused_attempt(tmp_path, monkeypatch):
    p = configured(tmp_path, limit=2)
    seen = runner(monkeypatch, "failed")
    group, op = start(p, repair_limit=2)
    result(p, op, change(2))
    first = deliver(p, group, cycle(p))
    assert result(p, first, change(2), LATER)["state"] == "failed"
    assert cycle(p, group=group)["state"] == "blocked"
    advance(p, group, op, "repair", deny=True)
    assert not call(p)["pending"] and len(seen) == 1


def two_failures(p):
    group, op = start(p, repair_limit=2)
    result(p, op, change(2))
    first = deliver(p, group, cycle(p))
    result(p, first, change(3), LATER)
    second = deliver(p, group, cycle(p))
    return group, op, first, second


def test_replay_second_reservation_to_review_and_integration(tmp_path, monkeypatch):
    p = configured(tmp_path, limit=2)
    seen = runner(monkeypatch, "failed", "failed", "passed", "passed")
    group, op, first, second = two_failures(p)
    status = call(p)["groups"][group]
    assert status["tokens"] == [second["token"]]
    assert status["repairs"] == {op["token"]: first["token"], first["token"]: second["token"]}
    assert second["args"]["threadId"] == DEV
    assert "return 3" in second["args"]["prompt"]
    for old in (op, first):
        advance(p, group, old, "repair", deny=True)
    result(p, second, change(path="test_app.py"), FIXED, deny=True)
    result(p, second, change(), FIXED)
    review = deliver(p, group, cycle(p))
    assert review["args"]["threadId"] == REVIEW
    result(p, review, APPROVE, LAST)
    call(p, {**integrate(first), "group": group}, deny=True)
    assert cycle(p)["state"] == "patch"
    assert invoke(p)["state"] == "preview"
    assert (p[0] / "app.py").read_text() == SOURCE
    assert len(seen) == 4


@pytest.mark.parametrize("final", ["original", "previous", "distinct", "unknown"])
def test_failed_second_reservation_never_grants_a_third(tmp_path, monkeypatch, final):
    p = configured(tmp_path, limit=3)
    seen = runner(monkeypatch, "failed", "failed", "failed")
    group, op, first, second = two_failures(p)
    if final == "unknown":
        assert cycle(p)["state"] == "reconcile"
        assert call(p)["pending"][0]["token"] == second["token"]
    elif final == "distinct":
        result(p, second, change(4), FIXED)
        assert cycle(p)["state"] == "exhausted"
    else:
        repeated = change(2 if final == "original" else 3)
        # Compare parsed payloads even when JSON fields have been reordered.
        assert result(p, second, dict(reversed(repeated.items())), FIXED)["state"] == "failed"
        assert cycle(p, group=group)["state"] == "blocked"
        assert not call(p)["pending"]
    for old in (op, first, second):
        advance(p, group, old, "repair", deny=True)
    assert len(seen) == (3 if final == "distinct" else 2)


def test_second_repair_inherits_both_regression_gates(tmp_path, monkeypatch):
    p = configured(tmp_path, limit=2)
    seen = runner(
        monkeypatch, "passed", "passed", "failed", *(["passed"] * 4), "failed", *(["passed"] * 6)
    )
    group, op = start(p, repair_limit=2)
    result(p, op, change(2))
    result(p, deliver(p, group, cycle(p)), APPROVE, LATER)
    assert cycle(p)["state"] == "patch"
    original = probe(p, group, op)
    assert call(p, original, call(p, original)["digest"])["next"] == "repair"
    first = deliver(p, group, cycle(p))
    result(p, first, change(3), FIXED)
    result(p, deliver(p, group, cycle(p)), APPROVE, LAST)
    assert cycle(p)["state"] == "patch"
    additional = {**probe(p, group, first), "suite": original["suite"].replace("extra", "next")}
    preview = call(p, additional)
    assert preview["repair_available"]
    assert call(p, additional, preview["digest"])["next"] == "repair"
    second = deliver(p, group, cycle(p))
    result(p, second, change(), str(UUID(int=101)))
    review = deliver(p, group, cycle(p))
    for job in (second, review):
        assert "extra case" in job["args"]["prompt"] and "next case" in job["args"]["prompt"]
    result(p, review, APPROVE, str(UUID(int=102)))
    assert cycle(p)["state"] == "patch"
    for stage in ("test", "integration"):
        evidence = call(p)["code"][second["token"]][stage]
        assert evidence["regression_tests"] == {op["token"]: 1, first["token"]: 1}
    for cmd in (original, additional):
        assert sum(files["test_app.py"] == cmd["suite"] for files in seen[-6:]) == 2
    assert invoke(p)["state"] == "preview"
    digest = hashlib.sha256(original["suite"].encode()).hexdigest()
    (p[1] / f"task-{digest}.md").write_text("stale")
    invoke(p, deny=True)


def test_coordinator_author_grant_cannot_continue_worker_proposal(tmp_path):
    from alveo.orchestration.balanced import recheck
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history

    p = configured(tmp_path)
    group, op = start(p)
    result(p, op, change(2))
    with chat_history(*p) as log:
        board = replay(log)
        claim = board.grants[group]
        grant = claim.grant.model_copy(update={"coordinator_author": True})
        board.grants[group] = claim.model_copy(update={"grant": grant})
        with pytest.raises(ValueError):
            recheck(log, p[1], board, group)


def test_resume_allows_only_the_remaining_authorized_repair(tmp_path, monkeypatch):
    from alveo.bootstrap.start import StartRequest
    from alveo.bootstrap.start import start as startup

    p = configured(tmp_path, limit=2)
    runner(monkeypatch, "failed", "failed", "failed")
    group, op = start(p, repair_limit=2)
    result(p, op, change(2))
    first = deliver(p, group, cycle(p))
    result(p, first, change(3), LATER)
    refresh = cycle(p)
    assert refresh["step"] == "repair"
    request = StartRequest(idea="Resume")
    active = startup(*p, request, chat=True)
    assert active["handoff"]["action"] == "coordinate"
    assert not active["handoff"]["approval_required"]
    assert active["status"]["decision"]["action"] == "repair"
    second = deliver(p, group, refresh)
    result(p, second, change(4), FIXED)
    assert cycle(p)["state"] == "exhausted"
    exhausted = startup(*p, request, chat=True)
    assert exhausted["handoff"]["approval_required"]
    assert exhausted["status"]["decision"]["signals"] == ["repeated-test-failure"]
