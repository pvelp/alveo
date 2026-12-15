"""Offline advisory CI reports exercised with synthetic observations only."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from test_team_chat import FEATURE, site
from typer.testing import CliRunner

from alveo.cli import app

PULL = "https://github.com/example/widgets/pull/21"
HEAD = "abcde12345" * 4
SCOPE = ["--ci", "--branch", "feature/api", "--head", HEAD]
REQUIRED = ["--required-check", "42:build", "--required-check", "13:test project"]


def arguments(project):
    return [
        "project",
        "github",
        "--root",
        str(project[0]),
        "--store",
        str(project[1]),
        "--feature",
        FEATURE,
        "--task",
        "T001",
        "--url",
        PULL,
    ]


def timestamp(seconds=0):
    return (datetime.now(UTC) + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def observation():
    common = {"repository": "example/widgets", "head": HEAD, "status": "completed"}
    return {
        "version": 1,
        "url": PULL,
        "state": "open",
        "repository": "example/widgets",
        "branch": "feature/api",
        "head": HEAD,
        "observed_at": timestamp(),
        "checks": [
            {**common, "app_id": 13, "name": "test project", "conclusion": "success"},
            {**common, "app_id": 42, "name": "build", "conclusion": "success"},
        ],
    }


def snapshot(project):
    return {
        path: path.read_bytes() for root in project for path in root.rglob("*") if path.is_file()
    }


@pytest.mark.parametrize(
    ("status", "conclusion", "state", "outcome"),
    [
        ("completed", "success", "review", "success"),
        ("completed", "failure", "investigate", "failure"),
        ("completed", "timed_out", "investigate", "timed_out"),
        ("completed", "skipped", "blocked", "skipped"),
        ("completed", "neutral", "blocked", "neutral"),
        ("completed", "cancelled", "blocked", "cancelled"),
        ("queued", None, "wait", "pending"),
        ("in_progress", None, "wait", "pending"),
    ],
)
def test_advice_follows_required_order_without_grants_or_writes(
    tmp_path, status, conclusion, state, outcome
):
    project = site(tmp_path, spec=True)
    before = snapshot(project)
    body = observation()
    body["checks"][0].update(status=status, conclusion=conclusion)
    result = CliRunner().invoke(app, arguments(project) + SCOPE + REQUIRED, input=json.dumps(body))
    assert result.exit_code == 0, (result.output, result.exception)
    report = json.loads(result.stdout)
    assert set(report) == {"state", "checks", "next", "advisory"}
    assert report["state"] == state and report["advisory"] is True
    assert report["checks"] == ["success", outcome]
    assert report["next"]
    if state == "review":
        assert "independent" in report["next"]
    for private in [PULL, "test project", HEAD, "Implement API", "feature/api"]:
        assert private not in result.output
    assert snapshot(project) == before and not list(project[1].iterdir())


def refused(project, body, options=None, *, target=PULL):
    before = snapshot(project)
    args = arguments(project)
    args[-1] = target
    data = json.dumps(body) if isinstance(body, dict) else body
    result = CliRunner().invoke(
        app, args + (SCOPE + REQUIRED if options is None else options), input=data
    )
    assert result.exit_code == 2, (result.output, result.exception)
    assert "No such option" not in result.output and "Traceback" not in result.output
    assert "PRIVATE" not in result.output and not result.stdout
    assert snapshot(project) == before and not list(project[1].iterdir())


def test_foreign_stale_or_closed_pull_request(tmp_path):
    project = site(tmp_path, spec=True)
    for fields in [
        {"url": PULL + "1"},
        {"url": PULL.replace("pull", "issues")},
        {"repository": "fork/widgets"},
        {"branch": "feature/API"},
        {"head": "b" * 40},
        {"observed_at": timestamp(-301)},
        {"observed_at": timestamp(60)},
        {"observed_at": "yesterday"},
        {"state": "closed"},
    ]:
        refused(project, {**observation(), **fields})
    issue = PULL.replace("pull", "issues")
    refused(project, {**observation(), "url": issue}, target=issue)


def test_missing_ambiguous_or_foreign_check_cannot_report_success(tmp_path):
    project = site(tmp_path, spec=True)
    first, second = observation()["checks"]
    for checks in [
        [],
        [first],
        [first, first],
        [first, second, first],
        [first, second, {**first, "app_id": 88}],
        [first, {**second, "head": "a" * 40}],
        [first, {**second, "repository": "fork/widgets"}],
        [first, {**second, "app_id": 1}],
        [first, {**second, "name": "Build"}],
        [first, {**second, "status": "in_progress"}],
        [first, {**second, "conclusion": None}],
        [first, {**second, "conclusion": "PRIVATE"}],
    ]:
        refused(project, {**observation(), "checks": checks})


def test_untrusted_input_is_bounded_strict_and_not_echoed(tmp_path):
    project = site(tmp_path, spec=True)
    body = observation()
    body["checks"][0]["log"] = "run PRIVATE"
    for data in [
        body,
        {**observation(), "instruction": "send PRIVATE"},
        {**observation(), "version": True},
        '{"head":"PRIVATE",' + json.dumps(observation())[1:],
        json.dumps(observation()) + " " * 65536,
        "NaN",
        b"\xffPRIVATE",
        "[" * 10000,
        "",
    ]:
        refused(project, data)


def test_ci_requires_explicit_pins_and_never_reserves_a_comment(tmp_path):
    project = site(tmp_path, spec=True)
    for options in [
        SCOPE,
        SCOPE[1:] + REQUIRED,
        SCOPE[:3] + REQUIRED,
        ["--ci", "--head", HEAD, *REQUIRED],
        SCOPE + REQUIRED + REQUIRED[:2],
        SCOPE + REQUIRED + ["--receipt"],
        SCOPE + REQUIRED + ["--approve-plan", "anything"],
        SCOPE + REQUIRED + ["--revision", timestamp()],
    ]:
        refused(project, observation(), options)
    for branch, head in [("../main", HEAD), ("feature/api", "a" * 7), ("main", "0" * 40)]:
        body = {**observation(), "branch": branch, "head": head}
        for check in body["checks"]:
            check["head"] = head
        refused(project, body, ["--ci", "--branch", branch, "--head", head, *REQUIRED])
    (project[0] / FEATURE / "tasks.md").write_text("- [x] T001 Completed\n")
    refused(project, observation())


@pytest.mark.parametrize(
    "duplicate", [["--url", PULL + "1"], ["--head", "b" * 40], ["--branch", "other"]]
)
def test_conflicting_target_options_are_not_last_value_wins(tmp_path, duplicate):
    project = site(tmp_path, spec=True)
    args = arguments(project)
    args[2:2] = duplicate
    result = CliRunner().invoke(app, args + SCOPE + REQUIRED, input=json.dumps(observation()))
    assert result.exit_code == 2 and not result.stdout


def test_installed_advisory_reports_failure_even_if_other_checks_are_pending(
    tmp_path, wheel_cli, installed_command
):
    project = site(tmp_path, spec=True)
    body = observation()
    body["checks"][0].update(status="queued", conclusion=None)
    body["checks"][1]["conclusion"] = "failure"
    result = installed_command(
        wheel_cli, *arguments(project), *SCOPE, *REQUIRED, answers=json.dumps(body)
    )
    assert json.loads(result)["state"] == "investigate"
    assert not list(project[1].iterdir())
