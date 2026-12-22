"""One independently confirmed reference correction, never a new verdict."""

from copy import deepcopy

import pytest
from test_balanced import (
    APPROVE,
    LATER,
    REVIEW,
    REVISE,
    advance,
    call,
    change,
    configured,
    result,
    runner,
    start,
)
from test_team_chat import DEV, NEXT, thread


def setup(tmp_path, monkeypatch, limit=1):
    p = configured(tmp_path, limit)
    runs = runner(monkeypatch, "passed")
    group, op = start(p)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    missing = deepcopy(REVISE)
    del missing["findings"][0]["evidence"]["excerpt"]
    body = {"action": "reference", "token": review["token"], "thread": thread(p, REVIEW, NEXT)}
    return p, runs, group, op, review, missing, body


def test_reviewer_corrects_only_the_excerpt(tmp_path, monkeypatch):
    p, runs, group, op, review, missing, body = setup(tmp_path, monkeypatch)
    call(p, body, deny=True)
    gap = result(p, review, missing)
    assert gap["state"] == "reference-required" and not gap.get("calls")
    result(p, review, APPROVE, LATER, deny=True)
    call(p, {**body, "thread": thread(p, DEV, NEXT)}, deny=True)
    preview = call(p, body)
    assert preview["state"] == "preview"
    (fix,) = call(p, body, preview["digest"])["calls"]
    assert fix["args"]["threadId"] == REVIEW
    call(p, body, deny=True)
    result(p, fix, REVISE, NEXT, deny=True)
    assert result(p, fix, REVISE, LATER)["state"] == "request_changes"
    assert len(runs) == 1 and call(p)["code"][op["token"]]["next"] == "repair"
    result(p, fix, REVISE, LATER, deny=True)


def test_reference_must_still_match_revision(tmp_path, monkeypatch):
    p, _, _, _, review, missing, body = setup(tmp_path, monkeypatch)
    result(p, review, missing)
    digest = call(p, body)["digest"]
    (p[0] / "app.py").write_text("def f(): return 42\n")
    call(p, body, digest, deny=True)


@pytest.mark.parametrize("reason", ["critical", "analysis", "outside", "absent"])
def test_do_not_reconstruct_assessment(tmp_path, monkeypatch, reason):
    p, _, _, _, review, missing, body = setup(tmp_path, monkeypatch)
    finding = missing["findings"][0]
    if reason == "absent":
        del finding["evidence"]
        assert result(p, review, missing)["state"] == "failed"
    else:
        if reason == "critical":
            finding["evidence"]["severity"] = "critical"
        if reason == "analysis":
            del finding["evidence"]["impact"]
        if reason == "outside":
            finding["line"] = 5
        result(p, review, missing, deny=True)
    call(p, body, deny=True)


@pytest.mark.parametrize(
    "reason", ["verdict", "changed", "incomplete-review", "critical-finding", "missing"]
)
def test_failed_correction_is_terminal(tmp_path, monkeypatch, reason):
    p, _, group, _, review, missing, body = setup(tmp_path, monkeypatch)
    result(p, review, missing)
    fix = call(p, body, call(p, body)["digest"])["calls"][0]
    altered = deepcopy(REVISE)
    altered["findings"][0]["message"] = "Different defect"
    response = {"changed": altered, "verdict": APPROVE, "missing": missing}.get(
        reason, {"stop": reason}
    )
    stopped = result(p, fix, response, LATER)
    assert stopped["state"] == "failed" and stopped["stop_reason"] == (
        "critical-finding" if reason == "critical-finding" else "incomplete-review"
    )
    assert call(p)["groups"][group]["state"] == "blocked"
    result(p, fix, REVISE, LATER, deny=True)


def test_no_extra_turn_after_allowance_is_exhausted(tmp_path, monkeypatch):
    p, _, _, _, review, missing, body = setup(tmp_path, monkeypatch, 0)
    assert result(p, review, missing)["state"] == "failed"
    call(p, body, deny=True)


def test_changed_mutation_profile_stops_correction(tmp_path, monkeypatch):
    from test_mutation_delivery import proposed

    from alveo.providers.runtimes import mutations, testbox

    p = configured(tmp_path)
    runner(monkeypatch, "passed")
    monkeypatch.setattr(
        testbox, "run_probe", lambda files, **kw: ({"status": "failed", "tests": 1}, True)
    )
    group, op = proposed(p)
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    missing = deepcopy(REVISE)
    del missing["findings"][0]["evidence"]["excerpt"]
    assert result(p, review, missing)["state"] == "reference-required"
    monkeypatch.setattr(mutations, "profile_identity", lambda: "changed")
    call(
        p,
        {"action": "reference", "token": review["token"], "thread": thread(p, REVIEW, NEXT)},
        deny=True,
    )
