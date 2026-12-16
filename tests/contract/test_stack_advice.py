"""Contract for local recommendations, independent of execution permissions."""

import json
from pathlib import Path

import pytest

from alveo.bootstrap.stack import advice


@pytest.mark.parametrize(
    ("name", "content", "stack", "check", "profile"),
    [
        ("go.mod", "module example", "go", "go test ./...", None),
        ("Cargo.toml", "[package]", "rust", "cargo test", None),
        ("pom.xml", "<project/>", "java", "mvn test", None),
        ("build.gradle.kts", "plugins {}", "java", "gradle test", None),
        ("Private.csproj", "<Project/>", "dotnet", "dotnet test", None),
        ("pyproject.toml", "[project]", "python", "python -m unittest discover", "unittest"),
        ("pyproject.toml", "[tool.pytest.ini_options]", "python", "python -m pytest", None),
    ],
)
def test_native_options(tmp_path: Path, name, content, stack, check, profile):
    (tmp_path / name).write_text(content)
    report = advice(tmp_path)
    assert report["state"] == "detected" and report["stacks"] == [stack]
    assert report["profile"] == profile and report["checks"] == [check]
    assert report["executed"] is False
    assert "Private" not in json.dumps(report)


@pytest.mark.parametrize(
    ("packages", "framework"),
    [
        ({"react": "19"}, "react"),
        ({"react": "19", "next": "16"}, "next"),
        ({"astro": "7", "react": "19"}, "astro"),
    ],
)
def test_node_markers_never_invoke_or_publish_commands(tmp_path: Path, packages, framework):
    marker = tmp_path / "ran"
    package = {"scripts": {"test": f"touch {marker}"}, "dependencies": packages}
    (tmp_path / "package.json").write_text(json.dumps(package))
    lock = tmp_path / "pnpm-lock.yaml"
    lock.write_text("A")
    plan = advice(tmp_path)
    assert plan["stacks"] == [framework] and plan["profile"] == framework
    assert plan["focus"] == "web" and plan["checks"] == ["pnpm test"]
    assert "touch" not in json.dumps(plan) and not marker.exists()
    assert advice(tmp_path) == plan
    lock.write_text("B")
    assert advice(tmp_path)["digest"] != plan["digest"]
    (tmp_path / "yarn.lock").touch()
    conflict = advice(tmp_path)
    assert conflict["state"] == "mixed" and conflict["checks"] == []
    assert conflict["profile"] is None


def test_separate_components_cannot_inherit_each_others_framework_or_lock(tmp_path: Path):
    for directory in ("private-app", "service"):
        (tmp_path / directory).mkdir()
    (tmp_path / "private-app/package.json").write_text('{"devDependencies":{"next":"16"}}')
    (tmp_path / "private-app/yarn.lock").touch()
    (tmp_path / "service/package.json").write_text('{"scripts":{"test":"secret"}}')
    report = advice(tmp_path)
    assert report["components"] == 2 and report["state"] == "mixed"
    assert report["stacks"] == ["next", "node"] and report["profile"] is None
    assert report["checks"] == ["npm test"]
    assert "private-app" not in json.dumps(report)
    (tmp_path / "service").rename(tmp_path / "backend")
    assert advice(tmp_path)["digest"] != report["digest"]


def test_unknown_does_not_read_hidden_generated_or_nested_checkouts(tmp_path: Path):
    empty = advice(tmp_path)
    assert empty["state"] == "unknown" and empty["stacks"] == []
    assert empty["focus"] == "general" and empty["profile"] is None and empty["checks"] == []
    assert len(bytes.fromhex(empty["digest"])) == 32
    (tmp_path / "code.unusual").touch()
    for folder in (".private", "node_modules", "nested", "target"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "package.json").touch()
    (tmp_path / "nested/.git").mkdir()
    assert advice(tmp_path) == empty


@pytest.mark.parametrize("bad", ['{"x":1,"x":2}', "{", "[]", '{"scripts":0}', "x" * 2100000])
def test_bad_manifest_blocks_profile(tmp_path: Path, bad):
    (tmp_path / "package.json").write_text(bad)
    report = advice(tmp_path)
    assert report["state"] == "incomplete" and report["profile"] is None
    assert not report["checks"]


def test_linked_marker_rejected_and_target_never_read(tmp_path: Path):
    path = tmp_path / "fixture"
    path.mkdir()
    target = tmp_path / "package.json"
    target.write_text('{"dependencies":{"next":"16"}}')
    (path / target.name).symlink_to(target)
    result = advice(path)
    assert result["state"] == "incomplete" and result["profile"] is None
    target.write_text("{}")
    assert advice(path) == result


def test_standalone_static_site_orphan_lock_and_missing_manager(tmp_path: Path):
    entry = tmp_path / "index.html"
    entry.write_text("<main>Private</main>")
    static = advice(tmp_path)
    assert static["focus"] == "web" and static["profile"] == "web"
    assert static["stacks"] == ["web"] and "Private" not in json.dumps(static)
    (tmp_path / "pnpm-lock.yaml").touch()
    orphan = advice(tmp_path)
    assert orphan["state"] == "incomplete" and orphan["profile"] is None
    (tmp_path / "package.json").write_text('{"packageManager":"npm@10"}')
    assert advice(tmp_path)["state"] == "mixed"


def test_react_native_does_not_assume_a_browser(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"dependencies":{"react":"19","react-native":"*"}}')
    report = advice(tmp_path)
    assert report["profile"] is None and report["focus"] == "general"


def test_mixed_workspaces_and_missing_lock_owner(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text("[project]")
    (tmp_path / "cargo.lock").touch()
    orphan = advice(tmp_path)
    assert orphan["state"] == "incomplete" and orphan["profile"] is None
    (tmp_path / "Cargo.toml").write_text("[workspace]")
    mixed = advice(tmp_path)
    assert mixed["state"] == "mixed" and mixed["profile"] is None
    assert mixed["checks"] == ["cargo test", "python -m unittest discover"]


def test_unreadable_lock_suppresses_wrong_default_manager(tmp_path: Path):
    (tmp_path / "package.json").write_text('{"scripts":{"test":"x"}}')
    (tmp_path / "yarn.lock").symlink_to(tmp_path / "missing")
    report = advice(tmp_path)
    assert report["state"] == "incomplete" and report["checks"] == []


@pytest.mark.parametrize(
    ("name", "content", "focus"),
    [
        ("requirements.txt", "Flask>=3\n", "api"),
        ("requirements.txt", "Django>=5\n", "api"),
        ("pyproject.toml", '[project]\ndependencies=["FastAPI[standard]"]', "api"),
        ("pyproject.toml", '[project]\ndescription="Review FastAPI and pytest"', "general"),
        ("package.json", '{"dependencies":{"express":"^5"}}', "api"),
        ("package.json", '{"scripts":{"test":"echo express"}}', "general"),
    ],
)
def test_infer_api_roles_from_dependencies_only(tmp_path: Path, name, content, focus):
    (tmp_path / name).write_text(content)
    plan = advice(tmp_path)
    assert plan["focus"] == focus
    if focus == "api":
        assert plan["profile"] is None and not plan["checks"]
    elif "python" in plan["stacks"]:
        assert plan["profile"] == "unittest"


@pytest.mark.parametrize(
    ("name", "text", "checks"),
    [
        ("pyproject.toml", "[tool.ruff]", []),
        (
            "pyproject.toml",
            '[tool.poetry.group.dev.dependencies]\npytest = "*"',
            ["python -m pytest"],
        ),
        ("pyproject.toml", '[tool.poetry.dev-dependencies]\npytest = "*"', ["python -m pytest"]),
        ("setup.cfg", "[tool:pytest]\naddopts = -q", ["python -m pytest"]),
        ("Pipfile", '[dev-packages]\npytest = "*"', ["python -m pytest"]),
        ("setup.py", "raise RuntimeError('must never run')", []),
    ],
)
def test_unittest_requires_python_project_evidence(tmp_path, name, text, checks):
    (tmp_path / name).write_text(text)
    result = advice(tmp_path)
    assert result["checks"] == checks
    assert result["profile"] is None


def test_node_server_and_ui_combination_requires_explicit_selection(tmp_path):
    (tmp_path / "package.json").write_text('{"dependencies":{"react":"19","express":"5"}}')
    report = advice(tmp_path)
    assert report["state"] == "mixed" and report["profile"] is None
