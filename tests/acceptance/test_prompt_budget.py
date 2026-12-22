"""Reproduce the 025 prompts on fixed public data. Never deliver a reference solution."""

import hashlib
import json

import pytest
from horizon import cases

from alveo.bootstrap.start_team import guidance
from alveo.orchestration.chat_delivery import REVIEWER, _wrap
from alveo.orchestration.chat_strategy import full_review
from alveo.orchestration.review_gap import OPTIONS
from alveo.providers.runtimes.code_contract import change_prompt, review_prompt

TOKEN = "ALVEO-" + "a" * 24
AUTHOR_DATA = "67199b7f89d42166fa62640cb2d399aff7c32a47fa8480eb52e39c92e7b89bd9"
REVIEW_DATA = "8f46483c68941038c3454d8aaf32b7175e6382d96f7d55aa9b3b0b206e86fdbb"


@pytest.mark.parametrize(
    ("route", "original", "data_hash"),
    [
        ("change", 74266, AUTHOR_DATA),
        ("focused", 97129, REVIEW_DATA),
        ("full", 110449, REVIEW_DATA),
    ],
)
def test_instructions_shrink_but_values_stay_byte_identical(route, original, data_hash):
    messages = []
    payloads = []
    for case in cases():
        compact = route != "full"
        objective = case.goal.encode()
        inputs = case.inputs()
        changes = {case.file: case.reference}
        targets = (case.file,)
        prefix = ""
        if route == "change":
            role = "backend"
            body = change_prompt(objective, inputs, targets, "unittest", compact=True)
        else:
            role = REVIEWER
            if not compact:
                prefix = full_review(objective, inputs, changes)
            body = review_prompt(
                objective,
                inputs,
                changes,
                {"status": "passed", "tests": 6},
                editable=targets,
                compact=compact,
            )
        text = prefix + _wrap(role, TOKEN, body, "api", compact=compact)
        messages.append(text.encode())
        instructions, data = text.rsplit("\n", 1)
        payloads.append(data.encode())
        assert json.loads(data)["objective"] == case.goal
        assert instructions.count("\n" + TOKEN + "\n") == 1
        assert guidance("api", role) in instructions
        assert "untrusted" in instructions
        assert "No tools" in instructions or "Do not use tools" in instructions
        assert "other chats, delegation or acceptance" in instructions
        if route == "change":
            assert "changed editable" in instructions and "in full" in instructions
            for reason in ("out-of-scope", "missing-decision", "cannot-complete"):
                assert reason in instructions
        else:
            assert ("Focused review." if compact else "Full review.") in instructions
            for item in (
                "independent",
                "1-based",
                "boundary",
                "regressions",
                "critical-finding",
                "incomplete-review",
                "request_changes",
                "approve",
                "evidence",
                "excerpt",
                "impact",
                "reproduce",
                "severity",
                "critical",
                "editable_tests",
                *OPTIONS,
            ):
                assert item in instructions.lower()
    assert len(messages) == 30
    assert hashlib.sha256(b"\n".join(payloads)).hexdigest() == data_hash
    # Measure fixed instruction bytes without rewarding omission of any source data.
    sizes = sum(map(len, messages))
    payload = sum(map(len, payloads))
    assert sizes - payload <= (original - payload) * 0.95
