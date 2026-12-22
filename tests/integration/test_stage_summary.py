"""One redacted summary for the chat and the operator's terminal."""

from test_balanced import (
    APPROVE,
    FIXED,
    LAST,
    LATER,
    call,
    change,
    configured,
    result,
    runner,
    start,
)
from test_chat_accept import combined
from test_chat_cycle import cycle, deliver
from test_coordinator import run, view
from test_milestone_delivery import FEATURE, NEXT, begin, project, verify
from test_start import HOST

from alveo.bootstrap.start import StartRequest
from alveo.bootstrap.start import start as startup


def test_summary_from_chat_matches_project_decision_across_waves(tmp_path, monkeypatch):
    p = project(tmp_path)
    runner(monkeypatch, "passed", "passed", "passed")
    group, first = begin(p)

    def check(count, verified, applied, action):
        before = call(p)
        args = ("--feature", FEATURE)
        decision = view(p, *args, "--decisions")
        chat = startup(
            *p, StartRequest(idea="Продолжай проект", host=HOST), chat=True, feature=FEATURE
        )
        assert chat["status"]["decision"] == decision
        assert chat["handoff"]["action"] == action
        assert decision["summary"] == {
            "code_tasks": count,
            "verified": verified,
            "applied": applied,
            "unresolved": count - verified,
            "patches_ready": int(verified > applied),
        }
        line = (
            f"Project code · {verified}/{count} verified · {applied} applied · "
            f"{count - verified} unresolved"
        )
        assert line in run(p, *args, "--decisions") and line in run(p, *args)
        assert call(p) == before

    check(1, 0, 0, "reconcile")
    verify(p, group, first, "base", NEXT, LATER)
    check(1, 0, 0, "coordinate")
    child = deliver(p, group, cycle(p))
    check(2, 0, 0, "reconcile")
    verify(p, group, child, "ext", FIXED, LAST)
    assert cycle(p)["state"] == "patch"
    check(2, 2, 0, "patch")
    combined(p, "--approve-plan", combined(p)["digest"])
    check(2, 2, 2, "inspect")


def test_stale_patch_gets_no_verified_credit(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    group, op = start(p)
    result(p, op, change())
    result(p, deliver(p, group, cycle(p)), APPROVE, LATER)
    assert cycle(p)["state"] == "patch"
    (p[0] / "app.py").write_text("# stale")
    decision = view(p, "--decisions")
    assert decision["action"] == "inspect"
    assert decision["summary"]["unresolved"] == 1
    assert decision["summary"]["verified"] == decision["summary"]["patches_ready"] == 0


def test_stale_first_submission_remains_visible_without_a_proposal(tmp_path):
    p = configured(tmp_path)
    _, op = start(p)
    (p[0] / "test_app.py").write_text("# changed test")
    assert result(p, op, change())["state"] == "stale"
    decision = view(p, "--decisions")
    assert decision["owner_required"] and decision["action"] == "inspect"
    assert decision["summary"]["code_tasks"] == decision["summary"]["unresolved"] == 1
    assert decision["summary"]["verified"] == 0
