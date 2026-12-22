"""Rehearse short alternative procedures without changing the shipped defaults."""

import json

import pytest
from test_role_evaluation import BASELINE, CASES
from typer.testing import CliRunner

from alveo.bootstrap.start_team import guidance
from alveo.cli import app


def preview(role, brief):
    case = CASES[role]
    result = CliRunner().invoke(
        app,
        ["start", "--practice", role, "--focus", case.focus, "--compare-practice"],
        input=brief,
    )
    assert result.exit_code == 0, result.output
    assert brief not in result.stdout
    report = json.loads(result.stdout)
    assert not report["activated"] and not report["granted_permissions"]
    assert report["baseline"]["guidance"] == guidance(case.focus, role)
    return report


@pytest.mark.parametrize("role", CASES)
def test_candidate_preserves_all_existing_checks_and_skills(role, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    case = CASES[role]
    report = preview(role, case.brief)
    candidate = report["candidate"]
    assert candidate["guidance"].startswith(report["baseline"]["guidance"] + " ")
    assert len(candidate["guidance"].encode()) < 950
    assert candidate["sha256"] != report["baseline"]["sha256"]
    assert candidate == preview(role, case.brief)["candidate"]
    assert report["state"] == "needs-independent-evaluation"
    assert [skill["identity"]["id"] for skill in report["skills"]] == list(case.skills)
    required = {"files", "skills"}
    checks = set()
    for name in case.skills:
        tools, mandatory = BASELINE[name]
        required.update(tools)
        checks.update(mandatory)
    assert report["required_capabilities"] == sorted(required)
    assert report["mandatory_checks"] == sorted(checks)
    assert case.withdraw in required
    assert not report["execution_available"] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("role", CASES)
@pytest.mark.parametrize("condition", ["unrelated", "ambiguous", "unclassified"])
def test_negative_triggers_preserve_baseline(role, condition):
    case = CASES[role]
    brief = {
        "unrelated": CASES[case.other].brief,
        "ambiguous": case.ambiguous,
        "unclassified": "Change the title.",
    }[condition]
    report = preview(role, brief)
    assert report["candidate"] is None and report["state"] == "keep-baseline"


@pytest.mark.parametrize(
    "args,brief",
    [
        ([], "Review"),
        (["--practice", "qa"], ""),
        (["--practice", "qa"], "test\nsecond"),
        (["--practice", "qa"], "test " * 1200),
        (["--practice", "qa", "--approve-plan", "a" * 64], "test"),
        (["--practice", "qa", "--chat"], "test"),
    ],
)
def test_bad_request_does_not_fall_through_to_setup(args, brief, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["start", "--compare-practice", *args], input=brief)
    assert result.exit_code != 0
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("role", CASES)
def test_candidate_declares_scope_and_withdrawal(role):
    text = preview(role, CASES[role].brief)["candidate"]["guidance"]
    assert role in text and "ambiguous" in text
    assert "withdrawn" in text and "no permissions" in text


@pytest.mark.parametrize(
    "role,brief,matched",
    [
        ("analyst", "Prioritize product discovery findings and draft acceptance criteria.", True),
        ("analyst", "Сформулируй критерии приёмки по результатам интервью", True),
        ("qa", "Alphabetize flower names for a test", False),
        ("frontend", "Translate the UI label", False),
        ("appsec", "Do not assess security, just translate.", False),
        ("backend", "Summarize the API invoice", False),
        ("qa", "Reproduce an intermittent test failure", True),
        ("qa", "Plan a test or clarify acceptance criteria", False),
        ("frontend", "Проверь интерфейс с клавиатуры", True),
        ("quality-reviewer", "Review the patch for missed regressions", True),
    ],
)
def test_role_needs_deliverable_and_intent(role, brief, matched):
    assert (preview(role, brief)["candidate"] is not None) is matched
