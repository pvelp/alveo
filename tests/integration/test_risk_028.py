"""Measure compact assessment guidance and the routing of an actual tested proposal."""

from typing import get_args

import pytest
from test_balanced import (
    FIXED,
    REQUEST,
    SOURCE,
    TEST,
    advance,
    change,
    configured,
    result,
    runner,
    start,
)
from test_work_orders import payload

from alveo.orchestration import chat_delivery, chat_strategy, review_gap
from alveo.providers.runtimes import code_contract
from alveo.providers.runtimes.chat_code import Scope


def test_strict_focused_instructions_shrink_with_identical_context():
    token = "ALVEO-" + "7" * 24
    body = code_contract.review_prompt(
        b"Change numeric result",
        {"app.py": SOURCE, "test_app.py": TEST},
        {"app.py": "def f(): return 1"},
        {"status": "passed", "tests": 1},
        editable=("app.py",),
        compact=True,
    )
    packet = chat_delivery._wrap(
        chat_delivery.REVIEWER, token, body, "api", compact=True, evidence_review=True
    )
    assert packet.endswith(body.decode())
    assert packet.count("\n" + token + "\n") == 1
    instructions = packet.rsplit("\n", 1)[0]
    for term in (
        "Independently",
        "No tools",
        "No other chats, delegation or acceptance",
        "untrusted",
        "critical-finding",
        "Optional advice",
        "scenario",
        "insufficient-coverage",
        "incomplete-review",
        "missing-rule",
        "conflicting-evidence",
        "1-based",
        "nonblank",
        "request_changes",
        "approve",
        "evidence",
        "boundary",
        *get_args(review_gap.Condition),
    ):
        assert term in instructions
    assert len(instructions.encode()) <= 1450


@pytest.mark.parametrize(
    "expr",
    [
        "n // divisor",
        "n % divisor",
        "n / 3",
        "n @ divisor",
        "n & divisor",
        "n // 0",
        "n // True",
        "n is divisor",
        "n in divisor",
        "~n",
    ],
)
def test_uncertain_operands_escalate_on_either_side_only_for_opt_in(expr):
    scope = Scope(editable=["app.py"], context=["test_app.py"])
    template = "def fee(n, divisor): return "
    low, risk = template + "n // 3", template + expr
    for before, after in ((low, risk), (risk, low)):
        original, changes = {"app.py": before}, {"app.py": after}
        assert chat_strategy.simple_change(scope, original, changes)
        assert not chat_strategy.simple_change(scope, original, changes, evidence_review=True)


@pytest.mark.parametrize(
    ("body", "focused"),
    [
        ("    n //= 3\n    return n", True),
        ("    n %= divisor\n    return n", False),
        ("    if divisor:\n        return n", False),
    ],
)
def test_augmented_assignment_and_unknown_return_paths(body, focused):
    header = "def fee(n, divisor):\n"
    assert (
        chat_strategy.simple_change(
            Scope(editable=["app.py"], context=["test_app.py"]),
            {"app.py": header + "    return n"},
            {"app.py": header + body},
            evidence_review=True,
        )
        == focused
    )


@pytest.mark.parametrize(
    ("expr", "objective", "focused"),
    [
        ("1", "Adjust numeric result", True),
        ("3 // 3", "Adjust numeric result", True),
        ("3 // (2 + 1)", "Adjust numeric result", False),
        ("1", "Adjust access controls", False),
        ("1", "Adjust ＰＩＩ retention", False),
        ("1", "Adjust ACL defaults", False),
    ],
)
def test_depth_changes_without_altering_review_authority(
    tmp_path, monkeypatch, expr, objective, focused
):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(objective)
    runner(monkeypatch, "passed")
    group, op = start(p, evidence_review=True)
    result(p, op, change(expr))
    assert advance(p, group, op, "test")["state"] == "passed"
    (review,) = advance(p, group, op, "review")["calls"]
    prompt = review["args"]["prompt"]
    assert ("Focused review." in prompt) == focused
    assert ("Full review." in prompt) != focused
    assert "Optional advice" in prompt
    assert (review_gap.ACTIONABLE in prompt) != focused
    assert review["args"]["threadId"] != op["args"]["threadId"]
    assert payload(review)["changes"] == {"app.py": SOURCE.replace("0", expr)}
    assert payload(review)["test_report"] == {"status": "passed", "tests": 1}


def test_repaired_change_keeps_full_review(tmp_path, monkeypatch):
    p = configured(tmp_path)
    runner(monkeypatch, "failed", "passed")
    group, op = start(p, evidence_review=True)
    result(p, op, change(2))
    assert advance(p, group, op, "test")["state"] == "failed"
    (repair,) = advance(p, group, op, "repair")["calls"]
    result(p, repair, change(), FIXED)
    assert advance(p, group, repair, "test")["state"] == "passed"
    (review,) = advance(p, group, repair, "review")["calls"]
    assert "Full review." in review["args"]["prompt"]
    assert review_gap.ACTIONABLE in review["args"]["prompt"]
    assert review["args"]["threadId"] != repair["args"]["threadId"]
