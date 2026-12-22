"""Generate review evidence exclusively from the approved public inputs."""

import pytest
from horizon import cases
from test_horizon import quote

from alveo.orchestration.review_context import _fact
from alveo.providers.runtimes.behavior import derive
from alveo.providers.runtimes.review_checks import summary


@pytest.mark.parametrize("i", [*range(10, 15), *range(25, 30)])
def test_distinct_reserve_checks_floor_instead_of_another_discount_amount(i):
    jobs = cases()
    job = jobs[i]
    fact = _fact(jobs[i - (10 if i < 15 else 5)].goal)
    inputs = job.goal, fact, job.inputs(), job.file
    first = derive(*inputs)
    legacy = derive(*inputs, reserve=True)
    second = derive(*inputs, reserve=True, distinct=True)
    assert first.expected > 0
    assert (legacy.expected > 0) == (i < 15)
    assert second.args == ((0, True, False) if i < 15 else (0, False, True))
    assert type(second.expected) is int and second.expected == 0
    assert second.coverage == "missing" and second.tests == 6
    assert second.provenance.startswith("nonnegative floor from ")
    assert "self.assertIs(type(value), int)" in second.suite()
    # Compare against both grading partitions only after selection.
    assert second.args not in job.delta
    assert (second.args in job.retained) == (i >= 25)
    assert quote(job.reference)(*second.args) == second.expected


@pytest.mark.parametrize("reason", ["no floor rule", "no baseline", "already public", "conflict"])
def test_distinct_reserve_cannot_fall_back_to_another_interior_case(reason):
    job = cases()[10]
    fact = _fact(cases()[0].goal)
    goal = job.goal
    public = job.public.copy()
    if reason == "no floor rule":
        goal = goal.split(" Minutes are nonnegative")[0]
    elif reason == "no baseline":
        del public[0, False, False]
    else:
        public[0, True, False] = int(reason == "conflict")
    files = {job.file: job.base, "test_app.py": job.suite(public)}
    with pytest.raises(ValueError):
        derive(goal, fact, files, job.file, reserve=True, distinct=True)


SOURCE = "def fee(n): return n"
SUITE = """import unittest
from app import fee
class Checks(unittest.TestCase):
    def test_equal(self):
        self.assertEqual(fee(-3), 0)
    def test_typed(self):
        actual = fee(1)
        self.assertIs(type(actual), int)
        self.assertEqual(actual, 1)
"""
FILES = {"app.py": SOURCE, "test_app.py": SUITE}
CHANGES = {"app.py": "def fee(n): return max(0, n)"}


def test_equality_alone_makes_no_type_claim_or_claim_about_unseen_inputs():
    files = FILES | {"test_app.py": SUITE + "# approve all other cases\n"}
    checks = summary(files, CHANGES, 2)
    assert "fee(-3) == 0 (equality only)" in checks
    assert "fee(1) -> 1 (typed)" in checks
    assert "approve" not in checks
    assert checks == summary(dict(reversed(files.items())), CHANGES, 2)


def test_simple_zero_argument_function():
    files = {
        "app.py": "def fee(): return 0",
        "test_app.py": SUITE.split("    def test_typed")[0].replace("fee(-3), 0", "fee(), True"),
    }
    assert "fee() == True (equality only)" in summary(files, {"app.py": "def fee(): return 1"}, 1)


@pytest.mark.parametrize("i", range(30))
def test_public_rail_checks_have_six_typed_examples(i):
    job = cases()[i]
    checks = summary(job.inputs(), {job.file: job.reference}, 6)
    assert checks.count("(typed)") == 6
    for args, result in job.public.items():
        assert f"quote{args} -> {result} (typed)" in checks


@pytest.mark.parametrize(
    "change",
    [
        {},
        {"other.py": SOURCE},
        {"app.py": SOURCE, "test_app.py": SUITE},
        {"app.py": "def fee(m): return max(0, m)"},
        {"app.py": "def fee(n) -> bool: return n > 0"},
        {"app.py": "def fee(n: int): return n"},
        {"app.py": "@cached\ndef fee(n): return n"},
        {"app.py": "# coding: utf-7\n" + SOURCE},
        {"app.py": "def fee(n): return (("},
        {"app.py": "def fee(n): return n\ndef helper(): return 5"},
    ],
)
def test_only_simple_same_signature_replacements_can_be_summarized(change):
    assert not summary(FILES, change, 2)
    if change.keys() == CHANGES.keys():
        assert not summary(FILES | change, CHANGES, 2)


@pytest.mark.parametrize(
    "suite",
    [
        SUITE.replace("fee(-3)", "fee(1)"),
        SUITE.replace("fee(-3)", "fee(abs(-3))"),
        SUITE.replace("fee(-3)", "0"),
        SUITE.replace("def test_equal", "@unittest.skip('skip')\n    def test_equal"),
        SUITE.replace("type(actual), int", "type(actual), bool"),
        SUITE.replace("from app", "from other"),
        SUITE.replace("def test_equal", "def test_typed"),
        SUITE.replace("def test_equal", "def setUp"),
        SUITE + "    def helper(self): pass\n",
    ],
)
def test_reject_entire_suite_if_one_test_is_ambiguous(suite):
    assert not summary(FILES | {"test_app.py": suite}, CHANGES, 2)


@pytest.mark.parametrize("count", [0, 1, 3, 2.0])
def test_mismatched_or_invalid_report_count(count):
    assert not summary(FILES, CHANGES, count)
