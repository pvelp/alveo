"""Plan-compatible private assertion files, without importing candidate code."""

from dataclasses import replace

import pytest
from horizon import cases

from alveo.orchestration import behavior_evidence
from alveo.orchestration.review_context import _fact
from alveo.providers.runtimes.behavior import derive
from alveo.providers.runtimes.code_contract import _Report


def scenario():
    current = cases()[10]
    fact = _fact(cases()[0].goal)
    inputs = current.goal, fact, current.inputs(), current.file
    first = derive(*inputs)
    return (
        behavior_evidence.Plan(current.file, first, "a" * 64),
        derive(*inputs, reserve=True),
        current.inputs(),
    )


@pytest.mark.parametrize("recovery", [False, True])
def test_one_snapshot_pins_distinct_assertions(recovery):
    from alveo.orchestration.evidence_suite import bundle

    plan, reserve, files = scenario()
    before = files.copy()
    result = bundle(plan, reserve if recovery else None)
    prepared = result.overlay(files)
    assert files == before
    assert len(prepared) == len(files) + 1 + recovery
    assert result.tests == 7 + recovery
    assert plan.example.suite() in prepared.values()
    assert (reserve.suite() in prepared.values()) == recovery
    assert result.digest != bundle(plan, None if recovery else reserve).digest
    result.verify(_Report(status="passed", tests=result.tests))
    for count in (0, result.tests - 1, result.tests + 1):
        with pytest.raises(ValueError):
            result.verify(_Report(status="passed", tests=count))


@pytest.mark.parametrize("field", ["module", "function", "tests", "args"])
def test_foreign_or_duplicate_recovery_is_denied(field):
    from alveo.orchestration.evidence_suite import bundle

    plan, reserve, files = scenario()
    wrong = {"module": "alien", "function": "echo", "tests": 27, "args": plan.example.args}
    with pytest.raises(ValueError):
        bundle(plan, replace(reserve, **{field: wrong[field]}))


def test_case_insensitive_shadowing_never_overwrites_a_file():
    from alveo.orchestration.evidence_suite import bundle

    plan, reserve, files = scenario()
    selected = bundle(plan, reserve)
    for name in selected.overlay(files).keys() - files.keys():
        for key in [name, name.swapcase()]:
            with pytest.raises(ValueError):
                selected.overlay(files | {key: "existing"})


def test_unittest_discovery_checks_both_files_and_rejects_a_skip():
    import ast
    import os

    from alveo.orchestration.evidence_suite import bundle
    from alveo.providers.runtimes.testbox import run_tests

    plan, _, files = scenario()
    public = cases()[10]
    snapshot = bundle(plan).overlay(files)
    before = files.copy()
    valid = snapshot | {plan.source: public.reference}
    skipped = valid | {
        "test_alveo_requirement.py": valid["test_alveo_requirement.py"].replace(
            "    def test_example",
            "    @unittest.skip('deliberately skipped')\n    def test_example",
        )
    }
    for payload, expected in [(valid, "passed"), (snapshot, "failed"), (skipped, "failed")]:
        tests = [
            node.name
            for path, text in payload.items()
            if path.startswith("test_")
            for node in ast.walk(ast.parse(text))
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test")
        ]
        assert len(tests) == 7 and tests.count("test_example") == 1
        if os.getenv("ALVEO_TEST_CHAT_DOCKER") == "1":
            result = run_tests(payload, "unittest", current=lambda: None)
            assert result == {"status": expected, "tests": 7}
    assert files == before


def test_rebuild_validates_frozen_inputs_and_the_second_outcome():
    from alveo.orchestration.evidence_suite import bundle, rebuild

    plan, reserve, files = scenario()
    job = cases()[10]
    fact = _fact(cases()[0].goal)
    digest = bundle(plan, reserve).digest
    assert rebuild(plan, job.goal, fact, files, digest, recovery=True) == bundle(plan, reserve)
    forged = bundle(plan, replace(reserve, expected=reserve.expected + 1))
    with pytest.raises(ValueError):
        rebuild(plan, job.goal, fact, files, forged.digest, recovery=True)
    with pytest.raises(ValueError):
        rebuild(plan, job.goal, fact, files, digest, recovery=False)
    with pytest.raises(ValueError):
        rebuild(plan, job.goal, fact.replace("17", "18"), files, digest, recovery=True)
