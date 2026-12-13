import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan, registration_status
from alveo.cli import app
from alveo.config import BootstrapManifest


def registered_fixture(root: Path) -> BootstrapManifest:
    manifest = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {
                "id": "example",
                "kind": "software",
                "roots": ["."],
                "description": "local-private-description",
            },
            "runtime": {
                "default": "codex",
                "overrides": {
                    "codex": {
                        "mode": "interactive",
                        "credential_ref": {"store": "native", "id": "private-key-id"},
                    }
                },
            },
            "environments": {
                "testing": {
                    "runtime": {
                        "overrides": {
                            "codex": {
                                "mode": "headless",
                                "credential_ref": {"store": "vault", "id": "nested-private-key"},
                            }
                        }
                    }
                }
            },
            "team": {"mode": "fixed", "template": "core", "max_total_agents": 4},
            "specification": {"canonical_links": {"backlog": "planning/approved.md"}},
        }
    )
    plan = compile_plan(manifest, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    return manifest


def test_portable_bundle_uses_the_same_approval_bound_setup(tmp_path: Path) -> None:
    runner = CliRunner()
    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    registered_fixture(source)
    result = runner.invoke(app, ["export", "--root", str(source)])
    assert result.exit_code == 0, result.output
    assert (
        "private-key-id" not in result.stdout and "local-private-description" not in result.stdout
    )
    assert "nested-private-key" not in result.stdout
    bundle = tmp_path / "bundle.json"
    bundle.write_text(result.stdout)
    manifest_path = tmp_path / "manifest.json"
    portable = json.loads(result.stdout)["manifest"]
    assert portable["team"]["max_total_agents"] == 4
    assert portable["runtime"]["overrides"] == {"codex": {"mode": "interactive"}}
    assert portable["environments"]["testing"]["runtime"]["overrides"] == {
        "codex": {"mode": "headless"}
    }
    assert portable["specification"]["provider"] == "spec-kit"
    assert portable["specification"]["canonical_links"]["backlog"] == "planning/approved.md"
    manifest_path.write_text(json.dumps(portable))
    cli = ["import", str(bundle), "--root", str(target)]
    preview = runner.invoke(app, [*cli, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    normal = runner.invoke(
        app, ["setup", "--config", str(manifest_path), "--root", str(target), "--dry-run"]
    )
    assert normal.exit_code == 0, normal.output
    assert json.loads(preview.stdout) == json.loads(normal.stdout)
    assert runner.invoke(app, cli).exit_code == 2
    assert not (target / ".alveo").exists()
    approved = json.loads(preview.stdout)["digest"]
    assert runner.invoke(app, [*cli, "--approve-plan", approved]).exit_code == 0
    assert runner.invoke(app, [*cli, "--approve-plan", approved]).exit_code == 0
    assert registration_status(target)["project_id"] == "example"


def test_portable_import_rejects_integrity_failure_and_disallowed_content(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    registered_fixture(root)
    runner = CliRunner()
    exported = runner.invoke(app, ["export", "--root", str(root)])
    assert exported.exit_code == 0, exported.output
    target = tmp_path / "target"
    target.mkdir()
    bundle_path = tmp_path / "edited.json"
    bundle = json.loads(exported.stdout)
    bundle["manifest"]["project"]["id"] = "tampered"
    args = ["import", str(bundle_path), "--root", str(target), "--dry-run"]
    bundle_path.write_text(json.dumps(bundle))
    rejected = runner.invoke(app, args)
    assert rejected.exit_code == 2 and "integrity" in rejected.output
    for violation in ("private-field", "traversal", "future-version"):
        bundle = json.loads(exported.stdout)
        data = bundle["manifest"]
        if violation == "private-field":
            data["runtime"]["overrides"]["codex"]["credential_ref"] = {
                "store": "native",
                "id": "secret-placeholder",
            }
        elif violation == "traversal":
            data["specification"]["canonical_links"]["backlog"] = "../another-workspace.md"
        else:
            bundle["schema_version"] = 2
        encoded = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
        bundle["manifest_sha256"] = hashlib.sha256(encoded).hexdigest()
        bundle_path.write_text(json.dumps(bundle))
        rejected = runner.invoke(app, args)
        assert rejected.exit_code == 2 and "secret-placeholder" not in rejected.output
    assert not (target / ".alveo").exists()


def test_restore_preserves_registration_and_archive_against_conflicts(tmp_path: Path) -> None:
    runner = CliRunner()
    registered_fixture(tmp_path)
    original = tmp_path / ".alveo/project.json"
    bytes_before = original.read_bytes()
    detach = ["detach", "--root", str(tmp_path)]
    preview = json.loads(runner.invoke(app, [*detach, "--dry-run"]).stdout)
    assert runner.invoke(app, [*detach, "--approve-plan", preview["digest"]]).exit_code == 0
    (change,) = preview["changes"]
    archive = tmp_path / change["destination"]
    restore = [
        "project",
        "restore",
        archive.name,
        "--root",
        str(tmp_path),
        "--sha256",
        change["sha256"],
    ]
    preview = runner.invoke(app, [*restore, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    digest = json.loads(preview.stdout)["digest"]
    archive.write_bytes(bytes_before + b"\n")
    rejected = runner.invoke(app, [*restore, "--approve-plan", digest])
    assert rejected.exit_code == 2 and "integrity" in rejected.output
    archive.write_bytes(bytes_before)
    original.write_bytes(b"user owned bytes")
    assert runner.invoke(app, [*restore, "--approve-plan", digest]).exit_code == 2
    assert original.read_bytes() == b"user owned bytes"
    original.unlink()
    preview = runner.invoke(app, [*restore, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    auth = [*restore, "--approve-plan", json.loads(preview.stdout)["digest"]]
    assert runner.invoke(app, auth).exit_code == 0
    assert runner.invoke(app, auth).exit_code == 0
    assert original.read_bytes() == archive.read_bytes() == bytes_before


def test_import_recovers_a_lost_acknowledgment_after_atomic_registration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alveo.bootstrap import project
    from alveo.bootstrap.lifecycle import export_bundle, load_bundle

    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    registered_fixture(source)
    bundle = tmp_path / "bundle.json"
    bundle.write_text(export_bundle(source).model_dump_json(exclude_none=True))
    plan = compile_plan(load_bundle(bundle), target)
    digest = str(plan.to_dict()["digest"])
    publish = project._publish_registration

    def lost_ack(directory: int, content: bytes) -> bool:
        assert publish(directory, content)
        raise OSError("acknowledgment interrupted after commit")

    with monkeypatch.context() as simulated:
        simulated.setattr(project, "_publish_registration", lost_ack)
        with pytest.raises(OSError, match="interrupted"):
            apply_plan(plan, digest)
    assert apply_plan(plan, digest) is False
    assert (target / ".alveo/project.json").read_bytes() == plan.content


def test_restore_rechecks_in_place_archive_edit_after_compilation(tmp_path: Path) -> None:
    from alveo.bootstrap.lifecycle import compile_restore
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.bootstrap.project import BootstrapError

    registered_fixture(tmp_path)
    detach = compile_detach(tmp_path)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    archive = tmp_path / ".alveo" / detach.archive
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    plan, _ = compile_restore(tmp_path, archive.name, digest)
    archive.write_bytes(b"now owned by the user\n")
    with pytest.raises(BootstrapError, match="archive changed"):
        apply_plan(plan, str(plan.to_dict()["digest"]))
    assert archive.read_bytes() == b"now owned by the user\n"
    assert not (tmp_path / ".alveo/project.json").exists()


def test_export_rejects_host_paths_from_edited_registration(tmp_path: Path) -> None:
    registered_fixture(tmp_path)
    registration = tmp_path / ".alveo/project.json"
    data = json.loads(registration.read_bytes())
    data["manifest"]["project"]["roots"] = ["/private/host-specific-root"]
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    registration.write_text(encoded)
    result = CliRunner().invoke(app, ["export", "--root", str(tmp_path)])
    assert result.exit_code == 2, result.output
    assert "host-specific-root" not in result.output
    assert registration.read_text() == encoded


def test_bundle_reader_rejects_host_roots_even_with_matching_hash(tmp_path: Path) -> None:
    from alveo.bootstrap.lifecycle import export_bundle, load_bundle
    from alveo.bootstrap.project import BootstrapError

    registered_fixture(tmp_path)
    data = export_bundle(tmp_path).model_dump(mode="json", exclude_none=True)
    data["manifest"]["project"]["roots"] = ["/another/host"]
    encoded = json.dumps(data["manifest"], ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    data["manifest_sha256"] = hashlib.sha256(encoded.encode()).hexdigest()
    bundle = tmp_path / "bundle.json"
    bundle.write_text(json.dumps(data))
    with pytest.raises(BootstrapError, match="project root"):
        load_bundle(bundle)


def test_backup_keeps_project_active_and_restores_exact_private_registration(
    tmp_path: Path,
) -> None:
    runner = CliRunner()
    registered_fixture(tmp_path)
    active = tmp_path / ".alveo/project.json"
    original = active.read_bytes()
    user_file = tmp_path / "work.txt"
    user_file.write_text("owner edits")
    cli = ["bootstrap", "backup", "--root", str(tmp_path)]
    preview = runner.invoke(app, [*cli, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    report = json.loads(preview.stdout)
    assert "private-key-id" not in preview.output
    archive = tmp_path / report["archive"]
    assert not archive.exists()
    assert runner.invoke(app, [*cli, "--approve-plan", "wrong"]).exit_code == 2
    assert runner.invoke(app, cli).exit_code == 2
    approved = [*cli, "--approve-plan", report["digest"]]
    result = runner.invoke(app, approved)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["changed"]
    assert active.read_bytes() == archive.read_bytes() == original
    assert archive.stat().st_mode & 0o777 == 0o600
    assert not json.loads(runner.invoke(app, approved).stdout)["changed"]
    active.unlink()
    restore = [
        "project",
        "restore",
        archive.name,
        "--root",
        str(tmp_path),
        "--sha256",
        report["archive_sha256"],
    ]
    preview = runner.invoke(app, [*restore, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    digest = json.loads(preview.stdout)["digest"]
    assert runner.invoke(app, [*restore, "--approve-plan", digest]).exit_code == 0
    assert active.read_bytes() == archive.read_bytes() == original
    assert user_file.read_text() == "owner edits"


def test_backup_preserves_conflicting_destination_and_changed_source(tmp_path: Path) -> None:
    runner = CliRunner()
    registered_fixture(tmp_path)
    cli = ["bootstrap", "backup", "--root", str(tmp_path)]
    preview = runner.invoke(app, [*cli, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    report = json.loads(preview.stdout)
    archive = tmp_path / report["archive"]
    archive.write_bytes(b"untouched")
    archive.chmod(0o600)
    approved = [*cli, "--approve-plan", report["digest"]]
    assert runner.invoke(app, approved).exit_code == 2
    assert archive.read_bytes() == b"untouched"
    archive.unlink()
    active = tmp_path / ".alveo/project.json"
    active.write_bytes(active.read_bytes() + b"\n")
    assert runner.invoke(app, approved).exit_code == 2
    assert not archive.exists()


def test_restore_refuses_edited_archive_with_a_new_matching_checksum(tmp_path: Path) -> None:
    from alveo.bootstrap.lifecycle import compile_restore
    from alveo.bootstrap.ownership import apply_detach, compile_detach
    from alveo.bootstrap.project import BootstrapError

    registered_fixture(tmp_path)
    detach = compile_detach(tmp_path)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    archive = tmp_path / ".alveo" / detach.archive
    edited = json.loads(archive.read_bytes())
    edited["user_note"] = "unowned content"
    archive.write_text(json.dumps(edited))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    with pytest.raises(BootstrapError, match="modified"):
        compile_restore(tmp_path, archive.name, digest)
    assert not (tmp_path / ".alveo/project.json").exists()
