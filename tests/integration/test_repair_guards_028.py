"""ADR-086 negative cases for reproduction authority, freshness and replay."""

import os

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
    LAST,
    LATER,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
    start,
    testbox,
)
from test_checked_repair_028 import OPTIONS, refused
from test_group_advance import advance as continuation

from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.checked_repair import PATH


def test_public_failure_repair_does_not_activate_the_review_only_example(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    runner(monkeypatch, "failed", "passed", "passed")
    group, op = start(paths, **OPTIONS)
    result(paths, op, change(2))
    assert advance(paths, group, op, "test")["state"] == "failed"

    def unexpected(*args, **kwargs):
        pytest.fail("No independent request for changes activated this regression")

    monkeypatch.setattr(testbox, "run_probe", unexpected)
    (fix,) = advance(paths, group, op, "repair")["calls"]
    assert PATH not in fix["args"]["prompt"]
    result(paths, fix, change(), FIXED)
    assert advance(paths, group, fix, "test")["state"] == "passed"
    (review,) = advance(paths, group, fix, "review")["calls"]
    assert PATH not in review["args"]["prompt"]
    result(paths, review, APPROVE, LAST)
    assert call(paths, {**integrate(fix), "group": group})["state"] == "passed"


def test_unrendered_comment_is_not_part_of_the_grant(tmp_path):
    paths = configured(tmp_path)
    body = {**order(paths), "mode": "balanced", **OPTIONS}
    call(paths, {**body, "repair_check": "f() == 1 # operator notes"}, deny=True)


def test_source_change_after_red_blocks_reservation_and_retry(tmp_path, monkeypatch):
    paths, group, op, _ = refused(tmp_path, monkeypatch)
    seen = []

    def modify(files, *, current):
        current()
        seen.append(files)
        (paths[0] / "app.py").write_text("# changed during the probe")
        return {"tests": 1, "status": "failed"}, True

    monkeypatch.setattr(testbox, "run_probe", modify)
    for _ in range(2):
        advance(paths, group, op, "repair", deny=True)
    assert len(seen) == 1
    with chat_history(*paths) as log:
        assert [x["state"] for x in log.records if x["kind"] == "reproduction"] == [
            "checking",
            "blocked",
        ]


def test_red_after_repair_blocks_fresh_review(tmp_path, monkeypatch):
    paths, group, op, _ = refused(tmp_path, monkeypatch)
    probes = []

    def always_red(files, *, current):
        current()
        probes.append(files)
        return {"tests": 1, "status": "failed"}, True

    monkeypatch.setattr(testbox, "run_probe", always_red)
    (fix,) = advance(paths, group, op, "repair")["calls"]
    result(paths, fix, change(), FIXED)
    advance(paths, group, fix, "test", deny=True)
    advance(paths, group, fix, "review", deny=True)
    assert len(probes) == 2 and not call(paths)["pending"]


def test_group_reproduces_mixed_pair_error_and_only_integrates_the_fix(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    root = paths[0]
    root.joinpath("app.py").write_text("def f(rows):\n    return rows\n")
    root.joinpath("test_app.py").write_text(
        "import unittest\nfrom app import f\nclass Test(unittest.TestCase):\n"
        "    def test_pair(self): self.assertEqual(f([(2, 4), (0, 3)]), [(0, 3), (2, 4)])\n"
    )
    check = "f([(2, 4), [0, 3]]) == [(0, 3), (2, 4)]"
    group, op = start(paths, evidence_review=True, repair_check=check)
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1":
        runner(monkeypatch, "passed", "passed", "passed")

        def probe(files, *, current):
            current()
            red = "sorted(rows)" in files["app.py"]
            return {"status": "failed" if red else "passed", "tests": 1}, red

        monkeypatch.setattr(testbox, "run_probe", probe)

    def submit(author, expression, turn):
        body = change()
        body["files"][0]["content"] = f"def f(rows):\n    return {expression}\n"
        result(paths, author, body, turn)
        assert call(paths, continuation(paths, group))["step"] == "review"
        (review,) = call(paths, continuation(paths, group, refresh=True))["calls"]
        return review

    review = submit(op, "sorted(rows)", FIXED)
    finding = {
        "path": "app.py",
        "line": 2,
        "message": "Normalize the pair representations before sorting.",
        "evidence": {
            "severity": "normal",
            "excerpt": "return sorted(rows)",
            "impact": "TypeError on mixed tuple and list input",
            "reproduce": check,
        },
    }
    result(paths, review, {"verdict": "request_changes", "findings": [finding]}, LATER)
    cmd = continuation(paths, group, refresh=True)
    repair = call(paths, cmd)
    assert repair["reproduction"] == "verified"
    call(paths, cmd, deny=True)
    (fix,) = repair["calls"]
    assert fix["args"]["threadId"] == op["args"]["threadId"]
    reviewer = submit(fix, "sorted((a, b) for a, b in rows)", LAST)
    assert reviewer["args"]["threadId"] == review["args"]["threadId"]
    result(paths, reviewer, APPROVE, LAST)
    patch = call(paths, continuation(paths, group))
    assert patch["state"] == "passed" and PATH not in patch["patch"]
