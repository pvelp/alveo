"""Reassignment advice cannot repurpose a stopped Balanced grant."""

import pytest
from test_chat_cycle import cycle
from test_chat_delivery import ARCH, DEV, FEATURE, REVIEW, SCOPE, roster, setup_team
from test_coordinator import run, view
from test_team_chat import NEXT, approve, call, thread


def assignment(p, role):
    return {
        "action": "assign",
        "mode": "balanced",
        "threads": roster(p),
        "assigned": {"T001": role},
        "feature": FEATURE,
        "code": {"T001": SCOPE},
    }


def failed(p, author="architect", outcome="failed"):
    body = assignment(p, author)
    digest = call(p, body)["digest"]
    grant = call(p, body, digest)
    (work,) = grant["calls"]
    assert not view(p, "--feature", FEATURE)["decision"].get("reassignment")
    approve(
        p,
        {
            "action": "resolve",
            "outcome": outcome,
            "token": work["token"],
            "thread": thread(p, work["args"]["threadId"], NEXT),
            "turnStatus": "failed" if outcome == "failed" else "interrupted",
        },
    )
    return grant["group"], digest


def test_reassign_only_after_terminal_failure_with_fresh_approval(tmp_path):
    p = setup_team(tmp_path, spec=True)
    old, approval = failed(p)
    before = call(p)
    decision = view(p, "--feature", FEATURE, "--decisions")
    assert decision["owner_required"] and decision["action"] == "inspect"
    assert decision["reassignment"] == {
        "previous": "architect",
        "role": "backend",
        "task": "T001",
        "approval_required": True,
        "authorized": False,
    }
    assert "T001" in run(p, "--feature", FEATURE, "--decisions")
    assert all(value not in str(decision) for value in (DEV, ARCH, REVIEW, old, "app.py"))
    assert call(p) == before and cycle(p, group=old)["state"] == "blocked"
    new = assignment(p, "backend")
    call(p, new, approval, deny=True)
    planned = call(p, new)
    assert planned["state"] == "preview"
    assert planned["operation"]["grant"]["reviewer"] == REVIEW
    assert planned["calls"][0]["args"]["threadId"] == DEV
    assert call(p) == before
    replacement = call(p, new, planned["digest"])
    assert replacement["group"] != old and cycle(p, group=old)["state"] == "blocked"
    assert not view(p, "--feature", FEATURE)["decision"].get("reassignment")


@pytest.mark.parametrize("reason", ["cancelled", "no-specialist", "changed"])
def test_no_fallback_to_reviewer_or_unknown_scope(tmp_path, reason):
    p = setup_team(tmp_path, spec=True)
    failed(
        p,
        "backend" if reason == "no-specialist" else "architect",
        "cancelled" if reason == "cancelled" else "failed",
    )
    if reason == "changed":
        (p[0] / "app.py").write_text("# new owner scope")
    decision = view(p, "--feature", FEATURE, "--decisions")
    assert decision["owner_required"] and not decision.get("reassignment")
