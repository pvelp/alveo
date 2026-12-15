"""A terminal user can review local setup without a host or an approval token."""

import json

import pytest
import typer
from typer.testing import CliRunner

from alveo.cli import app


@pytest.fixture
def project(tmp_path):
    root, store = tmp_path / "site", tmp_path / "private"
    root.mkdir()

    def run(*args, answers=""):
        return CliRunner().invoke(
            app,
            ["start", "--root", str(root), "--store", str(store), *args],
            input=answers,
        )

    return root, store, run


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr("alveo.cli.start._interactive", lambda: True)


def test_piped_approval_only_previews_local_setup(project):
    root, store, run = project
    result = run("Build a blog", answers="y\n")
    assert result.exit_code == 0, result.output
    for part in (
        "Preview only",
        "Balanced",
        "frontend",
        "quality-reviewer",
        "brainstorming",
        "Provider",
        ".alveo/project.json",
        ".agents/skills/alveo/SKILL.md",
        "brief.md",
        "Build a blog",
        "architecture.md",
        "request.md",
        "Show an article index",
        str(store),
        "No downloads",
        "No chats",
        "Next",
    ):
        assert part in result.output
    assert "digest" not in result.output and "--approve-plan" not in result.output
    assert not list(root.iterdir()) and not store.exists()


def test_bare_start_accept_and_repeat(project, terminal):
    root, store, run = project
    result = run(answers="Build a blog\ny\n")
    assert result.exit_code == 0, result.output
    assert "Local setup ready" in result.output and "No chats" in result.output
    assert "Build a blog" in (root / "brief.md").read_text()
    assert store.is_dir() and (root / ".agents/skills/alveo/SKILL.md").is_file()
    (root / "brief.md").write_text("Private owner text")
    again = run("New idea", answers="yes\n")
    assert again.exit_code == 0, again.output
    assert "preserve brief.md" in again.output and "Private owner" not in again.output
    assert (root / "brief.md").read_text() == "Private owner text"


def test_edit_once_then_review(project, terminal):
    root, store, run = project
    result = run(
        "Build a blog",
        "--focus",
        "api",
        "--size",
        "3",
        "--guided",
        answers="edit\nStudents\n\nNo tracking\nyes\n",
    )
    assert result.exit_code == 0, result.output
    assert "Guided" in result.output and "Team (3)" in result.output
    assert "backend" in result.output
    assert result.output.count("create brief.md") == 2
    assert "No tracking" in (root / "brief.md").read_text()
    assert "Students" in (root / "request.md").read_text()


@pytest.mark.parametrize("response", ["\n", "no\n", "maybe\n", ""])
def test_no_implicit_consent(project, terminal, response):
    root, store, run = project
    result = run("Build a blog", answers=response)
    assert "Local setup ready" not in result.output
    assert not list(root.iterdir()) and not store.exists()


def test_stale_review_refused(project, terminal, monkeypatch):
    root, store, run = project

    def change(*args, **kwargs):
        (root / "brief.md").write_text("owner")
        return "y"

    monkeypatch.setattr(typer, "prompt", change)
    result = run("Build a blog")
    assert result.exit_code == 2 and "Startup changed" in result.output
    assert (root / "brief.md").read_text() == "owner"
    assert not store.exists() and not (root / ".alveo").exists()


def test_keep_json_interface_separate(project):
    root, store, run = project
    payload = json.dumps({"idea": "Build a blog"})
    preview = json.loads(run(answers=payload).stdout)
    assert preview["state"] == "preview"
    for args in (
        ["--guide", "blog"],
        ["--practice", "frontend", "blog"],
        ["--size", "1"],
        ["--prepare"],
        ["blog", "--approve-plan", preview["digest"]],
    ):
        assert run(*args, answers=payload).exit_code == 2
    assert not list(root.iterdir()) and not store.exists()


def test_prepare_renders_explicit_downloads_and_notice(project, monkeypatch):
    root, store, run = project
    (root / "package.json").write_text('{"dependencies":{"next":"1"}}')
    downloads = ["https://example.test/a.tgz", "https://example.test/b.tgz"]
    node = "node@sha256:" + "1" * 64
    browser = "browser@sha256:" + "2" * 64
    inspections = []

    def inventory(profile, location):
        inspections.append(profile)
        return {
            "image": node,
            "browser": browser,
            "pull": True,
            "browser_pull": False,
            "download": downloads,
            "packages": [
                dict(name="example", version="1.0", url="https://example.test/x", sha512="x")
            ],
        }, []

    monkeypatch.setattr("alveo.bootstrap.start_environment.web_tools.inventory", inventory)
    plain = run("Add search")
    assert plain.exit_code == 0 and not inspections
    plan = run("Add search", "--prepare")
    assert plan.exit_code == 0, plan.output
    assert inspections == ["next"]
    for part in ["reuse example@1.0", "pull " + node, "reuse " + browser, *downloads]:
        assert part in plan.output
    (root / "go.mod").write_text("module example")
    mixed = run("Add search", "--prepare")
    assert mixed.exit_code == 0 and "mixed" in mixed.output
    assert "No automatic test environment" in mixed.output
    assert "go test ./..." in mixed.output and inspections == ["next"]
    assert not store.exists() and not (root / ".alveo").exists()
