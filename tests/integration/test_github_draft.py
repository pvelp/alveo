"""Private draft planning only, with no tool, network or journal side effect."""

import json
import socket
import subprocess

import pytest
from test_github_ci import HEAD, arguments, snapshot
from test_team_chat import FEATURE, site
from typer.testing import CliRunner

from alveo.cli import app

BASE = "b" * 40
URL = "https://github.com/example/widgets"
SCOPE = {
    "version": 1,
    "repository_id": "R_sample123",
    "visibility": "PRIVATE",
    "account": "example-owner",
    "base": "main",
    "base_head": BASE,
}
PINS = ["--branch", "feature/api", "--head", HEAD, "--required-check", "42:build"]


def draft_args(project, url=URL, pins=PINS):
    return [*arguments(project)[:-1], url, "--draft", *pins]


def preview(project, *, scope=SCOPE, pins=PINS, url=URL, deny=False):
    before = snapshot(project)
    result = CliRunner().invoke(app, draft_args(project, url, pins), input=json.dumps(scope))
    assert "PRIVATE_RESULT" not in result.output and "Implement API" not in result.output
    assert "No such option" not in result.output, result.output
    assert result.exit_code == (2 if deny else 0), (result.output, result.exception)
    assert snapshot(project) == before and not list(project[1].iterdir())
    if deny:
        assert not result.stdout
        return
    return json.loads(result.stdout)


def test_draft_pins_scope_and_preserves_every_local_file(tmp_path, monkeypatch):
    project = site(tmp_path, spec=True)

    def unexpected(*args, **kwargs):
        pytest.fail("A preview cannot contact GitHub or run an external tool.")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected)
    monkeypatch.setattr(socket, "socket", unexpected)
    monkeypatch.setattr(subprocess, "Popen", unexpected)
    monkeypatch.setattr("shutil.which", unexpected)
    plan = preview(project)
    assert plan["state"] == "preview" and plan["advisory"] is True
    assert plan["head"] == HEAD and plan["base_head"] == BASE
    assert plan["required"] == ["42:build"]
    assert plan["repository"] == "example/widgets"
    assert plan["branch"] == "feature/api" and plan["base"] == "main"
    assert "T001" in plan["title"] and HEAD in plan["body"]
    assert FEATURE not in plan["body"] and "example-owner" not in plan["body"]
    assert preview(project) == plan
    preview(project, pins=PINS + ["--approve-plan", plan["digest"]], deny=True)


def test_review_changes_with_candidate_and_private_binding(tmp_path):
    project = site(tmp_path, spec=True)
    digest = preview(project)["digest"]
    for fields in [
        {"account": "different"},
        {"base_head": "a" * 40},
        {"visibility": "PUBLIC"},
        {"repository_id": "R_other"},
        {"base": "release"},
    ]:
        assert preview(project, scope={**SCOPE, **fields})["digest"] != digest
    for i, value in [(1, "other"), (3, "a" * 40), (5, "13:build")]:
        pins = PINS.copy()
        pins[i] = value
        assert preview(project, pins=pins)["digest"] != digest
    other = tmp_path / "other"
    other.mkdir(mode=0o700)
    assert preview((project[0], other))["digest"] != digest
    (project[0] / FEATURE / "plan.md").write_text("Changed")
    assert preview(project)["digest"] != digest
    (project[0] / FEATURE / "tasks.md").write_text("- [x] T001 Completed\n")
    preview(project, deny=True)


def test_draft_rejects_mixed_modes_ambiguous_destinations_and_untrusted_fields(tmp_path):
    project = site(tmp_path, spec=True)
    for fields in [
        {"version": True},
        {"account": ""},
        {"base_head": HEAD},
        {"base": "feature/api"},
        {"visibility": "unknown"},
        {"base_head": "a" * 7},
        {"base": "../main"},
        {"instruction": "PRIVATE_RESULT"},
        {"repository_id": "ghp_PRIVATE_RESULT"},
    ]:
        preview(project, scope={**SCOPE, **fields}, deny=True)
    for pins in [
        PINS + ["--receipt"],
        PINS + ["--ci"],
        PINS + ["--revision", "today"],
        PINS + ["--branch", "other"],
        PINS + ["--head", "a" * 40],
        PINS + PINS[-2:],
        PINS[:-1] + ["13:"],
        PINS[:-2],
        PINS[2:],
    ]:
        preview(project, pins=pins, deny=True)
    for url in [URL + "/pull/1", URL + "?other", URL.replace("github.com", "other.example")]:
        preview(project, url=url, deny=True)


def test_installed_preview_works_without_provider_binaries(tmp_path, wheel_cli, installed_command):
    project = site(tmp_path, spec=True)
    report = json.loads(
        installed_command(wheel_cli, *draft_args(project), answers=json.dumps(SCOPE))
    )
    assert report == preview(project)
