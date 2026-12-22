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


def chat_route(root, store, body, *extra):
    return CliRunner().invoke(
        app,
        ["start", "--chat", "--root", str(root), "--store", str(store), *extra],
        input=json.dumps(body),
    )


def test_chat_route_reuses_team_status_and_preserves_feature(tmp_path):
    root, store = site(tmp_path, spec=True)
    tasks = root / FEATURE / "tasks.md"
    before = tasks.read_bytes()
    result = chat_route(root, store, {"idea": "Продолжай работу"}, "--feature", FEATURE)
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["state"] == "resume" and data["changed"] is data["task_sent"] is False
    assert data["status"]["ready"] == ["T001", "T002"]
    assert data["status"]["next"]["detail"] in data["next_action"]
    assert "Продолжай" not in result.stdout and "digest" not in data
    assert not list(store.iterdir()) and tasks.read_bytes() == before
    assert not (root / "brief.md").exists()
    missing = tmp_path / "different"
    result = chat_route(root, missing, {"idea": "Continue"})
    assert result.exit_code == 2 and "--store" in result.output and not missing.exists()


def test_chat_route_warns_on_empty_existing_store_and_leaves_options_unapplied(tmp_path):
    root, original = site(tmp_path, spec=True)
    other = tmp_path / "empty"
    other.mkdir(mode=0o700)
    choices = {"idea": "Continue", "size": 1, "mode": "guided", "profile": "next"}
    before = (root / ".alveo/project.json").read_bytes()
    result = chat_route(root, other, choices, "--feature", FEATURE)
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["state"] == "resume" and not data["status"]["staff"]
    assert data["next_action"].startswith(
        "No recorded team here. Verify the original --store before connecting."
    )
    assert data["startup_applied"] is False
    assert "No startup choices were applied." in data["next_action"]
    assert not list(original.iterdir()) and not list(other.iterdir())
    assert (root / ".alveo/project.json").read_bytes() == before


def test_chat_route_inspects_then_prepares_only_after_approval(tmp_path, monkeypatch):
    from alveo.providers.runtimes import testbox, web_tools

    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nname="one"')
    request = {"idea": "Add a search filter"}
    pulls, preflight = [], []
    monkeypatch.setattr(web_tools, "_present", lambda image: bool(pulls))
    monkeypatch.setattr(web_tools, "_pull", pulls.append)
    monkeypatch.setattr(testbox, "preflight", lambda profile, **kw: preflight.append(profile))
    result = chat_route(root, store, request)
    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout)
    assert plan["state"] == "preview"
    assert plan["environment"]["profile"] == "unittest"
    assert plan["environment"]["tools"] == {"image": testbox._IMAGE, "pull": True}
    assert not pulls and not preflight and not store.exists()
    opt_out = json.loads(chat_route(root, store, {**request, "profile": None}).stdout)
    assert opt_out["environment"]["profile"] is None and opt_out["digest"] != plan["digest"]
    assert chat_route(root, store, request, "--approve-plan", opt_out["digest"]).exit_code == 2
    assert not store.exists() and not pulls
    approved = chat_route(root, store, request, "--approve-plan", plan["digest"])
    assert approved.exit_code == 0, approved.output
    assert json.loads(approved.stdout)["environment"]["prepared"]
    assert pulls == [testbox._IMAGE] and preflight == ["unittest"]
    assert chat_route(root, store, request, "--approve-plan", plan["digest"]).exit_code == 2
    assert json.loads(chat_route(root, store, request).stdout)["state"] == "resume"
    assert pulls == [testbox._IMAGE] and preflight == ["unittest"]


def test_chat_route_unavailable_tools_and_ambiguous_evidence(tmp_path, monkeypatch):
    from alveo.providers.runtimes import web_tools

    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()
    (root / "index.html").write_text("<html></html>")
    inspected = []

    def unavailable(*args):
        inspected.append(1)
        raise ValueError("private diagnostic")

    monkeypatch.setattr(web_tools, "_present", unavailable)
    request = {"idea": "Improve accessibility"}
    result = chat_route(root, store, request)
    assert result.exit_code == 0, result.output
    assert "private diagnostic" not in result.output
    plan = json.loads(result.stdout)
    assert plan["environment"]["profile"] is None and "Docker" in plan["environment_notice"]
    explicit = chat_route(root, store, {**request, "profile": "next"})
    assert explicit.exit_code == 2 and "Docker" in explicit.output
    assert "private diagnostic" not in explicit.output
    (root / "package.json").write_text('{"dependencies":{"next":"1"}}')
    (root / "go.mod").write_text("module sample")
    mixed = json.loads(chat_route(root, store, request).stdout)
    assert mixed["stack"]["state"] == "mixed" and "mixed" in mixed["environment_notice"]
    assert not mixed["environment"]["tools"] and len(inspected) == 2
    assert not store.exists() and not (root / ".alveo").exists()


def test_chat_route_refuses_ambiguous_input(tmp_path):
    root, store = tmp_path / "project", tmp_path / "journal"
    root.mkdir()
    for body, args in [
        ({}, []),
        ({"idea": "Build a blog"}, ["--guide"]),
        ({"idea": "Build a blog"}, ["--feature", FEATURE]),
        ({"idea": "Build a blog"}, ["other"]),
        ({"idea": "Build a blog"}, ["--prepare"]),
        ({"idea": "Build a blog\nyes"}, []),
    ]:
        assert chat_route(root, store, body, *args).exit_code == 2
    assert not list(root.iterdir()) and not store.exists()
