"""One owner summary may describe several tasks but never authorize them."""

from test_balanced import (
    APPROVE,
    LATER,
    call,
    change,
    configured,
    pair,
    result,
    runner,
    setup_team,
    start,
)
from test_coordinator import run, view
from test_group_advance import advance
from test_team_chat import FEATURE


def test_parallel_checks_share_one_checkpoint_and_surface_all_stale_work(tmp_path):
    p = setup_team(tmp_path, spec=True)
    group, _, _ = pair(p)
    before = call(p)
    brief = view(p, "--feature", FEATURE, "--decisions")
    assert not brief["owner_required"]
    (batch,) = brief["checkpoints"]
    assert batch["features"] == [FEATURE]
    assert batch["mode"] == "balanced" and batch["steps"] == {"test": 2}
    assert batch["tasks"] == ["T001", "T002"] and batch["tests_passed"] == 0
    assert batch["reviews_passed"] == 0 and not batch["authorized"]
    assert group not in str(brief) and "app.py" not in str(brief)
    assert call(p) == before
    for name in ("app.py", "other.py"):
        (p[0] / name).write_text("# concurrent edit")
    decision = view(p, "--feature", FEATURE, "--decisions")
    assert decision["owner_required"] and decision["action"] == "inspect"
    assert decision["checkpoints"][0]["steps"] == {"stale": 2}
    assert len(decision["blockers"]) >= 2 and not decision["patches"]
    assert call(p) == before


def test_routine_work_then_one_patch_decision_includes_verified_evidence(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    group, op = start(p)
    unconfirmed = view(p, "--decisions")
    assert unconfirmed["owner_required"] and unconfirmed["action"] == "reconcile"
    assert unconfirmed["checkpoints"][0]["steps"] == {"reserved": 1}
    result(p, op, change())
    call(p, advance(p, group))
    (review,) = call(p, advance(p, group, refresh=True))["calls"]
    result(p, review, APPROVE, LATER)
    assert not view(p, "--decisions")["owner_required"]
    patch = call(p, advance(p, group))
    brief = view(p, "--decisions")
    (batch,) = brief["checkpoints"]
    assert batch["tests_passed"] == batch["reviews_passed"] == 1
    assert batch["steps"] == {"patch": 1} and batch["combined"] == "passed"
    assert brief["patches"] == [patch["patch_sha256"]]
    shown = run(p, "--decisions")
    assert "1/1 tested" in shown and "1/1 reviewed" in shown and "combined passed" in shown
    assert group not in shown and "app.py" not in shown
    (p[0] / "app.py").write_text("# stale")
    stale = view(p, "--decisions")
    assert not stale["patches"] and stale["checkpoints"][0]["combined"] is None
