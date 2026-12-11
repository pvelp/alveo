import json
import subprocess
import sys
from pathlib import Path


def run_cli(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alveo", *args],
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def test_software_profile_uses_pinned_upstream_stages_and_our_evolution_phase(
    tmp_path: Path,
) -> None:
    result = run_cli(tmp_path, "workflow", "profile", "--json")
    assert result.returncode == 0, result.stderr
    profile = json.loads(result.stdout)
    assert profile["id"] == "ai-dlc"
    assert profile["default_for"] == "software"
    assert profile["upstream"]["commit"] == "a278ff752ef08068e491adaebd191767e4e203d9"
    assert list(profile["phase_order"]) == [
        "initialization",
        "ideation",
        "inception",
        "construction",
        "operation",
        "evolution",
    ]
    assert len(profile["upstream"]["stages"]) == 33
    requirement = next(
        item for item in profile["upstream"]["stages"] if item["id"] == "requirements-analysis"
    )
    assert requirement["phase"] == "inception"
    assert len(requirement["sha256"]) == 64
    assert profile["extensions"]["evolution"]["source"] == "alveo"
    assert profile["execution"]["available"] is False
    resolved = profile["stage_route"]
    assert resolved["upstream_revision"] == profile["upstream"]["commit"]
    assert resolved["stages"][0]["id"] == "workspace-scaffold"
    assert resolved["stages"][-1]["id"] == "evolution"
    assert not list(tmp_path.iterdir())


def test_project_context_reads_the_same_canonical_spec_kit_feature(tmp_path: Path) -> None:
    constitutional = tmp_path / ".specify" / "memory" / "constitution.md"
    constitutional.parent.mkdir(parents=True)
    constitutional.write_text("# Project rules\n")
    feature = tmp_path / "custom" / "042-profile"
    feature.mkdir(parents=True)
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature / name).write_text(f"# {name}\n")
    result = run_cli(
        tmp_path,
        "project",
        "context",
        "--feature",
        "custom/042-profile",
        "--json",
    )
    assert result.returncode == 0, result.stderr
    context = json.loads(result.stdout)
    assert context["provider"] == "spec-kit"
    assert context["feature"] == "custom/042-profile"
    assert context["lifecycle"]["id"] == "ai-dlc"
    assert set(item["path"] for item in context["artifacts"]) == {
        ".specify/memory/constitution.md",
        "custom/042-profile/spec.md",
        "custom/042-profile/plan.md",
        "custom/042-profile/tasks.md",
    }
    assert not (tmp_path / "aidlc").exists()
    assert not (tmp_path / ".alveo").exists()
    assert not (tmp_path / ".specify" / "feature.json").exists()


def test_unregistered_context_requires_an_unambiguous_provider(tmp_path: Path) -> None:
    constitutional = tmp_path / ".specify" / "memory" / "constitution.md"
    constitutional.parent.mkdir(parents=True)
    constitutional.write_text("# Project rules\n")
    alternate = tmp_path / "openspec" / "config.yaml"
    alternate.parent.mkdir()
    alternate.write_text("schema: spec-driven\n")

    result = run_cli(tmp_path, "project", "context", "--json")
    assert result.returncode != 0
    assert "unambiguous specification provider" in result.stderr.lower()
    assert not (tmp_path / ".alveo").exists()


def test_project_context_selects_alternate_provider_without_creating_defaults(
    tmp_path: Path,
) -> None:
    config = tmp_path / "openspec/config.yaml"
    config.parent.mkdir()
    config.write_text("schema: spec-driven\n")
    current = tmp_path / "openspec/specs/identity/spec.md"
    current.parent.mkdir(parents=True)
    current.write_text("# Identity requirements\n")
    result = run_cli(tmp_path, "project", "context", "--json")
    assert result.returncode == 0, result.stderr
    context = json.loads(result.stdout)
    assert context["provider"] == "openspec"
    assert context["lifecycle"]["id"] == "ai-dlc"
    assert any(item["path"] == "openspec/specs/identity/spec.md" for item in context["artifacts"])
    assert not (tmp_path / ".specify").exists()
    assert not (tmp_path / ".alveo").exists()


def test_no_specification_is_an_explicit_read_only_context(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "project", "context", "--provider", "none", "--json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["provider"] == "none"
    assert data["artifacts"] == []
    assert data["lifecycle"] == {"id": "direct", "source": "standalone-default"}
    assert not list(tmp_path.iterdir())


def test_native_manifest_is_detected_and_competing_authority_blocks_selection(
    tmp_path: Path,
) -> None:
    native = tmp_path / ".alveo/specification.json"
    native.parent.mkdir()
    native.write_text('{"schema_version":1,"features":{"profile":{"spec":"requirements.md"}}}')
    original = tmp_path / "requirements.md"
    original.write_text("# Native feature requirements\n")
    current = run_cli(tmp_path, "project", "context", "--feature", "profile", "--json")
    assert current.returncode == 0, current.stderr
    result = json.loads(current.stdout)
    assert result["provider"] == "native"
    assert any(item["path"] == "requirements.md" for item in result["artifacts"])

    conflict = tmp_path / "openspec/config.yaml"
    conflict.parent.mkdir()
    conflict.write_text("schema: spec-driven\n")
    ambiguous = run_cli(tmp_path, "project", "context", "--json")
    assert ambiguous.returncode == 2, ambiguous.stdout
    assert "unambiguous specification provider" in ambiguous.stderr.lower()
    explicit = run_cli(tmp_path, "project", "context", "--provider", "native", "--json")
    assert explicit.returncode == 0, explicit.stderr
    assert json.loads(explicit.stdout)["provider"] == "native"
