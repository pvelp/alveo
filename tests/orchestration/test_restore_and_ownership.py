import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from test_package_staleness import FEATURE, NOW, _checkout, _request, _scheduler
from typer.testing import CliRunner

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration.recovery import RecoveryError, backup_run, restore_run
from alveo.orchestration.runs import _digest, cancel_run, enqueue_run, plan_work_package
from alveo.storage import (
    EventInput,
    LocalEventStore,
    ProjectScope,
    StorageError,
    supports_fixed_wal,
)

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def running(tmp_path: Path):
    root = tmp_path / "project"
    directory = _checkout(root)
    package = plan_work_package(root, FEATURE, "T001", directory, _request("accounts"))
    enqueue_run(root, FEATURE, "T001", directory, package.run_id)
    scheduler, _, worker, _, _ = _scheduler(directory, package.scope)
    scheduler.plan(package, now=NOW)
    ready = scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    lease = scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=ready.revision,
        live_admission_digest=package.admission_digest,
        deadline=NOW + timedelta(seconds=10),
        now=NOW,
    )
    scheduler.record_start(
        lease, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
    )
    output = tmp_path / "owner-private"
    output.mkdir(mode=0o700)
    return root, directory, output, package


def test_restored_run_inventory_is_inert_and_preserves_exact_artifact_generation(tmp_path: Path):
    root, directory, output, package = running(tmp_path)
    backup = output / "backup"
    manifest = backup_run(root, directory, package.run_id, backup)
    assert manifest.checkpoint.owner == "alveo"
    task = manifest.checkpoint.tasks[0]
    assert task.package_id == package.package_id and task.phase == "running"
    assert task.holds_resources and task.open_budget_reservation
    assert {item.path for item in manifest.artifacts} >= {
        f"{FEATURE}/tasks.md",
        "controls/accounts.json",
        "controls/criteria.md",
    }

    contract = root / "controls/accounts.json"
    previous = contract.read_bytes()
    assert cancel_run(root, directory, package.run_id)["state"] == "cancelled"
    contract.write_bytes(b"owner edited after backup")
    original_head = LocalEventStore(directory, create=False).head_sequence(package.scope)
    destination = output / "restored"
    result = restore_run(root, backup, destination, reviewed_digest=manifest.digest)
    assert result.admission_available is False
    assert manifest.checkpoint.run_state == "planned"
    assert result.changed_artifacts == ("controls/accounts.json",)
    assert "held-lease-at-snapshot" in result.blockers
    assert "receiver-reconciliation-required" in result.blockers
    digest = hashlib.sha256(previous).hexdigest()
    assert (destination / "artifacts" / digest).read_bytes() == previous
    assert contract.read_bytes() == b"owner edited after backup"
    assert LocalEventStore(directory, create=False).head_sequence(package.scope) == original_head
    with pytest.raises(StorageError, match="No ALVEO"):
        LocalEventStore(destination, create=False)
    with closing(
        sqlite3.connect(f"{(destination / 'snapshot.sqlite3').as_uri()}?mode=ro", uri=True)
    ) as reopened:
        assert reopened.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert reopened.execute("SELECT max(sequence) FROM execution_event").fetchone() == (
            manifest.checkpoint.head_sequence,
        )


@pytest.mark.parametrize("target", ("manifest", "snapshot", "artifact", "link"))
def test_tampered_backup_never_publishes_any_restore(tmp_path: Path, target: str) -> None:
    root, directory, output, package = running(tmp_path)
    backup = output / "backup"
    manifest = backup_run(root, directory, package.run_id, backup)
    if target == "manifest":
        path = backup / "manifest.json"
        value = json.loads(path.read_bytes())
        value["checkpoint"]["owner"] = "provider-native"
        path.write_text(json.dumps(value))
    elif target == "snapshot":
        path = backup / "snapshot.sqlite3"
        path.write_bytes(path.read_bytes() + b"bad")
    else:
        path = backup / "artifacts" / manifest.artifacts[0].sha256
        if target == "link":
            outside = tmp_path / "other"
            path.replace(outside)
            path.symlink_to(outside)
        else:
            path.write_bytes(b"changed")
    existing = output / "current"
    existing.mkdir(mode=0o700)
    sentinel = existing / "keep"
    sentinel.write_bytes(b"prior owner data")
    with pytest.raises((RecoveryError, OSError)):
        restore_run(root, backup, output / "restored", reviewed_digest=manifest.digest)
    with pytest.raises((RecoveryError, OSError)):
        restore_run(root, backup, existing, reviewed_digest=manifest.digest)
    assert not (output / "restored").exists()
    assert sentinel.read_bytes() == b"prior owner data"
    assert not list(output.glob(".recovery-*"))


def test_source_scope_and_drift_cannot_be_silently_backed_up(tmp_path: Path) -> None:
    root, directory, output, package = running(tmp_path)
    contract = root / "controls/accounts.json"
    original = contract.read_bytes()
    contract.write_bytes(b"unreviewed drift")
    with pytest.raises(RecoveryError, match="artifact generation"):
        backup_run(root, directory, package.run_id, output / "stale")
    contract.write_bytes(original)
    store = LocalEventStore(directory, create=False)
    store.append(
        ProjectScope(tenant_id="other", project_id="other"),
        EventInput(
            event_id="other-event",
            actor_id="other",
            kind="other.event",
            correlation_id="other",
            payload={"private": "other tenant"},
        ),
    )
    with pytest.raises(RecoveryError, match="single project scope"):
        backup_run(root, directory, package.run_id, output / "cross-scope")
    assert not list(output.iterdir())


def test_snapshot_refuses_native_checkpoint_ownership(tmp_path: Path) -> None:
    root, directory, output, package = running(tmp_path)
    store = LocalEventStore(directory, create=False)
    original = store.get_event(package.scope, package.run_id)
    assert original is not None
    payload = json.loads(original.payload_json)
    payload["lifecycle_binding"]["checkpoint_owner"] = "provider-native"
    run_id = _digest(payload)
    store.append(
        package.scope,
        EventInput(
            event_id=run_id,
            actor_id="owner",
            kind="run.planned",
            correlation_id=run_id,
            payload=payload,
        ),
    )
    with pytest.raises(RecoveryError, match="single ALVEO checkpoint owner"):
        backup_run(root, directory, run_id, output / "native")
    assert not list(output.iterdir())


def test_snapshot_refuses_previous_registration_history(tmp_path: Path) -> None:
    root, directory, output, old_package = running(tmp_path)
    detach = compile_detach(root)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    attach = compile_plan(
        BootstrapManifest.model_validate(
            {"schema_version": 1, "project": {"id": "example", "kind": "software", "roots": ["."]}}
        ),
        root,
    )
    assert apply_plan(attach, str(attach.to_dict()["digest"]))
    package = plan_work_package(root, FEATURE, "T001", directory, _request("accounts"))
    assert package.run_id != old_package.run_id
    assert package.scope == old_package.scope
    enqueue_run(root, FEATURE, "T001", directory, package.run_id)
    with pytest.raises(RecoveryError, match="another project registration"):
        backup_run(root, directory, package.run_id, output / "cross-registration")
    assert not list(output.iterdir())


def test_recovery_cli_round_trip_requires_exact_digest_and_new_destination(tmp_path: Path) -> None:
    root, directory, output, package = running(tmp_path)
    backup = output / "backup"
    restored = output / "restored"
    cli = CliRunner()
    capture = cli.invoke(
        app,
        [
            "recovery",
            "backup",
            package.run_id,
            "--root",
            str(root),
            "--store",
            str(directory),
            "--destination",
            str(backup),
        ],
    )
    assert capture.exit_code == 0, capture.output
    digest = json.loads(capture.stdout)["digest"]
    command = [
        "recovery",
        "restore",
        str(backup),
        "--root",
        str(root),
        "--destination",
        str(restored),
        "--reviewed-digest",
    ]
    assert cli.invoke(app, [*command, "0" * 64]).exit_code == 2
    assert not restored.exists()
    reconcile = cli.invoke(app, [*command, digest])
    assert reconcile.exit_code == 0, reconcile.output
    assert json.loads(reconcile.stdout)["admission_available"] is False
    assert cli.invoke(app, [*command, digest]).exit_code == 2
    assert (restored / "manifest.json").read_bytes() == (backup / "manifest.json").read_bytes()


def test_backup_interruption_preserves_competing_source_and_leaves_no_packet(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, directory, output, package = running(tmp_path)
    competed: list[Path] = []

    def competing(store: LocalEventStore, filename: str) -> Path:
        path = store.location[0] / filename
        path.write_bytes(b"existing owner data")
        competed.append(path)
        raise FileExistsError(path)

    monkeypatch.setattr(LocalEventStore, "backup", competing)
    with pytest.raises(FileExistsError):
        backup_run(root, directory, package.run_id, output / "interrupted")
    assert competed[0].read_bytes() == b"existing owner data"
    assert not list(output.iterdir())
