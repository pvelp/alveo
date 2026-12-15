import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from alveo.cli import app


def invoke(root: Path, *args: str, error: bool = False) -> dict[str, Any]:
    result = CliRunner().invoke(app, ["connect", "--root", str(root), "--json", *args])
    if error:
        assert result.exit_code == 2, result.output
        return {"error": result.stderr}
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "alveo.cli.connect.connection_diagnostics",
        lambda binary: {
            "openbot-desktop": {"session": "unavailable", "agent_count": None},
            "task_sent": False,
        },
    )


def test_connect_is_discoverable() -> None:
    assert "connect" in CliRunner().invoke(app, ["--help"]).output


@pytest.mark.usefixtures("offline")
def test_chat_project(tmp_path: Path) -> None:
    site = tmp_path / "example.blog"
    site.mkdir()
    args = ("--focus", "web", "--runtime", "openbot")
    p = invoke(site, *args)
    assert not list(site.iterdir())
    assert p["project_id"] == "example-blog"
    assert p["preview"]["provider"] == "none"
    assert p["diagnostics"]["task_sent"] is False
    assert "frontend" in p["recommendations"]["roles"]
    assert p["recommendations"]["skills"]
    assert p["preview"]["team_preview"]["granted_permissions"] == []
    approval = ("--approve-plan", p["digest"])
    invoke(site, "--focus", "api", "--runtime", "openbot", *approval, error=True)
    invoke(site, "--team", "solo", *args, *approval, error=True)
    assert not list(site.iterdir())
    result = invoke(site, *args, *approval)
    assert result["changed"] and result["status"]["status"] == "registered"
    path = site / ".alveo/project.json"
    original = path.read_bytes()
    assert json.loads(original)["manifest"]["runtime"]["default"] == "openbot"
    assert not (site / ".agents").exists()
    assert invoke(site)["preview"]["changes"] == []
    invoke(site, "--runtime", "codex", error=True)
    invoke(site, "--team", "solo", error=True)
    assert path.read_bytes() == original


@pytest.mark.usefixtures("offline")
def test_stale_owner_and_ambiguous_provider(tmp_path: Path) -> None:
    before = invoke(tmp_path, "--team", "solo")
    assert before["recommendations"]["roles"] == []
    rules = tmp_path / ".specify/memory/constitution.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("# Existing rules\n")
    invoke(tmp_path, "--team", "solo", "--approve-plan", before["digest"], error=True)
    assert invoke(tmp_path)["preview"]["provider"] == "spec-kit"
    (tmp_path / "openspec").mkdir()
    (tmp_path / "openspec/config.yaml").write_text("schema: spec-driven\n")
    assert "provider" in invoke(tmp_path, error=True)["error"]
    assert not (tmp_path / ".alveo").exists()
    p = invoke(tmp_path, "--provider", "spec-kit", "--team", "solo")
    applied = invoke(
        tmp_path, "--provider", "spec-kit", "--team", "solo", "--approve-plan", p["digest"]
    )
    assert applied["status"]["provider"] == "spec-kit"
    assert rules.read_text() == "# Existing rules\n"
    assert invoke(tmp_path)["team_mode"] == "solo"


def test_skill_is_packaged_and_separate(tmp_path: Path) -> None:
    guide = CliRunner().invoke(app, ["bootstrap", "guide", "--runtime", "codex", "--json"])
    target = ".agents/skills/alveo/SKILL.md"
    content = json.loads(guide.stdout)["files"][target]
    assert "alveo connect" in content and "--approve-plan" in content
    args = ("--skill-only",)
    p = invoke(tmp_path, *args)
    assert not list(tmp_path.iterdir())
    assert p["content"] == content and p["path"] == target
    invoke(tmp_path, *args, "--approve-plan", "0" * 64, error=True)
    assert not list(tmp_path.iterdir())
    assert invoke(tmp_path, *args, "--approve-plan", p["digest"])["changed"]
    assert (tmp_path / target).read_text() == content
    assert not (tmp_path / ".alveo").exists()
    assert invoke(tmp_path, *args)["operation"] == "unchanged"
    (tmp_path / target).write_text("mine")
    invoke(tmp_path, *args, error=True)
    assert (tmp_path / target).read_text() == "mine"


@pytest.mark.parametrize("linked", [".agents", ".agents/skills", ".agents/skills/alveo"])
def test_skill_rejects_replaced_tree(tmp_path: Path, linked: str) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    p = invoke(tmp_path, "--skill-only")
    path = tmp_path / linked
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(outside, target_is_directory=True)
    invoke(tmp_path, "--skill-only", "--approve-plan", p["digest"], error=True)
    assert not list(outside.iterdir())


def test_block_global_skill_and_root_alias(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert "project directory" in invoke(tmp_path, "--skill-only", error=True)["error"]
    (tmp_path / "private").mkdir()
    (tmp_path / "private/site").mkdir()
    (tmp_path / "alias").symlink_to(tmp_path / "private")
    invoke(tmp_path / "alias/site", "--skill-only", error=True)
    assert not (tmp_path / ".agents").exists()


@pytest.mark.usefixtures("offline")
def test_short_summary(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["connect", "--root", str(tmp_path), "--focus", "web"])
    assert result.exit_code == 0
    assert len(result.stdout) < 1200
    assert "frontend" in result.stdout and "test-driven-development" in result.stdout
    assert ".alveo/project.json" in result.stdout and "unavailable" in result.stdout
    assert not list(tmp_path.iterdir())
