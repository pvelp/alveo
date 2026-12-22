"""Bounded sensitivity checks on the exact approved Python postimage."""

import pytest

from alveo.providers.runtimes import mutations


def test_sites_sample_only_new_logic_in_stable_source_order() -> None:
    files = {
        "src/rules.py": "score = n + 4\nvalid = score > 0\n",
        "context.py": "threshold = a - b",
    }
    changes = {
        "z.py": "allow = a == b",
        "src/rules.py": (
            "# insert\nscore = n + 4\nvalid = score >= 0\n"
            "allow = valid and enabled\nreturn_value = score - 1\n"
        ),
        "src/test_rules.py": "assert score == 8",
        "tests/helper.py": "expected = 1 + 1",
    }
    expected = [
        mutations.Site(path="src/rules.py", line=3, operator="comparison"),
        mutations.Site(path="src/rules.py", line=4, operator="boolean"),
        mutations.Site(path="src/rules.py", line=5, operator="arithmetic"),
    ]
    assert mutations.sites(files, changes) == expected
    assert mutations.sites(files, dict(reversed(changes.items()))) == expected


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("if score > 0: pass", "if score>0: pass  # prose change"),
        ("if (score\n    > 0): pass", "if score > 0: pass"),
        ("score = a + b", "score = a + b; label = 'new'"),
        ("", "value = 'a > b'  # a + b"),
        ("", "def unfinished(: a + b"),
        ("", "print(42)"),
    ],
)
def test_unsupported_changes_do_not_offer_an_unrelated_mutant(before: str, after: str) -> None:
    assert mutations.sites({"app.py": before}, {"app.py": after}) == []


def test_probe_record_identifies_the_exact_review_site() -> None:
    probe = mutations.MutationProbe(
        path="src/a.py", line=7, operator="arithmetic", outcome="survived"
    )
    assert probe.site() == mutations.Site(path="src/a.py", line=7, operator="arithmetic")
    for bad in (
        {"path": "../app.py"},
        {"path": "tests/helpers.py"},
        {"path": "values_test.py"},
        {"path": "test_values.py"},
        {"line": 0},
        {"line": True},
        {"outcome": "approved"},
        {"operator": "custom"},
        {"source": "private"},
    ):
        with pytest.raises(ValueError):
            mutations.MutationProbe.model_validate(probe.model_dump() | bad)


def test_each_mutant_changes_a_single_operator_without_rewriting_source() -> None:
    source = (
        "def policy(âge, valid, enabled):\r\n"
        "    if âge >= 18:  # >= is intentional\r\n"
        "        return valid and enabled\r\n"
        "    return âge + 1\r\n"
    )
    assert [content for _, content in mutations._sample({}, {"rules.py": source})] == [
        source.replace("âge >= 18", "âge > 18"),
        source.replace("valid and enabled", "valid or enabled"),
        source.replace("âge + 1", "âge - 1"),
    ]


@pytest.mark.parametrize(
    ("status", "count", "outcome"),
    [
        ("passed", 2, "survived"),
        ("failed", 2, "inconclusive"),
        ("failed", 0, "inconclusive"),
        ("failed", 1, "inconclusive"),
        ("passed", 3, "inconclusive"),
    ],
)
def test_compare_only_complete_matching_test_counts(status: str, count: int, outcome: str) -> None:
    site = mutations.Site(path="policy.py", line=4, operator="comparison")
    report = mutations.grade(site, tests=2, observation={"status": status, "tests": count})
    assert report.site() == site
    assert report.outcome == outcome


@pytest.mark.parametrize(
    ("baseline", "observation"),
    [
        (0, {"status": "failed", "tests": 0}),
        (True, {"status": "failed", "tests": 1}),
        (1, {"status": "failed", "tests": True}),
        (1, {"status": "passed", "tests": 0}),
        (1, {"status": "timeout", "tests": 1}),
        (1, {"status": "passed", "tests": 1, "source": "private"}),
    ],
)
def test_invalid_observations_do_not_manufacture_evidence(
    baseline: int, observation: dict[str, object]
) -> None:
    site = mutations.Site(path="policy.py", line=4, operator="comparison")
    with pytest.raises(ValueError):
        mutations.grade(site, tests=baseline, observation=observation)


def test_only_confirmed_assertions_count_as_kills():
    site = mutations.Site(path="policy.py", line=4, operator="comparison")
    observation = {"status": "failed", "tests": 1}
    assert (
        mutations.grade(site, tests=1, observation=observation, assertion_only=True).outcome
        == "killed"
    )
    with pytest.raises(ValueError):
        mutations.grade(
            site, tests=1, observation={"status": "passed", "tests": 1}, assertion_only=True
        )
