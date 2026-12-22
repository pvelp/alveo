"""Balanced continuation from owner-approved synthetic chat assignments."""

import json
from pathlib import Path

import pytest
from test_chat_delivery import (
    DEV,
    FEATURE,
    FIXED,
    LAST,
    LATER,
    REQUEST,
    REVIEW,
    ROLES,
    SCOPE,
    SOURCE,
    TEST,
    change,
    integrate,
    order,
    result,
    roster,
    runner,
    setup_team,
    step,
)
from test_team_chat import ARCH, ROSTER, approve, call, site, thread

from alveo.bootstrap.connect import _configuration
from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config.models import QualityConfig
from alveo.orchestration.chat_events import chat_history
from alveo.providers.runtimes import testbox

APPROVE = {"verdict": "approve", "findings": []}
REVISE = {
    "verdict": "request_changes",
    "findings": [
        {
            "path": "app.py",
            "line": 2,
            "message": "Expected one.",
            "evidence": {
                "severity": "normal",
                "excerpt": "return 2",
                "impact": "Wrong value",
                "reproduce": "Call f()",
            },
        }
    ],
}


def configured(tmp_path, limit=1):
    root, store = tmp_path / "site", tmp_path / "journal"
    root.mkdir()
    store.mkdir(mode=0o700)
    (root / REQUEST).write_text("API correction")
    (root / "app.py").write_text(SOURCE)
    (root / "test_app.py").write_text(TEST)
    manifest = _configuration(root, "starter", None, None)
    plan = compile_plan(
        manifest.model_copy(update={"quality": QualityConfig(max_repair_attempts=limit)}), root
    )
    apply_plan(plan, str(plan.to_dict()["digest"]))
    p = root, store
    attach = {role: thread(p, ident) for role, ident in ROLES.items()}
    approve(p, {**ROSTER, "roles": list(ROLES), "attach": attach})
    return p


def start(p, **extra):
    reservation = approve(p, {**order(p), "mode": "balanced", **extra})
    (op,) = reservation["calls"]
    return reservation["group"], op


def advance(p, group, op, stage, *, deny=False):
    return call(p, {**step(p, op), "group": group, "step": stage}, deny=deny)


def pair(p):
    (p[0] / "other.py").write_text(SOURCE)
    (p[0] / "test_other.py").write_text(TEST.replace("from app", "from other"))
    reservation = approve(
        p,
        {
            "action": "assign",
            "mode": "balanced",
            "threads": roster(p),
            "feature": FEATURE,
            "assigned": {"T001": "backend", "T002": "architect"},
            "code": {
                "T001": SCOPE,
                "T002": {"editable": ["other.py"], "context": ["test_other.py"]},
            },
        },
    )
    first, second = reservation["calls"]
    result(p, first, change())
    result(p, second, change(path="other.py"))
    return reservation["group"], first, second


def test_one_approval_restart_review_repair_and_patch(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed", "passed")
    body = {**order(p), "mode": "balanced"}
    preview = call(p, body)
    assert preview["operation"]["grant"]["reviewer"] == REVIEW
    assert preview["operation"]["grant"]["max_repair_attempts"] == 1
    assert not call(p)["pending"]
    call(p, {**body, "mode": "guided"}, preview["digest"], deny=True)
    reservation = call(p, body, preview["digest"])
    group = reservation["group"]
    assert group == preview["group"]
    (op,) = reservation["calls"]
    call(p, body, preview["digest"], deny=True)
    result(p, op, change(2))
    state = call(p)
    assert state["code"][op["token"]]["group"] == group
    assert state["groups"][group]["tokens"] == [op["token"]]
    advance(p, group, op, "review", deny=True)
    call(p, {**step(p, op), "group": group, "step": "test"}, preview["digest"], deny=True)
    call(p, step(p, op), deny=True)
    assert advance(p, group, op, "test")["state"] == "passed"
    advance(p, group, op, "test", deny=True)
    review = advance(p, group, op, "review")
    assert review["state"] == "reserved"
    (request,) = review["calls"]
    assert request["args"]["threadId"] == REVIEW
    advance(p, group, op, "review", deny=True)
    result(p, request, REVISE, LATER)
    (repair,) = advance(p, group, op, "repair")["calls"]
    assert repair["args"]["threadId"] == DEV
    assert "Expected one." in repair["args"]["prompt"]
    result(p, repair, change(), FIXED)
    advance(p, group, op, "repair", deny=True)
    assert advance(p, group, repair, "test")["state"] == "passed"
    (request,) = advance(p, group, repair, "review")["calls"]
    result(p, request, APPROVE, FIXED)
    call(p, {**integrate(op), "group": group}, deny=True)
    combined = {**integrate(repair), "group": group}
    patch = call(p, combined)
    assert patch["state"] == "passed" and not patch["accepted"]
    assert "return 1" in Path(patch["artifact"]).read_text()
    assert (p[0] / "app.py").read_text() == SOURCE
    call(p, combined, deny=True)
    assert call(p)["groups"][group]["state"] == "patch"
    with chat_history(*p) as log:
        assert "Expected one." not in json.dumps(log.records)
        assert "return 1" not in json.dumps(log.records)


def test_guided_and_text_cannot_inherit_a_grant(tmp_path):
    p = setup_team(tmp_path)
    call(p, {**order(p), "mode": "balanced", "code": None}, deny=True)
    group = call(p, {**order(p), "mode": "balanced"})["group"]
    (op,) = approve(p, {**order(p), "mode": "guided"})["calls"]
    result(p, op, change())
    advance(p, group, op, "test", deny=True)
    assert call(p, step(p, op))["state"] == "preview"


@pytest.mark.parametrize("limit", [0, 3])
def test_configured_limit_caps_repairs_per_original_task(tmp_path, monkeypatch, limit):
    p = configured(tmp_path, limit)
    runner(monkeypatch, "failed", "failed")
    group, op = start(p)
    result(p, op, change(2))
    execution = advance(p, group, op, "test")
    if limit:
        (op,) = advance(p, group, op, "repair")["calls"]
        result(p, op, change(3), LATER)
        execution = advance(p, group, op, "test")
    assert execution["next"] == "exhausted"
    assert call(p)["code"][op["token"]]["next"] == "exhausted"
    assert call(p)["groups"][group]["state"] == "exhausted"
    advance(p, group, op, "repair", deny=True)
    call(p, step(p, op), deny=True)


def test_failed_reservation_never_restores_repair_authority(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "failed")
    group, op = start(p)
    result(p, op, change())
    advance(p, group, op, "test")
    (repair,) = advance(p, group, op, "repair")["calls"]
    status = call(p)["groups"][group]
    assert status["repairs"] == {op["token"]: repair["token"]}
    advance(p, group, op, "repair", deny=True)
    approve(p, {"action": "resolve", "token": repair["token"], "outcome": "not-sent"})
    assert call(p)["groups"][group]["state"] == "blocked"
    advance(p, group, op, "repair", deny=True)


def test_revalidate_all_tasks_and_exact_combination(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "passed", "passed", "passed")
    group, first, second = pair(p)
    advance(p, first["token"], first, "test", deny=True)
    (p[0] / "other.py").write_text("# stale")
    advance(p, group, first, "test", deny=True)
    (p[0] / "other.py").write_text(SOURCE)
    for op, turn in zip([first, second], [LATER, LAST], strict=True):
        advance(p, group, op, "test")
        (review,) = advance(p, group, op, "review")["calls"]
        result(p, review, APPROVE, turn)
    for subset in [(first,), (second,), (first, first)]:
        call(p, {**integrate(*subset), "group": group}, deny=True)
    patch = call(p, {**integrate(first, second), "group": group})
    assert "other.py" in patch["patch"] and "app.py" in patch["patch"]
    assert "[x]" not in (p[0] / FEATURE / "tasks.md").read_text()


def test_uncertain_execution_blocks_entire_group(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    group, first, second = pair(p)
    runner(monkeypatch)

    def interrupted(*args, **kwargs):
        advance(p, group, second, "test", deny=True)
        raise ValueError("unverified")

    monkeypatch.setattr(testbox, "run_tests", interrupted)
    advance(p, group, first, "test", deny=True)
    assert call(p)["groups"][group]["state"] == "blocked"
    advance(p, group, second, "test", deny=True)


def test_host_identity_and_tool_changes_block_follow_up(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    advance(p, group, op, "test")
    body = {**step(p, op), "group": group, "step": "review"}
    call(p, {**body, "coordinator": ARCH}, deny=True)
    foreign = [dict(t, cwd="/other") if t["id"] == REVIEW else t for t in roster(p)]
    call(p, {**body, "threads": foreign}, deny=True)
    monkeypatch.setattr(testbox, "profile_identity", lambda profile: {"runner": "other"})
    call(p, body, deny=True)
    assert not call(p)["pending"]


def test_role_guidance_is_in_the_reviewed_greeting(tmp_path):
    p = site(tmp_path)
    body = {**ROSTER, "roles": ["backend"], "focus": "bugfix"}
    preview = call(p, body)
    (op,) = preview["calls"]
    from alveo.bootstrap.start_team import guidance
    from alveo.orchestration.project_chats import greeting

    assert op["args"]["prompt"] == greeting("backend", op["token"], "bugfix")
    assert guidance("bugfix", "backend") in op["args"]["prompt"]
    call(p, {**body, "focus": "web"}, preview["digest"], deny=True)


def test_stale_sibling_stops_an_outstanding_review(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    runner(monkeypatch, "passed")
    group, first, second = pair(p)
    advance(p, group, first, "test")
    (review,) = advance(p, group, first, "review")["calls"]
    (p[0] / "other.py").write_text("# stale")
    assert result(p, review, APPROVE, LATER)["state"] == "stale"
    (p[0] / "other.py").write_text(SOURCE)
    assert call(p)["groups"][group]["state"] == "blocked"
    advance(p, group, second, "test", deny=True)


def test_claim_pins_guidance_for_author_and_reviewer(tmp_path, monkeypatch):
    from alveo.bootstrap.start_team import guidance
    from alveo.orchestration import chat_delivery

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p, focus="bugfix")
    assert guidance("bugfix", "backend") in op["args"]["prompt"]
    result(p, op, change())
    advance(p, group, op, "test")
    with monkeypatch.context() as m:
        m.setattr(chat_delivery, "guidance", lambda focus, role: "Changed")
        advance(p, group, op, "review", deny=True)
    (review,) = advance(p, group, op, "review")["calls"]
    assert guidance("bugfix", "quality-reviewer") in review["args"]["prompt"]


def test_stale_assignment_replaced_and_reverted_never_revives_group(tmp_path):
    p = setup_team(tmp_path, spec=True)
    group, first, second = pair(p)
    (p[0] / "other.py").write_text("# stale")
    replacement = approve(
        p,
        {
            "action": "assign",
            "threads": roster(p),
            "feature": FEATURE,
            "assigned": {"T002": "architect"},
            "code": {"T002": {"editable": ["other.py"], "context": ["test_other.py"]}},
        },
    )
    (new,) = replacement["calls"]
    result(p, new, change(3, "other.py"), LATER)
    (p[0] / "other.py").write_text(SOURCE)
    assert call(p)["groups"][group]["state"] == "blocked"
    for op in first, second, new:
        advance(p, group, op, "test", deny=True)


def test_foreign_host_observation_cannot_authorize_private_worktree(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change())
    body = {**step(p, op), "group": group, "step": "test"}
    body["threads"][0]["projectId"] = ARCH
    call(p, body, deny=True)
    assert call(p)["code"][op["token"]]["next"] == "test"


def test_recheck_peer_during_test_blocks_execution(tmp_path, monkeypatch):
    p = setup_team(tmp_path, spec=True)
    group, first, second = pair(p)
    runner(monkeypatch)

    def revise_peer(files, profile, *, current):
        (p[0] / "other.py").write_text("# changed during execution")
        current()
        return {"status": "passed", "tests": 1}

    monkeypatch.setattr(testbox, "run_tests", revise_peer)
    advance(p, group, first, "test", deny=True)
    (p[0] / "other.py").write_text(SOURCE)
    assert call(p)["groups"][group]["state"] == "blocked"
    advance(p, group, second, "test", deny=True)
