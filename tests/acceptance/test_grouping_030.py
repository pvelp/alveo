"""Frozen three-edit comparison. No external model or account access."""

import os

import pytest
from grouping_030 import BASE, CHECKS, GOALS, HIDDEN, REFERENCE, SCOPE, snapshot

from alveo.orchestration.chat_strategy import select
from alveo.providers.runtimes import chat_code, code_contract, testbox


def test_three_independent_edits_with_hidden_grading():
    scopes = [chat_code.Scope.model_validate(row) for row in SCOPE.values()]
    chat_code.disjoint(scopes)
    assert list(GOALS) == ["T001", "T002", "T003"]
    assert set(SCOPE) == set(GOALS)
    assert set(REFERENCE) == {s.editable[0] for s in scopes}
    assert set(BASE).isdisjoint(HIDDEN)
    assert len(BASE) == len(CHECKS) == len(HIDDEN) == 3
    for task, scope in zip(GOALS, scopes, strict=True):
        files = snapshot(task)
        assert set(files) == {*scope.editable, *scope.context}
        assert select(GOALS[task].encode(), scope, files)["path"] == "light"
        prompt = code_contract.change_prompt(GOALS[task].encode(), files, scope.targets, "unittest")
        assert all(text.encode() not in prompt for text in [*HIDDEN.values(), *REFERENCE.values()])
        assert not any(name.encode() in prompt for name in set(BASE) - set(files))


@pytest.mark.skipif(os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1", reason="Needs offline Docker")
def test_each_original_fails_and_reference_passes_both_suites():
    for task in GOALS:
        source = SCOPE[task]["editable"][0]
        for suite in (CHECKS, HIDDEN):
            test = "test_" + source
            for candidate, state in ((BASE, "failed"), (REFERENCE, "passed")):
                result = testbox.run_tests(
                    {source: candidate[source], test: suite[test]}, "unittest", current=lambda: None
                )
                assert result == {"status": state, "tests": 2}
