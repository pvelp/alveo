"""Reproduce the room planner control without any model or private projects."""

import os

import pytest
from product_027 import COUNT, GOALS, REFERENCE, hidden, snapshot

from alveo.orchestration.checked_repair import PATH, render
from alveo.providers.runtimes import code_contract, testbox

EXAMPLE = "busy([(1, 3), [3, 5]]) == [(1, 5)]"


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_mixed_pairs_are_a_separate_diagnostic(stage):
    module = f"room{stage}.py"
    prior = REFERENCE[stage - 2] if stage > 1 else None
    files = snapshot(stage, prior)
    candidate = REFERENCE[stage - 1]
    broken = candidate.replace("sorted((a, b) for a, b in rows)", "sorted(rows)")
    assert broken != candidate
    suite = render(module, EXAMPLE)
    prompt = code_contract.change_prompt(GOALS[stage - 1].encode(), files, (module,), "unittest")
    assert PATH not in files and suite.encode() not in prompt
    assert "[(1, 3), [3, 5]]" in suite
    assert b"[(1, 3), [3, 5]]" not in prompt
    assert "[(1, 3), [3, 5]]" not in hidden(stage)
    if os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1":
        # Neither the original public suite nor the original private suite detects this bug.
        for tests in (files, {"test_private.py": hidden(stage)}):
            assert testbox.run_tests(
                tests | {module: broken}, "unittest", current=lambda: None
            ) == {"status": "passed", "tests": COUNT * stage}
        for source, failed in ((broken, True), (candidate, False)):
            assert testbox.run_probe({module: source, PATH: suite}, current=lambda: None) == (
                {"status": "failed" if failed else "passed", "tests": 1},
                failed,
            )
