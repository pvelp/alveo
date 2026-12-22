"""ADR-084 through CLI, persisted grants, replay and the unittest boundary."""

import ast
import json
import os
from uuid import uuid4

import pytest
from test_balanced import APPROVE, REQUEST, call, change, configured, result
from test_decision_context import FACT, NEXT, first
from test_group_advance import advance

from alveo.providers.runtimes import testbox

GAP = {"stop": "incomplete-review", "gap": "insufficient-coverage"}
OBJECTIVE = (
    "Apply the earlier Amber member discount when member is true. "
    "Subtract the agreed fixed amount once."
)
ORIGINAL = "def price(days, member):\n    return days * 20\n"
PUBLIC = (
    "import unittest\nfrom app import price\nclass Fare(unittest.TestCase):\n"
    "    def test_base(self):\n        self.assertEqual(price(3, False), 60)\n"
    "    def test_more(self):\n        self.assertEqual(price(5, False), 100)\n"
)
CORRECT = "def price(days, member):\n    return days * 20 - 17 * member\n"
PARTIAL = "def price(days, member):\n    return days * 20 - 17 * (member and days == 3)\n"


def setup(tmp_path, monkeypatch):
    p = configured(tmp_path)
    # Only the historical decision uses the previous scripted fixture.
    with monkeypatch.context() as prior:
        body = first(p, prior)
    body.update(
        review_from="auto",
        behavior_checks=True,
        combined_checks=True,
        coverage_recovery=True,
        review_recovery=True,
        repair_limit=0,
    )
    root = p[0]
    (root / NEXT).write_text(OBJECTIVE)
    (root / "app.py").write_text(ORIGINAL)
    (root / "test_app.py").write_text(PUBLIC)
    return p, body


def capture(monkeypatch, *, fail_at=0, wrong_count_at=0, docker=False):
    runs = []
    actual = testbox.run_tests
    live = docker and os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1"
    if not live:
        monkeypatch.setattr(testbox, "preflight", lambda profile: None)

    def invoke(files, profile, *, current):
        runs.append(dict(files))
        assert profile == "unittest"
        if live:
            return actual(files, profile, current=current)
        current()
        count = sum(
            isinstance(node, ast.FunctionDef) and node.name.startswith("test")
            for name, source in files.items()
            if name.startswith("test")
            for node in ast.walk(ast.parse(source))
        )
        return {
            "status": "failed" if len(runs) == fail_at else "passed",
            "tests": count - int(len(runs) == wrong_count_at),
        }

    monkeypatch.setattr(testbox, "run_tests", invoke)
    return runs


def submit(p, body, source=CORRECT):
    preview = call(p, body)
    job = call(p, body, preview["digest"])
    (author,) = job["calls"]
    assert FACT not in str(author)
    answer = change()
    answer["files"][0]["content"] = source
    result(p, author, answer, str(uuid4()))
    return job["group"], author, preview


def assessment(p, group, expected):
    request = advance(p, group)
    checked = call(p, request)
    assert checked["state"] == "refresh" and checked["step"] == "review"
    assert not checked["calls"]
    assert checked["checks"] == [{"task": NEXT, "state": "passed", "tests": expected}]
    call(p, request, deny=True)
    (review,) = call(p, advance(p, group, refresh=True))["calls"]
    assert review["role"] == "quality-reviewer"
    data = json.loads(review["args"]["prompt"].rsplit("\n", 1)[1])
    assert data["test_report"] == {"status": "passed", "tests": expected}
    return review


@pytest.mark.parametrize("recover", [True, False])
def test_one_launch_per_stage_and_only_activated_checks_at_integration(
    tmp_path, monkeypatch, recover
):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch, docker=True)
    group, author, plan = submit(p, body)
    grant = plan["operation"]["grant"]
    assert plan["combined_tests"] == 3
    assert len(grant["bundle"]) == len(grant["reserve"]) == 64
    assert plan["reserve"]["combined_tests"] == 4
    assert plan["reserve"]["sha256"] == grant["reserve"] != grant["bundle"]
    primary, reserve = plan["behavior"]["example"], plan["reserve"]["example"]
    assert primary.startswith("price(3, True) -> 43 ")
    assert reserve.startswith("price(5, True) -> 83 ")
    assert primary not in str(author) and reserve not in str(author)
    review = assessment(p, group, 3)
    assert len(runs) == 1
    assert primary in review["args"]["prompt"] and reserve not in review["args"]["prompt"]
    assert "price(5, True)" not in str(runs[0])
    assert call(p)["code"][author["token"]]["test"]["bundle"] == grant["bundle"]
    if recover:
        result(p, review, GAP, str(uuid4()))
        second = assessment(p, group, 4)
        assert len(runs) == 2
        assert second["args"]["threadId"] == review["args"]["threadId"]
        prompt = second["args"]["prompt"]
        assert primary in prompt and reserve in prompt and FACT in prompt
        assert "Full review." in prompt and "Reassessment" in prompt
        assert "Verified reserve evidence" in prompt
        assert call(p)["code"][author["token"]]["test"]["bundle"] == grant["reserve"]
        review = second
    result(p, review, APPROVE, str(uuid4()))
    patch = call(p, advance(p, group))
    assert patch["state"] == "passed" and not patch["accepted"]
    assert patch["tests"] == 3 + int(recover)
    assert "test_" not in patch["patch"]
    assert len(runs) == 2 + int(recover) and runs[-1] == runs[-2]
    for files in runs:
        assert files["app.py"] == CORRECT and files["test_app.py"] == PUBLIC
    assert (p[0] / "app.py").read_text() == ORIGINAL
    assert (p[0] / "test_app.py").read_text() == PUBLIC
    assert call(p, advance(p, group))["state"] == "patch"


@pytest.mark.parametrize("fail_at", [1, 2])
def test_failing_example_blocks_approval_without_author_retry(tmp_path, monkeypatch, fail_at):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch, fail_at=fail_at, docker=True)
    wrong = ORIGINAL.replace("days * 20", "20 * days")
    group, _, _ = submit(p, body, wrong if fail_at == 1 else PARTIAL)
    if fail_at == 2:
        review = assessment(p, group, 3)
        result(p, review, GAP, str(uuid4()))
    stopped = call(p, advance(p, group))
    assert stopped["state"] == "exhausted" and not stopped["calls"]
    assert stopped["checks"][-1]["state"] == "failed"
    assert not call(p, advance(p, group, refresh=True))["calls"]
    assert len(runs) == fail_at and not call(p)["pending"]


def test_second_stop_cannot_activate_a_third_review(tmp_path, monkeypatch):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch)
    group, _, _ = submit(p, body)
    for count in (3, 4):
        result(p, assessment(p, group, count), GAP, str(uuid4()))
    stopped = call(p, advance(p, group, refresh=True))
    assert stopped["state"] == "blocked" and not stopped["calls"]
    assert len(runs) == 2 and not call(p)["pending"]


def test_legacy_grant_keeps_separate_checks_and_no_extra_authority(tmp_path, monkeypatch):
    p, body = setup(tmp_path, monkeypatch)
    for key in ("combined_checks", "coverage_recovery", "review_recovery"):
        del body[key]
    runs = capture(monkeypatch)
    group, _, plan = submit(p, body)
    assert "bundle" not in plan["operation"]["grant"] and "reserve" not in plan
    review = assessment(p, group, 3)
    assert len(runs) == 2 and "test_app.py" not in runs[1]
    result(p, review, GAP, str(uuid4()))
    assert call(p, advance(p, group))["state"] == "blocked"
    assert len(runs) == 2


@pytest.mark.parametrize(
    "override",
    [
        {"combined_checks": False},
        {"behavior_checks": False},
        {"review_recovery": False},
        {"review_from": None},
        {"repair_limit": 1},
    ],
)
def test_reserve_requires_a_complete_preview(tmp_path, monkeypatch, override):
    p, body = setup(tmp_path, monkeypatch)
    capture(monkeypatch)
    call(p, {**body, **override}, deny=True)
    assert not call(p)["pending"]


def test_missing_reserve_and_changed_inputs_cannot_borrow_approval(tmp_path, monkeypatch):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch)
    preview = call(p, body)
    call(p, {**body, "coverage_recovery": False}, preview["digest"], deny=True)
    (p[0] / "test_app.py").write_text(PUBLIC.split("    def test_more")[0])
    call(p, body, deny=True)
    call(p, body, preview["digest"], deny=True)
    assert not runs and not call(p)["pending"]


@pytest.mark.parametrize("recovery", [False, True])
def test_preview_rejects_an_unrunnable_combined_snapshot(tmp_path, monkeypatch, recovery):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch)
    # 64 files is legal. The last generated check would be file number 65.
    names = [f"test{i}.py" for i in range(63 - int(recovery))]
    for name in names:
        (p[0] / name).write_text(PUBLIC)
    scope = {"editable": ["app.py"], "context": names}
    body.update(code={NEXT: scope}, coverage_recovery=recovery)
    call(p, body, deny=True)
    scope["context"] = names[:-1]
    allowed = call(p, body)
    assert allowed["combined_tests"] == 2 * len(scope["context"]) + 1
    assert not runs and not call(p)["pending"]


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_wrong_count_stops_before_review_or_integration(tmp_path, monkeypatch, stage):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch, wrong_count_at=stage)
    group, _, _ = submit(p, body)
    if stage >= 2:
        result(p, assessment(p, group, 3), GAP, str(uuid4()))
    if stage == 3:
        result(p, assessment(p, group, 4), APPROVE, str(uuid4()))
    call(p, advance(p, group), deny=True)
    assert not call(p)["pending"] and len(runs) == stage
    assert call(p, advance(p, group, refresh=True))["state"] == "blocked"
    assert len(runs) == stage


@pytest.mark.parametrize(
    "reply",
    [
        {"stop": "critical-finding"},
        {"stop": "incomplete-review"},
        {"stop": "incomplete-review", "gap": "missing-example"},
        {"stop": "incomplete-review", "gap": "missing-rule"},
        {"stop": "incomplete-review", "gap": "conflicting-evidence"},
    ],
)
def test_unrelated_stop_never_spends_reserve(tmp_path, monkeypatch, reply):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch)
    group, _, _ = submit(p, body)
    review = assessment(p, group, 3)
    receipt = result(p, review, reply, str(uuid4()))
    assert not receipt.get("reassess")
    stop = call(p, advance(p, group, refresh=True))
    assert stop["state"] == "blocked" and not stop["calls"] and len(runs) == 1


def test_invalidated_decision_after_stop_never_executes_reserve(tmp_path, monkeypatch):
    p, body = setup(tmp_path, monkeypatch)
    runs = capture(monkeypatch)
    group, _, _ = submit(p, body)
    review = assessment(p, group, 3)
    result(p, review, GAP, str(uuid4()))
    command = advance(p, group)
    (p[0] / REQUEST).write_text("Decision: " + FACT.replace("17", "18"))
    call(p, command, deny=True)
    assert len(runs) == 1 and not call(p)["pending"]


def test_reserve_does_not_allow_replaying_original_test_receipt(tmp_path, monkeypatch):
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history

    p, body = setup(tmp_path, monkeypatch)
    capture(monkeypatch)
    group, author, _ = submit(p, body)
    review = assessment(p, group, 3)
    with chat_history(*p) as log:
        event = replay(log).attempts[author["token"]].test
    result(p, review, GAP, str(uuid4()))
    with chat_history(*p) as log:
        board = replay(log)
        with pytest.raises(ValueError):
            board.apply(event)
        with pytest.raises(ValueError):
            board.apply(event.model_copy(update={"bundle": None}))
