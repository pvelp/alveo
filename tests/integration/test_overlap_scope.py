"""Only a confirmed, independent sibling can overlap a ready review."""

import pytest
from test_balanced import call, change, result, roster
from test_review_continuity import pair
from test_team_chat import NEXT, thread

from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history


def partial(tmp_path, monkeypatch, **options):
    p, job = pair(tmp_path, monkeypatch)
    job.update(options)
    plan = call(p, job)
    group = call(p, job, plan["digest"])
    a, b = group["calls"]
    result(p, a, change())
    return p, group["group"], a, b


def active(p, op):
    live = thread(p, op["args"]["threadId"], NEXT, "active")
    call(p, {"action": "observe", "thread": live, "token": op["token"]})
    return [live if t["id"] == live["id"] else t for t in roster(p)]


@pytest.mark.parametrize(
    "damage", ["reserved", "turn", "role", "extra", "stopped", "changed", None]
)
def test_read_only_window(tmp_path, monkeypatch, damage):
    from alveo.orchestration.overlap import inspect_pair

    p, group, done, other = partial(tmp_path, monkeypatch)
    if damage != "reserved":
        active(p, other)
    with chat_history(*p) as log:
        board = replay(log)
        before = len(log.records)
        token = other["token"]
        if damage == "turn":
            board.running.pop(token)
        if damage == "role":
            board.members.pop(other["role"])
        if damage == "extra":
            board.pending[done["token"]] = board.pending[token]
        if damage == "stopped":
            board.stopped.add(group)
        if damage == "changed":
            (p[0] / "other.py").write_text("def f(): return 42\n")
        window = inspect_pair(log, board, board.grants[group])
        if damage is None:
            assert window and window.ready == done["token"] and window.running == token
        else:
            assert window is None
        assert len(log.records) == before


@pytest.mark.parametrize("damage", ["failed", "blocked", "checking", "shared", "profile"])
def test_only_unfinished_compatible_independent_work_can_overlap(tmp_path, monkeypatch, damage):
    from alveo.orchestration.chat_protocol import Execution
    from alveo.orchestration.overlap import inspect_pair, validate_pair

    p, group, done, other = partial(tmp_path, monkeypatch)
    active(p, other)
    with chat_history(*p) as log:
        board = replay(log)
        claim = board.grants[group]
        if damage in {"shared", "profile"}:
            a, b = claim.pending
            fields = {"context": a.code.scope.context} if damage == "shared" else {"profile": "web"}
            pin = b.code.model_copy(update={"scope": b.code.scope.model_copy(update=fields)})
            modified = claim.model_copy(update={"pending": [a, b.model_copy(update={"code": pin})]})
            with pytest.raises(ValueError):
                validate_pair(board, modified, modified.grant)
        else:
            token = done["token"]
            board.attempts[token].test = Execution(
                key="a" * 64,
                tokens=[token],
                stage="test",
                state=damage,
                snapshot="b" * 64,
                profile="c" * 64,
            )
            assert inspect_pair(log, board, claim) is None


def test_overlap_resume_and_finish_both_reviews(tmp_path, monkeypatch):
    from test_balanced import APPROVE, REVIEW, runner
    from test_chat_cycle import cycle
    from test_team_chat import QA

    seen = runner(monkeypatch, "passed", "passed", "passed")
    p, group, done, other = partial(tmp_path, monkeypatch, overlap=True)
    assert cycle(p)["state"] == "reconcile" and not seen
    snapshots = active(p, other)
    first = cycle(p)
    assert first["step"] == "review" and first["role"] == "quality-reviewer"
    assert len(seen) == 1 and set(seen[0]) == {"app.py", "test_app.py"}
    assert cycle(p) == first
    params = dict(group=group, cursor=first["cursor"])
    cycle(p, **params, threads=roster(p), deny=True)
    (review,) = cycle(p, **params, threads=snapshots)["calls"]
    assert review["args"]["threadId"] == REVIEW and "other.py" not in review["args"]["prompt"]
    cycle(p, **params, threads=snapshots, deny=True)
    result(p, review, APPROVE)
    assert cycle(p)["state"] == "waiting" and len(seen) == 1
    result(p, other, change(path="other.py"))
    resume = cycle(p)
    assert resume["step"] == "review" and len(seen) == 2
    (second,) = cycle(p, group=group, cursor=resume["cursor"], threads=roster(p))["calls"]
    assert second["args"]["threadId"] == QA
    result(p, second, APPROVE)
    assert cycle(p)["state"] == "patch" and len(seen) == 3


def test_overlap_requires_own_approval_and_independent_pair(tmp_path, monkeypatch):
    p, job = pair(tmp_path, monkeypatch)
    legacy = call(p, job)
    assert "overlap" not in legacy["operation"]["grant"]
    opted = dict(job, overlap=True)
    plan = call(p, opted)
    assert plan["overlap"] and plan["group"] != legacy["group"]
    call(p, opted, legacy["digest"], deny=True)
    call(p, dict(opted, parallel_review=False), deny=True)
    call(p, dict(opted, review_recovery=True), deny=True)
    call(p, dict(opted, overlap=1), deny=True)


def test_reverse_order_and_stale_peer_cannot_send(tmp_path, monkeypatch):
    from test_balanced import LATER, runner
    from test_chat_cycle import cycle

    seen = runner(monkeypatch, "passed")
    p, job = pair(tmp_path, monkeypatch)
    job["overlap"] = True
    reserved = call(p, job, call(p, job)["digest"])
    a, b = reserved["calls"]
    active(p, b)
    active(p, a)
    assert cycle(p)["state"] == "waiting" and not seen
    result(p, b, change(path="other.py"))
    resume = cycle(p)
    assert resume["role"] == "qa" and set(seen[0]) == {"other.py", "test_other.py"}
    params = dict(group=reserved["group"], cursor=resume["cursor"])
    snapshots = roster(p)
    live = next(t for t in snapshots if t["id"] == a["args"]["threadId"])
    live.update(turn=LATER, status="active")
    cycle(p, **params, threads=snapshots, deny=True)
    live.update(turn=NEXT)
    (p[0] / "app.py").write_text("def f(): return 42\n")
    blocked = cycle(p, **params, threads=snapshots)
    assert blocked["state"] in {"waiting", "reconcile"} and not blocked.get("calls")


@pytest.mark.parametrize("opted", [True, False])
def test_no_repairs_or_integration_during_author_work(tmp_path, monkeypatch, opted):
    from test_balanced import runner
    from test_chat_cycle import cycle
    from test_team_chat import COORD

    seen = runner(monkeypatch, "failed")
    p, group, done, other = partial(tmp_path, monkeypatch, overlap=opted)
    snapshots = active(p, other)
    assert cycle(p, host_unavailable=True)["state"] == "reconcile" and not seen
    assert cycle(p)["state"] == "waiting"
    assert cycle(p)["state"] == "waiting"
    assert len(seen) == int(opted)
    ident = dict(group=group, coordinator=COORD)
    direct = dict(ident, action="next", token=done["token"], threads=snapshots)
    call(p, dict(direct, step="repair"), deny=True)
    call(p, dict(direct, step="review"), deny=True)
    call(p, dict(ident, action="integrate", tokens=[done["token"]]), deny=True)
    assert len(seen) == int(opted)


@pytest.mark.parametrize("conflict", ["shared", "depends", "overlapping"])
def test_assignment_rejects_conflicting_pair(tmp_path, monkeypatch, conflict):
    from test_balanced import FEATURE

    p, job = pair(tmp_path, monkeypatch)
    job["overlap"] = True
    if conflict == "shared":
        job["code"]["T002"]["context"] = ["test_app.py"]
    elif conflict == "depends":
        (p[0] / FEATURE / "tasks.md").write_text(
            "- [ ] T001 [P] Fix app.py to return one\n- [ ] T002 After T001 Fix other.py\n"
        )
    else:
        job["code"]["T002"]["editable"] = ["app.py"]
    call(p, job, deny=True)


def test_direct_step_rejects_overdue_author(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from test_balanced import runner

    from alveo.orchestration import coordinator

    seen = runner(monkeypatch, "passed")
    p, group, done, other = partial(tmp_path, monkeypatch, overlap=True)
    active(p, other)
    now = datetime.now(UTC) + timedelta(minutes=6)
    monkeypatch.setattr(coordinator, "_observed_at", lambda: now)
    call(p, dict(action="next", group=group, token=done["token"], step="test"), deny=True)
    assert not seen


def test_foreground_overlap_stops_before_sending_review(tmp_path, monkeypatch):
    from test_balanced import runner
    from test_foreground_coordinator import drive, request

    seen = runner(monkeypatch, "passed")
    p, job = pair(tmp_path, monkeypatch)
    job["overlap"] = True
    reserved = call(p, job, call(p, job)["digest"])
    a, b = reserved["calls"]
    active(p, a)
    active(p, b)

    def complete_first(seconds):
        assert seconds > 0 and not seen
        result(p, a, change())

    monkeypatch.setattr("alveo.orchestration.foreground.sleep", complete_first)
    assert drive(p, request(p, reserved["group"])) == [
        {"state": "waiting", "running": 2, "accepted": False},
        {"state": "refresh", "step": "review", "role": "quality-reviewer", "accepted": False},
    ]
    assert len(seen) == 1 and len(call(p)["pending"]) == 1


@pytest.mark.parametrize("stale", [True, False])
def test_advance_respects_the_author_snapshot_before_testing(tmp_path, monkeypatch, stale):
    from test_balanced import runner
    from test_group_advance import advance

    seen = runner(monkeypatch, "passed")
    p, group, _, other = partial(tmp_path, monkeypatch, overlap=True)
    snapshots = active(p, other)
    if stale:
        for t in snapshots:
            if t["id"] == other["args"]["threadId"]:
                t["status"] = "idle"
    response = call(p, dict(advance(p, group), threads=snapshots), deny=stale)
    assert len(seen) == int(not stale)
    if not stale:
        assert response["state"] == "refresh"
