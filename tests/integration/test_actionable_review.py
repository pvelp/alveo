"""ADR-085. Keep unresolved requirements and optional improvements distinct."""

from uuid import uuid4

import pytest
from test_balanced import APPROVE, call, change, configured, result, runner, start
from test_group_advance import advance

CASE = {"kind": "empty-input", "path": "app.py", "line": 2}
STOP = {"stop": "incomplete-review", "gap": "insufficient-coverage"}
ADVICE = {**APPROVE, "advice": CASE}


def ready(tmp_path, monkeypatch, opted=True):
    p = configured(tmp_path)
    runner(monkeypatch, "passed", "passed")
    group, author = start(p, evidence_review=opted, repair_limit=0)
    result(p, author, change())
    assert call(p, advance(p, group))["state"] == "refresh"
    (review,) = call(p, advance(p, group, refresh=True))["calls"]
    assert ("Optional advice" in review["args"]["prompt"]) is opted
    return p, group, author["token"], review


def test_advice_requires_explicit_approval_and_survives_restart(tmp_path, monkeypatch):
    p, group, token, review = ready(tmp_path, monkeypatch)
    r = result(p, review, ADVICE, str(uuid4()))
    assert r["state"] == "approve" and r["advice"] == CASE
    assert call(p)["code"][token]["advice"] == CASE
    assert call(p, advance(p, group))["state"] == "passed"
    assert call(p, advance(p, group))["state"] == "patch"


def test_actionable_stop_cannot_request_an_identical_review(tmp_path, monkeypatch):
    p, group, token, review = ready(tmp_path, monkeypatch)
    r = result(p, review, {**STOP, "scenario": CASE}, str(uuid4()))
    assert r["state"] == "failed" and r["scenario"] == CASE and not r.get("reassess")
    assert call(p)["code"][token]["scenario"] == CASE
    assert call(p, advance(p, group))["state"] == "blocked"


@pytest.mark.parametrize(
    "damage",
    [
        {"line": 0},
        {"line": 3},
        {"line": True},
        {"line": "2"},
        {"kind": "arbitrary"},
        {"path": "test_app.py"},
        {"path": "../app.py"},
        {"notes": "private"},
    ],
)
def test_bad_locations_or_free_text_cannot_validate(damage):
    from alveo.orchestration.review_gap import detail

    for key, base in (("scenario", STOP), ("advice", APPROVE)):
        with pytest.raises(ValueError):
            detail(
                {**base, key: {**CASE, **damage}},
                {"app.py": "def f():\n    return 1\n"},
                advice=key == "advice",
            )


@pytest.mark.parametrize(
    "response",
    [
        STOP,
        {**STOP, "advice": CASE},
        {**APPROVE, "scenario": CASE},
        {**ADVICE, "findings": [{"message": "bad"}]},
        {**ADVICE, "verdict": "request_changes"},
        {**STOP, "scenario": CASE, "gap": "conflicting-evidence"},
    ],
)
def test_ambiguous_decisions_are_not_authority(tmp_path, monkeypatch, response):
    p, group, token, review = ready(tmp_path, monkeypatch)
    result(p, review, response, str(uuid4()), deny=True)
    assert call(p)["code"][token]["integration"] is None
    assert call(p, advance(p, group))["state"] != "patch"


def test_legacy_reviewer_cannot_add_advice(tmp_path, monkeypatch):
    p, group, _, review = ready(tmp_path, monkeypatch, False)
    result(p, review, ADVICE, str(uuid4()), deny=True)
    assert call(p, advance(p, group))["state"] != "patch"


def floor_group(tmp_path, monkeypatch):
    from test_combined_evidence import NEXT, OBJECTIVE, PUBLIC, capture, setup, submit

    p, body = setup(tmp_path, monkeypatch)
    body["evidence_review"] = True
    (p[0] / NEXT).write_text(
        OBJECTIVE + " Days are nonnegative integers. Flags are booleans. "
        "Return nonnegative integer cents, preserving other rules and the signature."
    )
    (p[0] / "test_app.py").write_text(
        PUBLIC + "    def test_floor(self):\n        self.assertEqual(price(0, False), 0)\n"
    )
    runs = capture(monkeypatch, docker=True)
    group, author, plan = submit(
        p, body, "def price(days, member):\n    return max(0, days * 20 - 17 * member)\n"
    )
    assert (
        plan["reserve"]["condition"] == "zero-floor"
        and "price(0, True)" in plan["reserve"]["example"]
    )
    return p, group, author, runs


@pytest.mark.parametrize("kind", ["zero-floor", "flag-combination"])
def test_only_matching_new_evidence_can_resume(tmp_path, monkeypatch, kind):
    from test_combined_evidence import assessment

    p, group, author, runs = floor_group(tmp_path, monkeypatch)
    first = assessment(p, group, 4)
    assert "Verified public checks on this revision" in first["args"]["prompt"]
    assert "price(0, True)" not in first["args"]["prompt"]
    receipt = result(p, first, {**STOP, "scenario": {**CASE, "kind": kind}}, str(uuid4()))
    if kind != "zero-floor":
        assert not receipt.get("reassess")
        assert call(p, advance(p, group))["state"] == "blocked" and len(runs) == 1
        return
    assert receipt["reassess"]
    second = assessment(p, group, 5)
    assert first["args"]["threadId"] == second["args"]["threadId"]
    assert "price(0, True)" in second["args"]["prompt"]
    result(p, second, APPROVE, str(uuid4()))
    final = call(p, advance(p, group))
    assert final["state"] == "passed" and final["tests"] == 5
    assert len(runs) == 3 and runs[-1] == runs[-2]
    assert "scenario" not in call(p)["code"][author["token"]]


def test_opt_in_changes_digest_and_prohibits_retry_without_new_evidence(tmp_path):
    from test_chat_delivery import order

    p = configured(tmp_path)
    job = {**order(p), "mode": "balanced"}
    old = call(p, job)
    new = {**job, "evidence_review": True}
    assert call(p, new)["group"] != old["group"]
    call(p, new, old["digest"], deny=True)
    call(p, {**new, "review_recovery": True}, deny=True)
    call(p, {**new, "mode": "guided"}, deny=True)
    assert not call(p)["pending"]


@pytest.mark.parametrize(
    "final",
    [
        {"stop": "critical-finding"},
        {"stop": "incomplete-review", "gap": "missing-rule"},
        {**STOP, "scenario": CASE},
    ],
)
def test_second_stop_preserves_original_authority_and_only_displays_current_gap(
    tmp_path, monkeypatch, final
):
    from test_combined_evidence import assessment

    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history

    p, group, author, runs = floor_group(tmp_path, monkeypatch)
    first = assessment(p, group, 4)
    receipt = result(p, first, {**STOP, "scenario": {**CASE, "kind": "zero-floor"}}, str(uuid4()))
    second = assessment(p, group, 5)
    result(p, second, final, str(uuid4()))
    assert call(p)["code"][author["token"]].get("scenario") == final.get("scenario")
    assert call(p, advance(p, group))["state"] == "blocked" and len(runs) == 2
    with chat_history(*p) as log:
        board = replay(log)
        assert board.attempts[author["token"]].coverage_stop.turn == receipt["turn"]
