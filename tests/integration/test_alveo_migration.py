import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.lifecycle import compile_legacy_migration
from alveo.bootstrap.project import BootstrapError, _json_bytes, apply_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.finance.csv import inspect_csv


def _legacy_registration(root: Path, *, native: bool = False) -> Path:
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {
                "id": "existing",
                "kind": "software" if native else "standalone",
                "roots": ["."],
                "description": "local working notes",
            },
            "runtime": {
                "default": "codex",
                "overrides": {
                    "codex": {"credential_ref": {"store": "native", "id": "private-account"}}
                },
            },
            "team": {"mode": "fixed", "max_total_agents": 4},
            "specification": {"provider": "native"} if native else {"required": False},
        }
    )
    folder = root / ".agentfactory"
    folder.mkdir(mode=0o700)
    path = folder / "project.json"
    path.touch(mode=0o600)
    path.write_bytes(
        _json_bytes(
            {
                "schema_version": 1,
                "owner": "agentfactory",
                "manifest": manifest.model_dump(mode="json", exclude_none=True),
                "provider": "native" if native else "none",
                "lifecycle": manifest.workflow.default,
            }
        )
    )
    return path


def test_legacy_registration_uses_reviewed_portable_settings_and_preserves_source(tmp_path: Path):
    source = _legacy_registration(tmp_path)
    original = source.read_bytes()
    notes = source.with_name("notes.md")
    notes.write_text("Notes owned by the project.\n")
    runner = CliRunner()
    command = ["project", "migrate-legacy", "--root", str(tmp_path)]
    preview = runner.invoke(app, [*command, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert "private-account" not in preview.output and "local working notes" not in preview.output
    assert not (tmp_path / ".alveo").exists()
    digest = json.loads(preview.stdout)["digest"]
    assert runner.invoke(app, command).exit_code == 2
    source.write_bytes(original.replace(b'"max_total_agents": 4', b'"max_total_agents": 5'))
    assert runner.invoke(app, [*command, "--approve-plan", digest]).exit_code == 2
    assert not (tmp_path / ".alveo").exists()
    source.write_bytes(original)
    refreshed = runner.invoke(app, [*command, "--dry-run"])
    auth = [*command, "--approve-plan", json.loads(refreshed.stdout)["digest"]]
    for status in ("migrated", "unchanged"):
        outcome = runner.invoke(app, auth)
        assert outcome.exit_code == 0, outcome.output
        assert json.loads(outcome.stdout)["status"] == status
    current = json.loads((tmp_path / ".alveo/project.json").read_bytes())
    assert current["owner"] == "alveo"
    assert current["manifest"]["team"]["max_total_agents"] == 4
    assert source.read_bytes() == original
    assert notes.read_text() == "Notes owned by the project.\n"


def test_native_manifest_stays_canonical_in_its_original_location(tmp_path: Path):
    source = _legacy_registration(tmp_path, native=True)
    canon = source.with_name("specification.json")
    canon.write_text(json.dumps({"schema_version": 1, "project": {"overview": "PROJECT.md"}}))
    (tmp_path / "PROJECT.md").write_text("# Current overview\n")
    runner = CliRunner()
    command = ["project", "migrate-legacy", "--root", str(tmp_path)]
    preview = runner.invoke(app, [*command, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    applied = runner.invoke(app, [*command, "--approve-plan", json.loads(preview.stdout)["digest"]])
    assert applied.exit_code == 0, applied.output
    context = runner.invoke(app, ["project", "context", "--root", str(tmp_path), "--json"])
    assert context.exit_code == 0, context.output
    assert ".agentfactory/specification.json" in context.output
    assert not (tmp_path / ".alveo/specification.json").exists()


def test_legacy_migration_rechecks_source_before_any_write(tmp_path: Path) -> None:
    source = _legacy_registration(tmp_path)
    reviewed = compile_legacy_migration(tmp_path)
    original = source.read_bytes()
    replacement = source.with_suffix(".replacement")
    replacement.touch(mode=0o600)
    replacement.write_bytes(original)
    replacement.replace(source)
    with pytest.raises(BootstrapError, match="changed after preview"):
        apply_plan(reviewed, str(reviewed.to_dict()["digest"]))
    assert not (tmp_path / ".alveo").exists()


def test_legacy_migration_preserves_existing_target_and_refuses_symlinked_source(
    tmp_path: Path,
) -> None:
    legacy = _legacy_registration(tmp_path)
    current = tmp_path / ".alveo" / "project.json"
    current.parent.mkdir(mode=0o700)
    current.write_text("existing owner data")
    with pytest.raises(BootstrapError, match="Conflict at .alveo/project.json"):
        compile_legacy_migration(tmp_path)
    assert current.read_text() == "existing owner data"

    backup = legacy.with_name("owner-copy.json")
    legacy.rename(backup)
    legacy.symlink_to(backup.name)
    with pytest.raises(BootstrapError, match="Conflict at the managed project file"):
        compile_legacy_migration(tmp_path)


def test_competing_native_manifests_require_an_explicit_owner_choice(tmp_path: Path) -> None:
    source = _legacy_registration(tmp_path, native=True)
    legacy = source.with_name("specification.json")
    current = tmp_path / ".alveo" / "specification.json"
    current.parent.mkdir(mode=0o700)
    for path in (legacy, current):
        path.write_text('{"schema_version": 1}')
    with pytest.raises(ValueError, match="Multiple native manifests exist"):
        compile_legacy_migration(tmp_path)
    assert not current.with_name("project.json").exists()


def test_legacy_migration_refuses_changed_native_manifest(tmp_path: Path) -> None:
    source = _legacy_registration(tmp_path, native=True)
    canonical = source.with_name("specification.json")
    canonical.write_text('{"schema_version": 1, "project": {"overview": "reviewed.md"}}')
    (tmp_path / "reviewed.md").write_text("# Reviewed\n")
    (tmp_path / "changed.md").write_text("# Different\n")
    runner = CliRunner()
    command = ["project", "migrate-legacy", "--root", str(tmp_path)]
    preview = runner.invoke(app, [*command, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    canonical.write_text('{"schema_version": 1, "project": {"overview": "changed.md"}}')
    refused = runner.invoke(app, [*command, "--approve-plan", json.loads(preview.stdout)["digest"]])
    assert refused.exit_code == 2, refused.output
    assert not (tmp_path / ".alveo").exists()


def test_legacy_finance_export_is_readable():
    record = (
        "agentfactory-finance-v1\n"
        "kind,source_ref,date,currency,amount_minor,account,direction,from_account,to_account,"
        "description\ntransaction,invoice-42,2026-12-10,USD,425,cash,expense,,,\n"
    )
    assert len(inspect_csv(record.encode()).rows) == 1
