"""Chat resumption should use the existing bounded overlap opportunity."""

import json

import pytest
from test_balanced import APPROVE, FEATURE, REVIEW, call, change, result, roster, runner
from test_chat_cycle import cycle
from test_coordinator import view
from test_overlap_scope import active, partial
from test_start import HOST
from test_start_stack import chat_route


def resume(paths):
    reply = chat_route(*paths, {"idea": "Continue", "host": HOST}, "--feature", FEATURE)
    assert reply.exit_code == 0, reply.output
    return json.loads(reply.stdout)


def test_resume_exposes_test_then_review_before_second_author_finishes(tmp_path, monkeypatch):
    tests = runner(monkeypatch, "passed", "passed", "passed")
    p, group, done, other = partial(tmp_path, monkeypatch, overlap=True)
    snapshots = active(p, other)
    before = call(p)
    report = resume(p)
    assert report["handoff"]["action"] == "coordinate"
    assert report["first_work"]["decision"] == "test"
    assert group not in json.dumps(report) and done["token"] not in json.dumps(report)
    assert report["status"]["decision"]["checkpoints"][0]["steps"] == {"running": 1, "test": 1}
    assert call(p) == before and not tests
    progress = cycle(p)
    assert progress["step"] == "review" and len(tests) == 1
    decision = view(p, "--feature", FEATURE)["decision"]
    assert decision["action"] == "review" and not decision["owner_required"]
    assert "team coordinate --chat" in decision["detail"]
    assert decision["continuation"] == "balanced"
    assert resume(p)["first_work"]["decision"] == "review"
    args = dict(group=group, cursor=progress["cursor"])
    cycle(p, **args, threads=roster(p), deny=True)
    (review,) = cycle(p, **args, threads=snapshots)["calls"]
    assert review["args"]["threadId"] == REVIEW
    assert resume(p)["first_work"]["decision"] == "reconcile"
    result(p, review, APPROVE)
    assert resume(p)["first_work"]["decision"] == "observe"
    result(p, other, change(path="other.py"))
    follow = cycle(p)
    (review,) = cycle(p, group=group, cursor=follow["cursor"], threads=roster(p))["calls"]
    result(p, review, APPROVE)
    assert cycle(p)["state"] == "patch" and len(tests) == 3


@pytest.mark.parametrize("damage", ["legacy", "stale", "reserved", "failed"])
def test_resume_does_not_offer_overlap_when_ineligible(tmp_path, monkeypatch, damage):
    tests = runner(monkeypatch, "failed")
    p, _, _, other = partial(tmp_path, monkeypatch, overlap=damage != "legacy")
    if damage != "reserved":
        active(p, other)
    if damage == "stale":
        (p[0] / "other.py").write_text("def f(): return 42\n")
    if damage == "failed":
        cycle(p)
    assert resume(p)["first_work"]["decision"] not in {"test", "review", "repair"}
    assert len(tests) == int(damage == "failed")
