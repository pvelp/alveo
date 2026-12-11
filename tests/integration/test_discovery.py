import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest


def discover(root: Path) -> dict[str, object]:
    from alveo.bootstrap.discovery import discover_project

    return discover_project(root).to_dict()


def write(root: Path, relative: str, content: str = "") -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_collects_local_provider_and_component_evidence(tmp_path: Path) -> None:
    write(tmp_path, ".specify/memory/constitution.md")
    write(tmp_path, ".specify/feature.json", '{"feature_directory":"requirements/001-custom"}')
    write(tmp_path, "requirements/001-custom/spec.md")
    write(tmp_path, "openspec/config.yaml")
    write(tmp_path, "aidlc-docs/workspace/intent/aidlc-state.md")
    write(tmp_path, ".kiro/steering/product.md")
    write(tmp_path, "AGENTS.md", "Use the declared development workflow.")
    write(tmp_path, "CLAUDE.md", "Use the upstream development workflow.")
    write(tmp_path, ".github/workflows/ci.yml")
    write(tmp_path, "docs/adr/001-decision.md")
    write(tmp_path, "services/api/pyproject.toml")
    write(tmp_path, "services/web/package.json")
    write(tmp_path, "services/api/compose.yaml")
    write(tmp_path, "services/api/deploy/Chart.yaml")
    write(tmp_path, "services/api/deploy/k8s/service.yaml")
    write(tmp_path, "services/api/api.proto")
    write(tmp_path, "services/api/openapi.yaml")
    write(tmp_path, ".github/CODEOWNERS")
    write(tmp_path, ".github/ISSUE_TEMPLATE/bug.md")

    report = discover(tmp_path)

    assert report["provider_inventory_complete"] is True
    assert report["providers"] == ["cc-sdd", "openspec", "spec-kit"]
    assert report["repositories"] == []
    assert {component["path"] for component in report["components"]} == {
        "services/api",
        "services/api/deploy",
        "services/web",
    }
    assert {item["kind"] for item in report["disagreements"]} >= {
        "provider-selection",
        "instruction-precedence",
        "component-boundary",
    }
    observations = {item["path"]: item for item in report["evidence"]}
    assert observations["requirements/001-custom/spec.md"]["kind"] == "spec-kit-artifact"
    assert observations[".github/workflows/ci.yml"]["kind"] == "ci"
    assert observations["aidlc-docs/workspace/intent/aidlc-state.md"]["kind"] == "ai-dlc-state"
    assert observations["docs/adr/001-decision.md"]["kind"] == "adr"
    assert observations["services/api/deploy/k8s/service.yaml"]["kind"] == "kubernetes"
    assert observations["services/api/openapi.yaml"]["kind"] == "api-schema"
    assert observations[".github/ISSUE_TEMPLATE/bug.md"]["kind"] == "tracker-hint"
    assert all(item["confidence"] in {"observed", "inferred"} for item in observations.values())
    assert discover(tmp_path) == report


def test_never_follows_symlinks_or_private_directories(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside"
    write(outside, "openspec/config.yaml")
    write(root, ".ssh/AGENTS.md")
    write(root, "safe/.ssh/AGENTS.md")
    write(root, ".venv/lib/pyproject.toml")
    (root / "alias").symlink_to(outside, target_is_directory=True)
    (root / "AGENTS.md").symlink_to(outside / "openspec/config.yaml")
    os.mkfifo(root / "package.json")
    write(root, ".specify/feature.json", '{"feature_directory":"../outside/openspec"}')

    report = discover(root)

    assert report["provider_inventory_complete"] is False
    assert report["providers"] == ["spec-kit"]
    assert {item["path"] for item in report["evidence"]} == {".specify/feature.json"}
    assert report["warnings"]
    with pytest.raises(ValueError):
        discover(root / "alias")
    with pytest.raises(ValueError):
        discover(outside / "openspec/config.yaml")
    with pytest.raises(ValueError):
        discover(Path.home())
    with pytest.raises(ValueError):
        discover(Path(Path.home().anchor))


def test_cli_discovers_only_the_ordered_explicit_root_set(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from alveo.cli import app

    api, web, unselected = (tmp_path / name for name in ("api", "web", "unselected"))
    write(api, "pyproject.toml")
    write(api, "openspec/config.yaml")
    write(web, "services/client/package.json")
    write(web, ".kiro/steering/architecture.md")
    write(unselected, ".specify/memory/constitution.md")
    runner = CliRunner()
    result = runner.invoke(app, ["inspect", "--root", str(web), "--root", str(api), "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["roots"] == [str(api.resolve()), str(web.resolve())]
    projects = data["workspaces"]
    assert [item["providers"] for item in projects] == [["openspec"], ["cc-sdd"]]
    assert projects[1]["components"][0]["path"] == "services/client"
    assert "unselected" not in result.output
    reversed_args = runner.invoke(
        app, ["inspect", "--root", str(api), "--root", str(web), "--json"]
    )
    assert reversed_args.output == result.output


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        timeout=10,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="Git fixture setup requires Git")
def test_git_roots_and_dirty_content_are_observed_without_executing_git_hooks(
    tmp_path: Path,
) -> None:
    clean = tmp_path / "clean"
    dirty = tmp_path / "dirty"
    staged = tmp_path / "staged"
    for repository in (clean, dirty, staged):
        repository.mkdir()
        git(repository, "init", "-q")
        git(repository, "config", "user.name", "Discovery test")
        git(repository, "config", "user.email", "test@example.invalid")
        write(repository, "README.md", "Committed")
        git(repository, "add", "README.md")
        git(repository, "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Initial")
    user_file = write(dirty, "README.md", "User edit")
    write(staged, "README.md", "Staged change")
    git(staged, "add", "README.md")
    symlinked_metadata = tmp_path / "unsafe" / ".git"
    symlinked_metadata.parent.mkdir()
    symlinked_metadata.symlink_to(clean / ".git", target_is_directory=True)
    write(dirty, ".gitattributes", "README.md filter=discovery-test\n")
    hook = write(dirty, "tool", "#!/bin/sh\ntouch executed\ncat\n")
    hook.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    git(dirty, "config", "filter.discovery-test.clean", "./tool")
    git(dirty, "config", "core.fsmonitor", "./tool")
    git(dirty, "config", "core.hooksPath", ".git/hooks")
    write(dirty, ".git/hooks/AGENTS.md", "Git metadata must not become project evidence.")
    write(dirty, ".git/hooks/pre-commit", "#!/bin/sh\ntouch executed\n").chmod(0o700)

    report = discover(tmp_path)

    assert {item["path"]: item["dirty"] for item in report["repositories"]} == {
        "clean": False,
        "dirty": True,
        "staged": True,
    }
    assert user_file.read_text(encoding="utf-8") == "User edit"
    assert not (dirty / "executed").exists()
    assert all(".git/hooks/AGENTS.md" not in item["path"] for item in report["evidence"])


def test_reports_truncated_inventory_on_deep_tree(tmp_path: Path) -> None:
    write(tmp_path, ("level/" * 100) + "AGENTS.md")

    report = discover(tmp_path)

    assert report["provider_inventory_complete"] is False
    assert report["warnings"]


def test_does_not_inventory_git_metadata_as_an_explicit_project(tmp_path: Path) -> None:
    write(tmp_path, ".git/docs/AGENTS.md")

    with pytest.raises(ValueError):
        discover(tmp_path / ".git/docs")
    assert discover(tmp_path)["repositories"] == []


@pytest.mark.skipif(shutil.which("git") is None, reason="Git fixture setup requires Git")
def test_detects_providers_and_component_ownership_inside_nested_repositories(
    tmp_path: Path,
) -> None:
    project = tmp_path / "workspace"
    repo = project / "app"
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    write(repo, "openspec/config.yaml")
    write(repo, "package.json")
    write(project, "pyproject.toml")

    report = discover(project)

    assert report["providers"] == ["openspec"]
    assert {item["path"]: item["repository"] for item in report["components"]} == {
        ".": None,
        "app": "app",
    }


def test_reports_declared_submodules_without_following_external_metadata(tmp_path: Path) -> None:
    project = tmp_path / "workspace"
    external = write(tmp_path, "outside", '[submodule "external"]\npath = private\n')
    write(
        project,
        ".gitmodules",
        '[submodule "engine"]\npath = libs/engine\n'
        '[submodule "escape"]\npath = ../private\n'
        f"[include]\npath = {external}\n",
    )
    write(project, "libs/engine/.git", f"gitdir: {tmp_path / 'outside-repository'}\n")
    write(project, "other/.git", f"gitdir: {tmp_path / 'other-repository'}\n")

    report = discover(project)

    assert report["provider_inventory_complete"] is True
    assert report["submodules"] == [
        {"path": "libs/engine", "evidence": ".gitmodules", "confidence": "observed"}
    ]
    assert [(item["path"], item["kind"], item["dirty"]) for item in report["repositories"]] == [
        ("libs/engine", "submodule", None),
        ("other", "git-link", None),
    ]


@pytest.mark.skipif(shutil.which("git") is None, reason="Git fixture setup requires Git")
def test_git_executable_bit_change_never_reports_clean(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    script = write(tmp_path, "tool", "#!/bin/sh\n")
    script.chmod(0o644)
    git(tmp_path, "add", "tool")
    git(
        tmp_path,
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "user.name=Discovery test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-qm",
        "Initial",
    )
    assert discover(tmp_path)["repositories"][0]["dirty"] is False

    original = script.stat()
    script.chmod(0o755)
    assert script.stat().st_size == original.st_size
    assert script.stat().st_mtime_ns == original.st_mtime_ns

    assert discover(tmp_path)["repositories"][0]["dirty"] is not False


def test_reports_unavailable_spec_kit_override_as_incomplete(tmp_path: Path) -> None:
    write(tmp_path, ".specify/feature.json", '{"feature_directory":"requirements/001-missing"}')

    report = discover(tmp_path)

    assert report["providers"] == ["spec-kit"]
    assert report["provider_inventory_complete"] is False
    assert report["warnings"]
