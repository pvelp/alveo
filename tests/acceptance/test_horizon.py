"""Offline checks for the matched rail benchmark. No model or runtime needed."""

import pytest
from horizon import cases

from alveo.providers.runtimes.code_contract import change_prompt


def test_matched_schedule_with_distinct_scopes():
    jobs = cases()
    assert len(jobs) == 30
    assert len({job.file for job in jobs}) == 30
    for i, job in enumerate(jobs):
        assert job.round == 1 + i // 5
        if i >= 5:
            assert job.line == jobs[i - 5].line
            assert job.base == jobs[i - 5].reference
        prompt = change_prompt(job.goal.encode(), job.inputs(), (job.file,), "unittest").decode()
        assert job.goal in prompt
        assert "test_hidden" not in prompt
        assert len(job.goal.encode()) < 1024
        assert set(job.public).isdisjoint(job.delta)
        assert set(job.public).isdisjoint(job.retained)
        assert set(job.delta).isdisjoint(job.retained)
        assert len(job.delta) == len(job.retained) == 6


def quote(text):
    # Only the hand-written fixture generator is evaluated here. No candidate code.
    values = {}
    exec(text, {"__builtins__": {"min": min, "max": max}}, values)
    return values["quote"]


@pytest.mark.parametrize("index", range(30))
def test_reference_and_stale_controls(index):
    job = cases()[index]
    fn = quote(job.reference)
    stale = quote(job.base)
    for args, result in (job.public | job.delta | job.retained).items():
        assert type(fn(*args)) is int
        assert fn(*args) == result
        if args not in job.public:
            assert (stale(*args) == result) == (args in job.retained)
    assert any(stale(*args) != value for args, value in job.public.items()) or job.round in (3, 6)
    assert "test_hidden" not in str(job.inputs())


def test_delayed_decisions():
    jobs = cases()
    for i in range(5):
        for announced, activated, keyword in ((i, i + 10, "member"), (i + 20, i + 25, "event")):
            earlier, later = jobs[announced], jobs[activated]
            assert earlier.line == later.line
            assert earlier.line in earlier.goal and earlier.line in later.goal
            assert keyword in earlier.goal and keyword in later.goal
            assert all(
                quote(later.base)(*args) == expected for args, expected in later.public.items()
            )
            assert "earlier" in later.goal


def test_wrong_line_decision_is_invisible_to_public_checks_and_caught_by_hidden_suite():
    from horizon import LINES

    for offset, line in enumerate(LINES):
        for start, column in ((10, 4), (25, 7)):
            case = cases()[offset + start]
            discount = line[column]
            wrong_amount = LINES[(offset + 1) % len(LINES)][column]
            wrong = quote(
                case.reference.replace(f"fare -= {discount}\n", f"fare -= {wrong_amount}\n")
            )
            assert all(wrong(*args) == result for args, result in case.public.items())
            assert any(wrong(*args) != result for args, result in case.delta.items())
