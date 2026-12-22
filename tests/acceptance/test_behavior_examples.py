"""Holdout checks evaluate a pre-proposal, public-input-only transformation."""

import pytest
from horizon import LINES, cases
from test_horizon import quote

from alveo.orchestration.decision_search import choose
from alveo.orchestration.review_context import _fact
from alveo.providers.runtimes.behavior import derive


@pytest.mark.parametrize("i", [*range(10, 15), *range(25, 30)])
def test_public_example_rejects_all_alternative_amounts(i):
    jobs = cases()
    job = jobs[i]
    decisions = {str(j): _fact(c.goal) for j, c in enumerate(jobs[:i]) if c.round in (1, 5)}
    source = choose(job.goal, decisions)
    assert int(source) == i - (10 if i < 15 else 5)
    item = derive(job.goal, decisions[source], job.inputs(), job.file)
    assert item.coverage == "missing" and item.tests == 6
    # Only now open the grader and hand-written reference.
    assert item.args not in job.delta | job.retained | job.public
    assert quote(job.reference)(*item.args) == item.expected
    assert quote(job.base)(*item.args) != item.expected
    col = 4 if i < 15 else 7
    amount = LINES[i % 5][col]
    for other in {row[col] for row in LINES} - {amount}:
        broken = job.reference.replace(f"fare -= {amount}\n", f"fare -= {other}\n")
        assert quote(broken)(*item.args) != item.expected


@pytest.mark.parametrize("i", [*range(10), *range(15, 25)])
def test_no_automatic_prior_decision_for_unrelated_goals(i):
    from alveo.orchestration.decision_search import matches
    from alveo.orchestration.review_context import objective_pin

    jobs = cases()
    decisions = {str(j): _fact(c.goal) for j, c in enumerate(jobs[:i]) if objective_pin(c.goal)}
    assert not any(matches(jobs[i].goal, fact) for fact in decisions.values())
    with pytest.raises(ValueError):
        choose(jobs[i].goal, decisions)
