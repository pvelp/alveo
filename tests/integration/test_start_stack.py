"""One startup for any project. Observations are not execution grants."""

import json

import pytest
from test_team_chat import FEATURE, site
from typer.testing import CliRunner

from alveo.bootstrap.start import StartRequest, start
from alveo.cli import app


def test_native_project_and_precedence(tmp_path):
    root, store = tmp_path / "source", tmp_path / "store"
    root.mkdir()
    manifest = root / "go.mod"
    manifest.write_text("module example\ngo 1.22\n")
    request = StartRequest(idea="Add search")
    plan = start(root, store, request)
    assert plan["team"]["focus"] == "api"
    assert plan["stack"]["checks"] == ["go test ./..."]
    assert plan["environment"]["profile"] is None
    assert "request.md" in plan["next_action"]
    for options, focus in [
        ({"focus": "general"}, "general"),
        ({"idea": "Review the design"}, "review"),
    ]:
        override = start(root, store, StartRequest.model_validate(options))
        assert override["team"]["focus"] == focus
    manifest.write_text("module example\ngo 1.23\n")
    with pytest.raises(ValueError, match="Startup changed"):
        start(root, store, request, plan["digest"])
    assert not store.exists() and list(root.iterdir()) == [manifest]


def test_profile_opt_in(tmp_path, monkeypatch):
    root, store = tmp_path / "source", tmp_path / "store"
    root.mkdir()
    package = root / "package.json"
    package.write_text('{"dependencies":{"next":"1"}}')

    def inventory(profile, location):
        return {"download": ["example"]} if profile else {}

    monkeypatch.setattr("alveo.bootstrap.start_environment._tools", inventory)
    plan = start(root, store, StartRequest())
    assert plan["team"]["focus"] == "web"
    assert plan["environment"]["tools"] == {}
    auto = StartRequest(profile="auto")
    planned = start(root, store, auto)
    assert planned["environment"]["profile"] == "next"
    assert planned["environment"]["tools"] == {"download": ["example"]}
    assert start(root, store, StartRequest(profile="web"))["environment"]["profile"] == "web"
    (root / "go.mod").write_text("module example")
    mixed = start(root, store, auto)
    assert mixed["stack"]["state"] == "mixed"
    assert mixed["environment"]["profile"] is None and mixed["environment_notice"]
    assert mixed["team"]["focus"] == "general" and not store.exists()


def test_preserve_existing_feature_and_recheck_before_registration(tmp_path, monkeypatch):
    root, store = site(tmp_path, spec=True)
    (root / "Cargo.toml").write_text('[package]\nname="sample"')
    tasks = root / FEATURE / "tasks.md"
    original = tasks.read_bytes()
    request = StartRequest(idea="Add search", profile="auto")
    preview = start(root, store, request)
    assert "Spec Kit" in preview["next_action"]
    assert preview["environment_notice"] and not preview["environment"]["profile"]
    result = start(root, store, request, preview["digest"])
    assert result["stack"]["checks"] == ["cargo test"]
    assert tasks.read_bytes() == original and not (root / "request.md").exists()


def test_recheck_after_environment(tmp_path, monkeypatch):
    from alveo.bootstrap.start_environment import environment

    root, store = tmp_path / "source", tmp_path / "store"
    root.mkdir()

    def change(root, journal, profile, approval=None):
        env = environment(root, journal, profile, approval)
        if approval:
            (root / "Cargo.toml").write_text("[package]")
        return env

    monkeypatch.setattr("alveo.bootstrap.start.environment", change)
    request = StartRequest(idea="Add search")
    with pytest.raises(ValueError, match="Startup interrupted"):
        start(root, store, request, start(root, store, request)["digest"])
    assert list(root.iterdir()) == [root / "Cargo.toml"]


def test_resume_without_private_path(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "project"
    root.mkdir()
    (root / "Cargo.toml").write_text("[package]")
    runner = CliRunner()

    def invoke(*args):
        return runner.invoke(app, ["team", *args, "--root", str(root)])

    missing = invoke("resume")
    assert missing.exit_code == 2 and list(tmp_path.iterdir()) == [root]
    request = StartRequest(idea="Add search")
    start(root, None, request, start(root, None, request)["digest"])
    result = invoke("resume")
    assert result.exit_code == 0, result.output
    assert "cargo test" in result.output and "not run" in result.output
    report = json.loads(invoke("resume", "--json").stdout)
    assert report["stack"]["executed"] is False
    assert invoke("chat", "--status").exit_code == 0


def test_recheck_before_host_reservation(tmp_path, monkeypatch):
    from test_start import HOST

    from alveo.bootstrap.chat_skill import skill_connection

    root, store = tmp_path / "source", tmp_path / "store"
    root.mkdir()

    def change(root, approval):
        report = skill_connection(root, approval)
        if approval:
            (root / "go.mod").write_text("module example")
        return report

    monkeypatch.setattr("alveo.bootstrap.start.skill_connection", change)
    request = StartRequest.model_validate({"host": HOST, "idea": "Add search"})
    digest = start(root, store, request)["digest"]
    with pytest.raises(ValueError, match="Project markers changed"):
        start(root, store, request, digest)
    assert not list(store.iterdir())
