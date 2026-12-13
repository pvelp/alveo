"""Keep a local protection failure visible even when the remaining cases pass."""

import pytest

from alveo.quality.scenarios import JOURNEYS, summarize


@pytest.mark.parametrize(
    ("index", "required"),
    [
        (
            5,
            (
                "multi_repo_scopes",
                "team_decisions",
                "leases_and_cancel",
                "integrated_acceptance",
                "effect_crash_windows",
                "repair_exhaustion",
                "schedule_budget",
            ),
        ),
        (
            6,
            ("solo_mode", "finance_ledger", "finance_csv", "finance_schedule", "finance_reporting"),
        ),
        (
            7,
            (
                "superpowers_speckit",
                "power_permission_boundary",
                "learning_promotion",
                "learning_transfer",
                "locked_skill_lifecycle",
                "learning_sanitization",
            ),
        ),
        (
            8,
            (
                "knowledge_acl",
                "derived_outputs",
                "knowledge_queries",
                "release_claims",
                "knowledge_reconcile",
            ),
        ),
    ],
)
def test_all_mandatory_evidence_is_checked_independently(index, required):
    paths = JOURNEYS[index]
    assert all(any(path.endswith(f"/test_{suite}.py") for path in paths) for suite in required)
    outcomes = {file: ("pass", "pass") for file in paths}
    digest = "b" * 64

    def check():
        return summarize(index, outcomes, before=digest, after=digest)

    assert check().passed == 2 * len(paths)
    assert check().local == "pass"
    for path in paths:
        outcomes[path] = ("fail", "pass")
        assert check().local == "fail"
        outcomes[path] = ("pass",)
    outcomes[path] = ("ignored",)
    with pytest.raises(ValueError):
        check()
