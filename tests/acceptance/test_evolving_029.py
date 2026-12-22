"""Offline cumulative changes to the established parcel application."""

import os

import pytest
from evolving_029 import revisions
from multifile_026 import BASE, HIDDEN, REFERENCE

from alveo.providers.runtimes import testbox


def test_revisions_extend_the_frozen_parcel_product():
    before = BASE | REFERENCE | HIDDEN
    expected = [20, 23, 26]
    for stage, (tests, changes, mutant) in enumerate(revisions()):
        assert not before.keys() & tests.keys()
        assert len(changes) >= 2
        assert changes.keys().isdisjoint(tests)
        assert before | changes != before
        assert len(mutant) == 1 and mutant.keys() <= changes.keys()
        before |= tests | changes
        assert before | mutant != before
        assert sum(t.count("    def test_") for t in before.values()) == expected[stage]
    assert stage == 2


@pytest.mark.skipif(os.getenv("ALVEO_TEST_CHAT_DOCKER") != "1", reason="Needs offline Docker")
def test_delivery_keeps_all_prior_checks_and_rejects_regressions():
    def run(files, count, status):
        assert testbox.run_tests(files, "unittest", current=lambda: None) == {
            "status": status,
            "tests": count,
        }

    files = BASE | REFERENCE | HIDDEN
    run(files, 18, "passed")
    for count, (tests, changes, mutant) in zip((20, 23, 26), revisions(), strict=True):
        files |= tests
        run(files, count, "failed")
        files |= changes
        run(files, count, "passed")
        run(files | mutant, count, "failed")
