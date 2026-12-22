"""Contracts for the linked room planner comparison."""

import ast
import json

import pytest
from product_027 import COUNT, GOALS, REFERENCE, hidden, snapshot

from alveo.providers.runtimes import code_contract


def test_only_the_arms_actual_output_and_new_stub_seed_the_next_edit():
    first = "def busy(rows):\n    return [*rows]\n"
    second = first + "\ndef free(rows, opening, closing):\n    return []\n"
    assert snapshot(2, first)["room2.py"].startswith(first)
    assert snapshot(3, second)["room3.py"].startswith(second)
    for n, prior in [(0, None), (4, second), (1, first), (2, None), (3, "")]:
        with pytest.raises(ValueError):
            snapshot(n, prior)


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_cumulative_public_and_withheld_checks_are_partitioned(stage):
    src = f"room{stage}.py"
    files = snapshot(stage, REFERENCE[stage - 2] if stage > 1 else None)
    tests = files[f"test_room{stage}.py"]
    withheld = hidden(stage)
    assert files.keys() == {src, f"test_room{stage}.py"}
    prompt = code_contract.change_prompt(GOALS[stage - 1].encode(), files, (src,), "unittest")
    payload = json.loads(prompt.splitlines()[-1])
    assert payload["files"] == files and payload["editable"] == [src]
    assert REFERENCE[stage - 1] != files[src]

    def cases(suite):
        return {
            tuple(ast.dump(stmt) for stmt in node.body)
            for node in ast.walk(ast.parse(suite))
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        }

    assert len(cases(tests)) == len(cases(withheld)) == COUNT * stage
    assert cases(tests).isdisjoint(cases(withheld))
    assert b"Withheld" not in prompt
    if stage > 1:
        previous = snapshot(stage - 1, REFERENCE[0] if stage == 3 else None)
        assert cases(previous[f"test_room{stage - 1}.py"]) < cases(tests)
        assert cases(hidden(stage - 1)) < cases(withheld)
