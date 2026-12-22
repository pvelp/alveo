"""Synthetic host observations through the actual CLI and local Git."""

import json
import os
from pathlib import Path
from uuid import UUID

import pytest
from test_team_chat import (
    ARCH,
    DEV,
    FEATURE,
    NEXT,
    ROSTER,
    TURN,
    approve,
    call,
    site,
    thread,
)

from alveo.orchestration.chat_events import chat_history
from alveo.providers.runtimes import testbox

REVIEW = str(UUID(int=12))
LATER = str(UUID(int=13))
FIXED = str(UUID(int=14))
LAST = str(UUID(int=15))
ROLES = {"backend": DEV, "architect": ARCH, "quality-reviewer": REVIEW}
SOURCE = "def f():\n    return 0\n"
TEST = """import unittest
from app import f
class Test(unittest.TestCase):
    def test_value(self): self.assertEqual(f(), 1)
"""
SCOPE = {"editable": ["app.py"], "context": ["test_app.py"]}
REQUEST = "change.md"


def setup_team(tmp_path, *, spec=False):
    paths = site(tmp_path, spec=spec)
    root, _ = paths
    (root / "app.py").write_text(SOURCE)
    (root / "test_app.py").write_text(TEST)
    attach = {role: thread(paths, ident) for role, ident in ROLES.items()}
    approve(paths, {**ROSTER, "roles": list(ROLES), "attach": attach})
    return paths


def roster(paths):
    latest = call(paths)["last_turns"]
    return [thread(paths, ident, latest.get(ident, TURN)) for ident in ROLES.values()]


def order(paths):
    return {
        "action": "assign",
        "threads": roster(paths),
        "request": REQUEST,
        "code": {REQUEST: SCOPE},
    }


def proposal(paths):
    (op,) = approve(paths, order(paths))["calls"]
    return op


def result(paths, op, response, turn=NEXT, *, deny=False):
    return call(
        paths,
        {
            "action": "observe",
            "thread": thread(paths, op["args"]["threadId"], turn),
            "token": op["token"],
            "reply": op["token"] + "\n" + json.dumps(response),
        },
        deny=deny,
    )


def change(number=1, path="app.py"):
    return {
        "files": [{"path": path, "content": SOURCE.replace("0", str(number))}],
        "test": "unittest",
    }


def step(paths, op):
    return {"action": "next", "token": op["token"], "threads": roster(paths)}


def integrate(*ops):
    return {"action": "integrate", "tokens": [op["token"] for op in ops]}


def test_scoped_delivery_and_private_response(tmp_path):
    p = setup_team(tmp_path)
    root, store = p
    request = order(p)
    preview = call(p, request)
    assert "test_app.py" in preview["calls"][0]["args"]["prompt"]
    (root / "app.py").write_text("revised")
    call(p, request, preview["digest"], deny=True)
    (root / "app.py").write_text(SOURCE)
    op = proposal(p)
    assert op["args"]["threadId"] == DEV
    result(p, op, change(path="test_app.py"), deny=True)
    result(p, op, {"files": [], "test": "pytest"}, deny=True)
    receipt = result(p, op, change())
    assert receipt["state"] == "proposed" and receipt["accepted"] is False
    result(p, op, change(), deny=True)
    call(p, integrate(op), deny=True)
    call(p, {**order(p), "assigned": {REQUEST: "architect"}}, deny=True)
    with chat_history(root, store) as log:
        assert "return 1" not in json.dumps(log.records)
    assert (root / "app.py").read_text() == SOURCE
    (store / f"task-{receipt['reply_sha256']}.md").write_text("changed")
    call(p, step(p, op), deny=True)


def test_wrong_role_missing_scope_and_stale_response(tmp_path):
    p = setup_team(tmp_path)
    request = order(p)
    call(p, {**request, "assigned": {REQUEST: "quality-reviewer"}}, deny=True)
    call(p, {**request, "code": {"wrong.md": SCOPE}}, deny=True)
    call(p, {**request, "code": {REQUEST: {"editable": [".env"]}}}, deny=True)
    op = proposal(p)
    (p[0] / "test_app.py").write_text("# edited")
    assert result(p, op, change())["state"] == "stale"
    call(p, step(p, op), deny=True)


def runner(monkeypatch, *statuses):
    seen = []

    def invoke(files, profile, *, current):
        current()
        assert profile == "unittest"
        seen.append(files)
        return {"status": statuses[len(seen) - 1], "tests": 1}

    monkeypatch.setattr(testbox, "preflight", lambda profile: None)
    monkeypatch.setattr(testbox, "run_tests", invoke)
    return seen


def test_repair_recheck_review_and_combine(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    seen = runner(monkeypatch, "failed", "passed", "passed", "passed")
    op = proposal(p)
    result(p, op, change(2))
    test = step(p, op)
    preview = call(p, test)
    assert preview["stage"] == "test" and "return 2" in preview["patch"] and not seen
    failed = call(p, test, preview["digest"])
    assert failed["state"] == "failed" and failed["next"] == "repair"
    call(p, test, preview["digest"], deny=True)
    (repair,) = approve(p, step(p, op))["calls"]
    assert repair["args"]["threadId"] == DEV and "failed" in repair["args"]["prompt"]
    result(p, repair, change(3), LATER)
    call(p, step(p, op), deny=True)
    assert approve(p, step(p, repair))["next"] == "review"
    (review,) = approve(p, step(p, repair))["calls"]
    assert review["args"]["threadId"] == REVIEW and "return 3" in review["args"]["prompt"]
    finding = {
        "path": "app.py",
        "line": 2,
        "message": "Expected one.",
        "evidence": {
            "severity": "normal",
            "excerpt": "return 3",
            "impact": "Wrong value",
            "reproduce": "Call f()",
        },
    }
    result(p, review, {"verdict": "request_changes", "findings": [finding]}, LATER)
    call(p, integrate(repair), deny=True)
    (fix,) = approve(p, step(p, repair))["calls"]
    assert "Expected one." in fix["args"]["prompt"]
    result(p, fix, change(), FIXED)
    assert approve(p, step(p, fix))["state"] == "passed"
    call(p, integrate(fix), deny=True)
    (review,) = approve(p, step(p, fix))["calls"]
    result(p, review, {"verdict": "approve", "findings": []}, FIXED)
    combined = approve(p, integrate(fix))
    assert combined["state"] == "passed" and not combined["accepted"]
    assert "return 1" in combined["patch"] and len(seen) == 4
    assert (p[0] / "app.py").read_text() == SOURCE
    call(p, integrate(fix), deny=True)


def pair(p):
    (p[0] / "other.py").write_text(SOURCE)
    (p[0] / "test_other.py").write_text(TEST.replace("from app", "from other"))
    second = {"editable": ["other.py"], "context": ["test_other.py"]}
    data = {
        "action": "assign",
        "threads": roster(p),
        "feature": FEATURE,
        "assigned": {"T001": "backend", "T002": "architect"},
        "code": {"T001": SCOPE, "T002": second},
    }
    call(p, {**data, "code": {"T001": SCOPE, "T002": {"editable": ["test_app.py"]}}}, deny=True)
    ops = approve(p, data)["calls"]
    assert {op["args"]["threadId"] for op in ops} == {DEV, ARCH}
    for op in ops:
        result(p, op, change(path="app.py" if op["task"] == "T001" else "other.py"))
    for op, turn in zip(ops, [FIXED, LAST], strict=True):
        assert approve(p, step(p, op))["state"] == "passed"
        (review,) = approve(p, step(p, op))["calls"]
        result(p, review, {"verdict": "approve", "findings": []}, turn)
    return ops


@pytest.mark.parametrize("outcome", ["passed", "failed"])
def test_disjoint_spec_jobs_must_pass_combined_tests(tmp_path, monkeypatch, outcome):
    p = setup_team(tmp_path, spec=True)
    if outcome == "failed":
        (p[0] / "test_app.py").write_text(
            TEST
            + """    def test_unique_ids(self):
        try:
            from other import f as other_id
        except ModuleNotFoundError:
            return
        self.assertNotEqual(f(), other_id())
"""
        )
    real = os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not real:
        runner(monkeypatch, "passed", "passed", outcome)
    ops = pair(p)
    call(p, integrate(ops[0], ops[0]), deny=True)
    plan = call(p, integrate(*ops))
    assert "patch" not in plan
    call(p, integrate(*reversed(ops)), plan["digest"], deny=True)
    result = call(p, integrate(*ops), plan["digest"])
    assert result["state"] == outcome and result["accepted"] is False
    if real:
        assert result["tests"] == (2 if outcome == "passed" else 3)
    assert {f.name for f in Path(result["worktree"]).glob("*.py")} == {
        "app.py",
        "test_app.py",
        "other.py",
        "test_other.py",
    }
    if outcome == "passed":
        assert Path(result["artifact"]).read_text() == result["patch"]
        assert "app.py" in result["patch"] and "other.py" in result["patch"]
    else:
        assert result["next"] == "combined-failure" and result["patch_sha256"] is None
        assert "patch" not in result and "artifact" not in result
    assert "[x]" not in (p[0] / FEATURE / "tasks.md").read_text()


@pytest.mark.parametrize("failure", ["zero", "stale", "docker"])
def test_unverified_execution_blocks_reuse(tmp_path, monkeypatch, failure):
    p = setup_team(tmp_path)
    op = proposal(p)
    result(p, op, change())
    body = step(p, op)
    preview = call(p, body)

    def fail(files, profile, *, current):
        assert call(p)["code"][op["token"]]["next"] == "checking"
        call(p, body, preview["digest"], deny=True)
        if failure == "docker":
            raise ValueError("unavailable")
        if failure == "stale":
            (p[0] / "app.py").write_text("owner edits")
        current()
        return {"status": "passed", "tests": 0}

    monkeypatch.setattr(testbox, "preflight", lambda profile: None)
    monkeypatch.setattr(testbox, "run_tests", fail)
    call(p, body, preview["digest"], deny=True)
    assert call(p)["code"][op["token"]]["next"] == "blocked"
    call(p, integrate(op), deny=True)
    call(p, step(p, op), deny=True)


def test_tampered_worktree_cannot_enter_review(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    runner(monkeypatch, "passed")
    op = proposal(p)
    result(p, op, change())
    receipt = approve(p, step(p, op))
    (Path(receipt["worktree"]) / "app.py").write_text("# changed")
    call(p, step(p, op), deny=True)


def test_preflight_failure_keeps_reservation_unused(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    op = proposal(p)
    result(p, op, change())
    preview = call(p, step(p, op))

    def unavailable(profile):
        raise ValueError("missing image")

    monkeypatch.setattr(testbox, "preflight", unavailable)
    call(p, step(p, op), preview["digest"], deny=True)
    assert call(p, step(p, op)) == preview and not Path(preview["worktree"]).exists()


def test_changed_context_cannot_bypass_current_attempt(tmp_path):
    p = setup_team(tmp_path)
    op = proposal(p)
    result(p, op, change())
    (p[0] / "more.py").write_text("extra=True")
    changed = {**SCOPE, "context": ["test_app.py", "more.py"]}
    call(p, {**order(p), "code": {REQUEST: changed}}, deny=True)
    (p[0] / "different.md").write_text("Another feature")
    call(p, {**order(p), "request": "different.md", "code": {"different.md": changed}}, deny=True)


def test_overlarge_repair_is_not_recorded_as_a_usable_review(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    runner(monkeypatch, "passed")
    op = proposal(p)
    result(p, op, change())
    approve(p, step(p, op))
    (review,) = approve(p, step(p, op))["calls"]
    objection = {"path": "app.py", "line": 2, "message": "Revise this. " * 1800}
    result(p, review, {"verdict": "request_changes", "findings": [objection]}, LATER, deny=True)
    assert call(p)["pending"][0]["token"] == review["token"]


def test_replaced_store_cannot_receive_private_reply(tmp_path, monkeypatch):
    from alveo.orchestration import chat_delivery

    p = setup_team(tmp_path)
    op = proposal(p)
    original = chat_delivery.publish_packet

    def swapped(store, *args, **kwargs):
        store.rename(store.with_name("old"))
        store.mkdir(mode=0o700)
        return original(store, *args, **kwargs)

    monkeypatch.setattr(chat_delivery, "publish_packet", swapped)
    result(p, op, change(), deny=True)
    assert not list(p[1].glob("task-*.md"))


def test_stale_reassignment_cannot_reactivate_old_attempt(tmp_path):
    p = setup_team(tmp_path)
    op = proposal(p)
    result(p, op, change())
    (p[0] / "test_app.py").write_text("# new baseline")
    (p[0] / "another.md").write_text("API correction")
    request = {
        **order(p),
        "request": "another.md",
        "code": {"another.md": {"editable": ["app.py"]}},
    }
    preview = call(p, request)
    assert op["token"] in preview["operation"]["supersedes"]
    (p[0] / "test_app.py").write_text(TEST)
    call(p, request, preview["digest"], deny=True)
    (p[0] / "test_app.py").write_text("# new baseline")
    (new,) = approve(p, request)["calls"]
    (p[0] / "test_app.py").write_text(TEST)
    result(p, new, change(2), LATER)
    call(p, step(p, op), deny=True)
    assert call(p, step(p, new))["stage"] == "test"


def test_unknown_combination_keeps_files_reserved(tmp_path, monkeypatch):
    p = setup_team(tmp_path)
    runner(monkeypatch, "passed")
    op = proposal(p)
    result(p, op, change())
    approve(p, step(p, op))
    (review,) = approve(p, step(p, op))["calls"]
    result(p, review, {"verdict": "approve", "findings": []}, LATER)
    (p[0] / "other.md").write_text("API correction")
    request = {**order(p), "request": "other.md", "code": {"other.md": SCOPE}}

    def unknown(*args, **kwargs):
        call(p, request, deny=True)
        raise ValueError("unverified")

    monkeypatch.setattr(testbox, "run_tests", unknown)
    call(p, integrate(op), call(p, integrate(op))["digest"], deny=True)
    call(p, request, deny=True)
