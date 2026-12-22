"""Public inputs only during generation, independent evaluator afterwards."""

import pytest
from horizon import cases
from test_horizon import quote

from alveo.orchestration.review_context import _fact
from alveo.providers.runtimes import behavior


@pytest.mark.parametrize("i", [*range(10, 15), *range(25, 30)])
def test_reserve_is_distinct_and_has_the_right_type(i):
    jobs = cases()
    job = jobs[i]
    fact = _fact(jobs[i - (10 if i < 15 else 5)].goal)
    inputs = job.goal, fact, job.inputs(), job.file
    first = behavior.derive(*inputs)
    second = behavior.derive(*inputs, reserve=True)
    assert first.args != second.args
    # Record accidental agreement with the frozen grader after generation.
    assert first.args not in job.public | job.delta | job.retained
    assert second.args not in job.public | job.delta
    assert (second.args in job.retained) == (i >= 25)
    assert second.coverage == "missing"
    assert first.tests == second.tests == 6
    value = quote(job.reference)(*second.args)
    assert value == second.expected and type(value) is type(second.expected)


def test_single_example_cannot_be_duplicated_or_extrapolated():
    job = cases()[10]
    fact = _fact(cases()[0].goal)
    sample = {next(iter(list(job.public)[1:])): list(job.public.values())[1]}
    files = {job.file: job.base, "test_app.py": job.suite(sample)}
    with pytest.raises(ValueError):
        behavior.derive(job.goal, fact, files, job.file, reserve=True)
    with pytest.raises(ValueError):
        behavior.derive(
            "Example: quote(1, True, False) returns 2.", None, files, job.file, reserve=True
        )


def test_zero_boundary_requires_explicit_floor():
    job = cases()[25]
    fact = _fact(cases()[20].goal)
    goal = job.goal.split(" Minutes are nonnegative")[0]
    with pytest.raises(ValueError):
        behavior.derive(goal, fact, job.inputs(), job.file, reserve=True)
