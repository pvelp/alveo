"""ADR-086, pinned examples in real Balanced reservations."""

import pytest
from test_balanced import (
    APPROVE,
    FIXED,
    LAST,
    LATER,
    REVISE,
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

OPTIONS = dict(evidence_review=True, repair_check="f() == 1")


def refused(tmp_path, monkeypatch):
    p = configured(tmp_path)
    seen = runner(monkeypatch, "passed", "passed", "passed")
    group, op = start(p, **OPTIONS)
    result(p, op, change(2))
    advance(p, group, op, "test")
    (review,) = advance(p, group, op, "review")["calls"]
    result(p, review, REVISE, LATER)
    return p, group, op, seen


def test_reproduced_once_and_rechecked_through_patch(tmp_path, monkeypatch):
    p, group, op, seen = refused(tmp_path, monkeypatch)
    probes = []

    def probe(files, *, current):
        current()
        probes.append(files)
        red = len(probes) == 1
        return {"tests": 1, "status": "failed" if red else "passed"}, red

    monkeypatch.setattr(testbox, "run_probe", probe)
    (fix,) = advance(p, group, op, "repair")["calls"]
    assert len(probes) == 1 and "return 2" in probes[0]["app.py"]
    assert "test_alveo_repair.py" in fix["args"]["prompt"]
    advance(p, group, op, "repair", deny=True)
    result(p, fix, change(), FIXED)
    assert advance(p, group, fix, "test")["state"] == "passed"
    (review,) = advance(p, group, fix, "review")["calls"]
    assert "test_alveo_repair.py" in review["args"]["prompt"]
    result(p, review, APPROVE, LAST)
    patch = call(p, {**integrate(fix), "group": group})
    assert patch["state"] == "passed" and "test_alveo_repair" not in patch["patch"]
    assert len(seen) == 3 and len(probes) == 3 and probes[1] == probes[2]
    assert "return 1" in probes[1]["app.py"]


@pytest.mark.parametrize("status,count", [("passed", 1), ("failed", 0), ("failed", 1)])
def test_no_repeat_on_inconclusive_probe(tmp_path, monkeypatch, status, count):
    p, group, op, _ = refused(tmp_path, monkeypatch)
    seen = []

    def probe(files, *, current):
        seen.append(files)
        return {"status": status, "tests": count}, False

    monkeypatch.setattr(testbox, "run_probe", probe)
    for _ in range(2):
        advance(p, group, op, "repair", deny=True)
    assert len(seen) == 1 and not call(p)["pending"]
    assert call(p)["groups"][group]["state"] == "blocked"


def test_preview_is_exact_and_cannot_extend_grants(tmp_path):
    p = configured(tmp_path)
    body = {**order(p), "mode": "balanced", **OPTIONS}
    plan = call(p, body)
    assert "self.assertEqual" in plan["repair_check"]["suite"]
    for flag in (
        {"repair_limit": 0},
        {"mode": "guided"},
        {"evidence_review": False},
        {"repair_check": "f(x()) == 1"},
        {"repair_check": "f.__call__() == 1"},
        {"repair_check": "f() == 1 or True"},
        {"repair_check": "f() == 1; pass"},
    ):
        call(p, {**body, **flag}, deny=True)
    call(p, {**body, "repair_check": "f() == 3"}, plan["digest"], deny=True)
