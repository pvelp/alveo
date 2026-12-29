"""Run exactly the plugin's default chat commands in an isolated home."""

import json
import os
import subprocess

import pytest


def test_installed_coordinator_guide(wheel_cli, tmp_path):
    guide = subprocess.run(
        [wheel_cli, "start", "--guide"],
        cwd=tmp_path,
        check=True,
        timeout=30,
        capture_output=True,
        text=True,
        env={"HOME": str(tmp_path), "PATH": os.defpath},
    ).stdout
    for term in ("preview-milestone", "team coordinate --chat", "reconcile", "learning practices"):
        assert term in guide
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("existing", [False, True])
def test_plugin_without_technical_settings(wheel_cli, tmp_path, existing):
    home = tmp_path.resolve() / "home"
    home.mkdir(mode=0o700)
    project = home / "Мой сайт"
    project.mkdir()
    if existing:
        (project / "brief.md").write_text("Мой исходный план.\n")
        (project / "index.html").write_text("<h1>Мой сайт</h1>\n")
    goal = "Хочу сайт с портфолио, блогом и разделом «Обо мне»."

    def files():
        return {p.relative_to(project): p.read_bytes() for p in project.rglob("*") if p.is_file()}

    def run(*extra, idea=goal, ok=True, **settings):
        result = subprocess.run(
            [wheel_cli, "start", "--chat", *extra],
            input=json.dumps({"idea": idea, **settings}, ensure_ascii=False),
            env={"HOME": str(home), "PATH": os.defpath, "NO_COLOR": "1", "UV_OFFLINE": "1"},
            cwd=project,
            text=True,
            capture_output=True,
            timeout=30,
        )
        assert (result.returncode == 0) == ok, (result.stderr, result.stdout)
        if ok:
            return json.loads(result.stdout)

    before = files()
    plan = run()
    assert plan["state"] == "preview" and plan["mode"] == "balanced"
    assert "Open this folder" not in plan["next_action"]
    assert "first task" in plan["next_action"]
    assert plan["next_action"] and files() == before and list(home.iterdir()) == [project]
    # A Docker-capable host may offer npm downloads. Core only approves the
    # offline preview. UV_OFFLINE alone only covers Python packages.
    settings = {}
    if plan["preparation"]["state"] == "download-required":
        settings = plan["preparation"]["offline_override"]
        assert settings == {"profile": None}
        original_digest = plan["digest"]
        plan = run(**settings)
        assert plan["state"] == "preview" and plan["digest"] != original_digest
        assert files() == before and list(home.iterdir()) == [project]
    assert plan["preparation"]["downloads"] == 0
    approval = ("--approve-plan", plan["digest"])
    run(*approval, idea="Изменённая цель", ok=False, **settings)
    assert files() == before and list(home.iterdir()) == [project]
    ready = run(*approval, **settings)
    assert ready["state"] == "ready" and not ready["task_sent"]
    assert ready["next_action"] == plan["next_action"]
    applied = files()

    def installed(*args):
        return subprocess.run(
            [wheel_cli, *args],
            check=True,
            env={"HOME": str(home), "PATH": os.defpath, "NO_COLOR": "1", "UV_OFFLINE": "1"},
            cwd=project,
            text=True,
            capture_output=True,
            timeout=30,
        ).stdout

    guide = installed("start", "--guide")
    assert "alveo team bridge --status" in guide and "confirmed_unstarted" in guide
    assert json.loads(installed("team", "bridge", "--status"))["views"] == []
    assert files() == applied
    assert before.items() <= applied.items()
    assert (project / ".alveo/project.json").is_file()
    run(*approval, ok=False, **settings)
    resumed = run(idea="Продолжи проект")
    assert resumed["state"] == "resume" and resumed["next_action"]
    assert "--store" not in resumed["next_action"]
    assert "original journal" in resumed["next_action"]
    assert "team" in resumed["next_action"] and "review" in resumed["next_action"]
    assert resumed["status"]["next"]["action"] == "connect"
    assert not resumed["changed"] and not resumed["task_sent"]
    assert files() == applied
    assert not list(home.glob(".alveo-chat-*/.web-*.tgz"))
