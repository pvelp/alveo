"""Mutation evidence in synthetic Balanced assignments and journal replay."""

import json

import pytest
from test_balanced import (
    APPROVE,
    LATER,
    REQUEST,
    REVIEW,
    SOURCE,
    TEST,
    advance,
    call,
    change,
    configured,
    integrate,
    order,
    result,
    runner,
)
from test_team_chat import approve
from test_work_orders import payload

from alveo.providers.runtimes import mutations, testbox


def assignment(p):
    return {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}}


def proposed(p, expression="2 - 1", *, enabled=True):
    body = assignment(p)
    if enabled:
        body["mutation_checks"] = True
    reservation = approve(p, body)
    (op,) = reservation["calls"]
    result(p, op, change(expression))
    return reservation["group"], op


@pytest.mark.parametrize(
    ("status", "assertion", "outcome"),
    [
        ("failed", True, "killed"),
        ("passed", False, "survived"),
        ("failed", False, "inconclusive"),
    ],
)
def test_only_independent_review_gets_sample_before_unmodified_retest(
    tmp_path, monkeypatch, status, assertion, outcome
):
    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed", "passed")
    postimage = {"app.py": "def f():\n    return 2 - 1\n", "test_app.py": TEST}
    probes = []

    def observe(files, *, current):
        current()
        assert runs == [postimage]
        probes.append(files)
        return {"status": status, "tests": 1}, assertion

    monkeypatch.setattr(testbox, "run_probe", observe)
    body = assignment(p)
    old = call(p, body)
    call(p, {**body, "mutation_checks": True}, old["digest"], deny=True)
    group, op = proposed(p)
    checked = advance(p, group, op, "test")
    expected = [{"path": "app.py", "line": 2, "operator": "arithmetic", "outcome": outcome}]
    assert checked["state"] == "passed" and checked["next"] == "review"
    assert checked["mutations"] == expected and not checked["accepted"]
    combined = {**integrate(op), "group": group}
    call(p, combined, deny=True)
    (review,) = advance(p, group, op, "review")["calls"]
    assert review["args"]["threadId"] == REVIEW
    assert json.dumps(expected, separators=(",", ":")) in review["args"]["prompt"]
    assert payload(review)["test_report"] == {"status": "passed", "tests": 1}
    assert payload(review)["changes"] == {"app.py": postimage["app.py"]}
    assert "mutations" not in payload(review)
    result(p, review, APPROVE, LATER)
    patch = call(p, combined)
    assert patch["patch"] and not patch["accepted"] and "mutations" not in patch
    assert runs == [postimage, postimage]
    assert probes == [{**postimage, "app.py": "def f():\n    return 2 + 1\n"}]
    assert (p[0] / "app.py").read_text() == SOURCE


@pytest.mark.parametrize("reason", ["disabled", "failed", "unsupported"])
def test_skip_without_passing_opted_in_mutable_change(tmp_path, monkeypatch, reason):
    p = configured(tmp_path)
    runner(monkeypatch, "failed" if reason == "failed" else "passed")
    monkeypatch.setattr(testbox, "run_probe", lambda *a, **k: pytest.fail("unexpected probe"))
    group, op = proposed(
        p, "1" if reason == "unsupported" else "2 - 1", enabled=reason != "disabled"
    )
    event = advance(p, group, op, "test")
    if reason == "unsupported":
        assert event["mutations"] == []
        (review,) = advance(p, group, op, "review")["calls"]
        assert "unsupported" in review["args"]["prompt"].lower()
    else:
        assert "mutations" not in event
    assert event["next"] == ("repair" if reason == "failed" else "review")


def test_uncertain_mutation_attempt_blocks_group_after_restart(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")

    def interrupted(files, *, current):
        raise ValueError("unverified")

    monkeypatch.setattr(testbox, "run_probe", interrupted)
    group, op = proposed(p)
    advance(p, group, op, "test", deny=True)
    assert call(p)["groups"][group]["state"] == "blocked"
    for step in ("test", "review", "repair"):
        advance(p, group, op, step, deny=True)


def test_incomplete_sample_cannot_be_journaled_as_passed(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    group, op = proposed(p)
    monkeypatch.setattr(mutations, "probe", lambda files, changes, *, tests, current: [])
    advance(p, group, op, "test", deny=True)
    assert call(p)["groups"][group]["state"] == "blocked"


@pytest.mark.parametrize("drift", ["before-test", "before-review", "sites"])
def test_stale_profile_or_mismatched_sites_cannot_reach_review(tmp_path, monkeypatch, drift):
    p = configured(tmp_path)
    runs = runner(monkeypatch, "passed")
    monkeypatch.setattr(
        testbox, "run_probe", lambda files, *, current: ({"status": "passed", "tests": 1}, False)
    )
    group, op = proposed(p)
    if drift != "before-test":
        advance(p, group, op, "test")
    if drift == "sites":
        monkeypatch.setattr(mutations, "sites", lambda files, changes: [])
    else:
        monkeypatch.setattr(mutations, "profile_identity", lambda: "changed")
    if drift == "before-test":
        advance(p, group, op, "test", deny=True)
        assert not runs
    advance(p, group, op, "review", deny=True)
    assert not call(p)["pending"]


def test_final_preview_requires_original_probe_identity(tmp_path, monkeypatch):
    from test_chat_accept import invoke

    from alveo.providers.runtimes import mutations

    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    monkeypatch.setattr(
        testbox, "run_probe", lambda *a, **k: ({"status": "passed", "tests": 1}, False)
    )
    group, op = proposed(p)
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    result(p, review, APPROVE, LATER)
    call(p, {**integrate(op), "group": group})
    assert invoke(p)["state"] == "preview"
    monkeypatch.setattr(mutations, "profile_identity", lambda: "drift")
    invoke(p, deny=True)
