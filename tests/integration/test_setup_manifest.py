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


def test_preview_is_deterministic_and_preserves_a_spec_kit_checkout(tmp_path: Path) -> None:
    spec = tmp_path / ".specify" / "memory" / "constitution.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("Owner's constitution\n")
    config = tmp_path / "manifest.json"
    config.write_text(
        '{"schema_version":1,"project":{"id":"example","kind":"software","roots":["."]}}'
    )
    args = ("setup", "--config", str(config), "--non-interactive", "--dry-run", "--json")

    first = run_cli(tmp_path, *args)
    assert first.returncode == 0, first.stderr
    second = run_cli(tmp_path, *args)
    assert second.returncode == 0, second.stderr
    assert first.stdout == second.stdout
    plan = json.loads(first.stdout)
    assert plan["provider"] == "spec-kit"
    assert plan["lifecycle"] == "ai-dlc"
    assert plan["changes"][0]["path"] == ".alveo/project.json"
    assert len(plan["digest"]) == 64
    assert not (tmp_path / ".alveo").exists()
    assert spec.read_text() == "Owner's constitution\n"


def test_apply_binds_approval_to_the_current_plan(tmp_path: Path) -> None:
    config = tmp_path / "manifest.json"
    config.write_text(
        '{"schema_version":1,"project":{"id":"personal","kind":"standalone","roots":["."]}}'
    )
    args = ("setup", "--config", str(config), "--non-interactive", "--json")

    preview = run_cli(tmp_path, *args, "--dry-run")
    assert preview.returncode == 0, preview.stderr
    digest = json.loads(preview.stdout)["digest"]
    denied = run_cli(tmp_path, *args, "--approve-plan", "f" * 64)
    assert denied.returncode != 0
    assert not (tmp_path / ".alveo").exists()

    applied = run_cli(tmp_path, *args, "--approve-plan", digest)
    assert applied.returncode == 0, applied.stderr
    owned = tmp_path / ".alveo" / "project.json"
    before = owned.read_bytes()

    repeated = run_cli(tmp_path, *args, "--approve-plan", digest)
    assert repeated.returncode == 0, repeated.stderr
    assert not json.loads(repeated.stdout)["changes"]
    assert owned.read_bytes() == before


def test_setup_preserves_a_conflicting_managed_path(tmp_path: Path) -> None:
    config = tmp_path / "manifest.json"
    config.write_text(
        '{"schema_version":1,"project":{"id":"personal","kind":"standalone","roots":["."]}}'
    )
    managed = tmp_path / ".alveo"
    managed.mkdir()
    original = managed / "project.json"
    original.write_bytes(b'{"kept":"user file"}\n')

    result = run_cli(tmp_path, "setup", "--config", str(config), "--dry-run", "--json")
    assert result.returncode != 0
    assert "conflict" in result.stderr.lower()
    assert original.read_bytes() == b'{"kept":"user file"}\n'


def test_setup_rejects_managed_directory_symlink(tmp_path: Path) -> None:
    config = tmp_path / "manifest.json"
    config.write_text(
        '{"schema_version":1,"project":{"id":"personal","kind":"standalone","roots":["."]}}'
    )
    external = tmp_path / "external"
    external.mkdir()
    (tmp_path / ".alveo").symlink_to(external, target_is_directory=True)

    result = run_cli(tmp_path, "setup", "--config", str(config), "--dry-run", "--json")
    assert result.returncode != 0
    assert "managed directory" in result.stderr.lower()
    assert not list(external.iterdir())


def test_setup_reports_unsupported_root_layout_before_registration(tmp_path: Path) -> None:
    config = tmp_path / "manifest.json"
    config.write_text(
        '{"schema_version":1,"project":{"id":"example","kind":"software","roots":["app"]}}'
    )
    (tmp_path / "app").mkdir()

    result = run_cli(tmp_path, "setup", "--config", str(config), "--dry-run", "--json")
    assert result.returncode != 0
    assert "roots" in result.stderr.lower()
    assert not (tmp_path / ".alveo").exists()


def test_status_reads_current_registration(tmp_path: Path) -> None:
    initial = run_cli(tmp_path, "status", "--json")
    assert initial.returncode == 0, initial.stderr
    assert json.loads(initial.stdout)["status"] == "unregistered"

    config = tmp_path / "manifest.json"
    config.write_text(
        '{"schema_version":1,"project":{"id":"personal","kind":"standalone","roots":["."]}}'
    )
    preview = run_cli(tmp_path, "init", "--config", str(config), "--dry-run", "--json")
    assert preview.returncode == 0, preview.stderr
    digest = json.loads(preview.stdout)["digest"]
    applied = run_cli(tmp_path, "setup", "--config", str(config), "--approve-plan", digest)
    assert applied.returncode == 0, applied.stderr

    result = run_cli(tmp_path, "status", "--json")
    assert result.returncode == 0, result.stderr
    status = json.loads(result.stdout)
    assert status["status"] == "registered"
    assert status["project_id"] == "personal"
    assert status["provider"] == "none"
    assert status["lifecycle"] == "direct"


def test_config_schema_shows_bootstrap_schema(tmp_path: Path) -> None:
    result = run_cli(tmp_path, "config", "schema")
    assert result.returncode == 0, result.stderr
    schema = json.loads(result.stdout)
    assert schema["title"] == "BootstrapManifest"
    assert "schema_version" in schema["required"]


def test_status_rejects_an_impossible_registration(tmp_path: Path) -> None:
    managed = tmp_path / ".alveo"
    managed.mkdir()
    content = {
        "schema_version": 1,
        "owner": "alveo",
        "manifest": {
            "schema_version": 1,
            "project": {"id": "test", "kind": "software", "roots": ["."]},
        },
        "provider": "none",
        "lifecycle": "ai-dlc",
    }
    (managed / "project.json").write_text(json.dumps(content))
    result = run_cli(tmp_path, "status", "--json")
    assert result.returncode != 0
    assert "registration is invalid" in result.stderr.lower()
