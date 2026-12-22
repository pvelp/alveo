import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from test_package_staleness import FEATURE, NOW, _checkout, _request, _scheduler
from typer.testing import CliRunner

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration import recovery
from alveo.orchestration.budget import DispatchBounds
from alveo.orchestration.effects import (
    DispatchBinding,
    EffectJournal,
    ReceiverEvidence,
    ReceiverOutcome,
)
from alveo.orchestration.recovery import RecoveryError, backup_run, restore_run
from alveo.orchestration.runs import _digest, cancel_run, enqueue_run, plan_work_package
from alveo.orchestration.scheduler import CleanupEvidence
from alveo.security.approvals import ApprovalLedger, EffectAuthority, EffectIntent
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Resource,
)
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


def _restore_ready(tmp_path: Path, *, steps: int = 1):
    root = tmp_path / "project"
    directory = _checkout(root)
    request = _request("accounts").model_copy(
        update={"dispatch_bounds": DispatchBounds(steps=steps)}
    )
    package = plan_work_package(root, FEATURE, "T001", directory, request)
    enqueue_run(root, FEATURE, "T001", directory, package.run_id)
    scheduler, _, _, _, _ = _scheduler(directory, package.scope)
    scheduler.plan(package, now=NOW)
    scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=NOW,
    )
    return _restore_checkpoint(root, directory, tmp_path, package)


def _restore_checkpoint(root, directory, output, package):
    backup, restored = output / "backup", output / "restored"
    manifest = backup_run(root, directory, package.run_id, backup)
    restore_run(root, backup, restored, reviewed_digest=manifest.digest)
    scheduler, coordinator, worker, _, _ = _scheduler(directory, package.scope)
    resource = Resource(
        tenant_id=package.scope.tenant_id,
        project_id=package.scope.project_id,
        object_id=package.package_id,
        version=manifest.digest,
        audience="internal",
    )
    action = Action(capability="recovery", operation="resume")
    rules = (PolicyRule("resume", PolicyScope(coordinator, resource, action), Disposition.ALLOW),)
    policy = PolicyContext(
        revision="current",
        platform=rules,
        user_org=rules,
        project=rules,
        role=rules,
        skills_powers=rules,
        task=rules,
    )
    return dict(
        root=root,
        restored=restored,
        scheduler=scheduler,
        worker=worker,
        package_id=package.package_id,
        reviewed_digest=manifest.digest,
        policy=policy,
        expected_head=manifest.checkpoint.head_sequence,
        now=NOW,
        deadline=NOW + timedelta(seconds=10),
    )


def test_restart_reattaches_only_to_authoritative_journal_and_fences_second_owner(tmp_path: Path):
    args = _restore_ready(tmp_path)
    scheduler = args["scheduler"]
    lease = recovery.resume_run(**args)
    assert lease.generation == 1
    assert scheduler.inspect(lease.package_id).phase == "leased"
    with pytest.raises(ValueError):
        recovery.resume_run(**args)
    assert scheduler._store.head_sequence(lease.scope) == args["expected_head"] + 1
    assert scheduler._store.read_events(lease.scope)[-1].causation_id == args["reviewed_digest"]
    with pytest.raises(StorageError):
        LocalEventStore(args["restored"], create=False)
    state = scheduler.record_start(
        lease,
        authenticated=args["worker"],
        now=NOW,
        live_admission_digest=scheduler.inspect(lease.package_id).package.admission_digest,
    )
    assert state.phase == "running"
    assert scheduler.budget_accounting().active_reservations == 1


@pytest.mark.parametrize(
    "block",
    ("grant", "worker", "policy", "journal", "packet", "head", "cancel", "budget", "history"),
)
def test_resume_denials_preserve_ready_task(tmp_path: Path, block: str):
    args = _restore_ready(tmp_path, steps=5 if block == "budget" else 1)
    scheduler = args["scheduler"]
    store = scheduler._store
    package = scheduler.inspect(args["package_id"]).package
    if block == "grant":
        args["policy"] = replace(args["policy"], user_org=())
    elif block == "worker":
        args["worker"] = scheduler._coordinator
    elif block == "policy":
        (args["root"] / "controls/policy.json").write_text("changed")
    elif block == "journal":
        (tmp_path / "other").mkdir(mode=0o700)
        args["scheduler"] = _scheduler(tmp_path / "other", package.scope)[0]
    elif block == "packet":
        (args["restored"] / "snapshot.sqlite3").write_bytes(b"corrupt")
    elif block == "head":
        args["expected_head"] += 1
    elif block == "cancel":
        cancel_run(args["root"], store.location[0], package.run_id)
        args["expected_head"] += 1
    elif block == "history":
        with closing(sqlite3.connect(store._database)) as connection, connection:
            connection.execute("UPDATE execution_event SET actor_id='other' WHERE sequence=1")
    head = store.head_sequence(package.scope)
    with pytest.raises(ValueError):
        recovery.resume_run(**args)
    assert store.head_sequence(package.scope) == head
    assert scheduler.inspect(package.package_id).phase == "ready"


def test_recovery_rechecks_head_after_concurrent_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    args = _restore_ready(tmp_path)
    scheduler = args["scheduler"]
    store = scheduler._store
    append = store.append

    def race(scope, event, **options):
        monkeypatch.setattr(store, "append", append)
        append(
            scope,
            EventInput(
                event_id="concurrent",
                actor_id="owner",
                kind="owner.changed",
                correlation_id="changes",
                payload={},
            ),
        )
        return append(scope, event, **options)

    monkeypatch.setattr(store, "append", race)
    with pytest.raises(RecoveryError, match="head"):
        recovery.resume_run(**args)
    assert scheduler.inspect(args["package_id"]).phase == "ready"


def _pending_reservation(tmp_path: Path):
    root, directory, output, first = running(tmp_path)
    second = plan_work_package(root, FEATURE, "T002", directory, _request("settings"))
    enqueue_run(root, FEATURE, "T002", directory, second.run_id)
    scheduler, coordinator, worker, _, roster = _scheduler(directory, first.scope)
    scheduler.plan(second, now=NOW)
    scheduler.admit(
        second.package_id,
        reviewed_digest=second.digest,
        live_admission_digest=second.admission_digest,
        now=NOW,
    )
    args = _restore_checkpoint(root, directory, output, second)
    token = scheduler.inspect(first.package_id).lease
    binding = DispatchBinding(lease=token, admission_digest=first.admission_digest)
    resource = Resource(
        tenant_id=first.scope.tenant_id,
        project_id=first.scope.project_id,
        object_id="accounts",
        version="v1",
        audience="internal",
    )
    action = Action(capability="contracts", operation="update")
    intent = EffectIntent(
        scope=PolicyScope(worker, resource, action),
        effect_key="test-update",
        target_account="workspace",
        payload_digest="d" * 64,
        preview_digest="e" * 64,
        context_revision=binding.context_revision,
        policy_revision="fixture",
    )
    approver = replace(worker, actor_id="approver")
    rules = (
        PolicyRule("effect", intent.scope, Disposition.NEEDS_APPROVAL, required_gates=()),
        PolicyRule(
            "issue",
            PolicyScope(approver, resource, Action(capability="approval", operation="issue")),
            Disposition.ALLOW,
        ),
        PolicyRule(
            "revoke",
            PolicyScope(approver, resource, Action(capability="approval", operation="revoke")),
            Disposition.ALLOW,
        ),
        PolicyRule(
            "observe",
            PolicyScope(coordinator, resource, Action(capability="effect", operation="reconcile")),
            Disposition.ALLOW,
        ),
    )
    authority = EffectAuthority(
        roster=roster,
        resource=resource,
        action=action,
        policy=PolicyContext(
            revision="fixture",
            platform=rules,
            user_org=rules,
            project=rules,
            role=rules,
            skills_powers=rules,
            task=rules,
        ),
        target_account="workspace",
        context_revision=binding.context_revision,
    )
    store = scheduler._store
    grant = ApprovalLedger(store).issue(
        intent,
        presented=intent,
        issuer=approver,
        authority=authority,
        issued_at=NOW,
        expires_at=NOW + timedelta(seconds=10),
        nonce="a" * 32,
    )
    journal = EffectJournal(store)
    journal.stage(intent, binding, worker, grant, authority=authority, now=NOW)
    return args, first, second, scheduler, token, binding, journal, intent, grant, authority


@pytest.mark.parametrize("stale_revocation", [False, True])
def test_prepared_grant_cannot_survive_restore_as_new_authority(
    tmp_path: Path, stale_revocation: bool
):
    args, first, second, scheduler, token, _, journal, intent, grant, authority = (
        _pending_reservation(tmp_path)
    )
    store = scheduler._store
    scheduler.request_cancel(first.package_id, now=NOW)
    scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="no-claim"),
        now=NOW,
    )
    args["expected_head"] = store.head_sequence(first.scope)
    with pytest.raises(RecoveryError, match="reconciliation"):
        recovery.resume_run(**args)
    revoked = ApprovalLedger(store).revoke(grant, issuer=grant.issuer, authority=authority, now=NOW)
    args["expected_head"] = store.head_sequence(first.scope)
    if stale_revocation:
        payload = json.loads(revoked.payload_json)
        payload["revoked_at"] = (NOW - timedelta(seconds=1)).isoformat()
        with closing(sqlite3.connect(store._database)) as connection, connection:
            connection.execute(
                "UPDATE execution_event SET payload_json=? WHERE event_id=?",
                (json.dumps(payload), revoked.event_id),
            )
        with pytest.raises(RecoveryError, match="revocation"):
            recovery.resume_run(**args)
        assert scheduler.inspect(second.package_id).phase == "ready"
        return
    assert recovery.resume_run(**args).package_id == second.package_id
    assert journal.inspect(intent).claim is None


def test_restore_revalidates_sealed_claim_and_unknown_outcome(tmp_path: Path, monkeypatch):
    args, first, _, scheduler, _, binding, journal, intent, grant, authority = _pending_reservation(
        tmp_path
    )
    worker = args["worker"]
    claim = journal.claim(intent, binding, worker, grant, authority=authority, now=NOW)
    journal.mark_unknown(intent, claim.claim_id, worker, evidence_ref="interrupted", now=NOW)
    store = scheduler._store
    expected = {
        event.event_id: event.payload_json
        for event in store.read_events(first.scope)
        if event.kind in ("effect.dispatch-claimed", "effect.dispatch-unknown")
    }
    assert len(expected) == 2
    output = args["restored"].parent
    backup = output / "claimed"
    manifest = backup_run(args["root"], store.location[0], first.run_id, backup)
    assert manifest.checkpoint.effect_transitions_in_project == 2

    verified = {}
    verify = recovery.verify_effect_audit

    def observe(event):
        clock = verify(event)
        assert clock == NOW
        verified[event.event_id] = event.payload_json
        return clock

    monkeypatch.setattr(recovery, "verify_effect_audit", observe)
    restored = output / "restored-claimed"
    result = restore_run(args["root"], backup, restored, reviewed_digest=manifest.digest)
    assert verified == expected
    assert result.admission_available is False
    assert "receiver-reconciliation-required" in result.blockers
    assert store.head_sequence(first.scope) == manifest.checkpoint.head_sequence


def test_older_backup_reconciles_live_claim_receipt_and_residual_worker(tmp_path: Path):
    args, first, second, scheduler, token, binding, journal, intent, grant, authority = (
        _pending_reservation(tmp_path)
    )
    store, coordinator, worker = scheduler._store, scheduler._coordinator, args["worker"]
    claim = journal.claim(intent, binding, worker, grant, authority=authority, now=NOW)
    journal.mark_unknown(intent, claim.claim_id, worker, evidence_ref="interrupted", now=NOW)
    args["expected_head"] = store.head_sequence(first.scope)
    with pytest.raises(RecoveryError, match="reconciliation"):
        recovery.resume_run(**args)
    receipt = ReceiverEvidence(
        claim_id=claim.claim_id,
        effect_key=intent.effect_key,
        target_account=intent.target_account,
        payload_digest=intent.payload_digest,
        outcome=ReceiverOutcome.APPLIED,
        evidence_ref="receipt",
        evidence_digest="f" * 64,
        observed_version="v2",
    )
    observed_at = NOW + timedelta(seconds=1)
    journal.record_observation(intent, receipt, coordinator, authority=authority, now=observed_at)
    args["expected_head"] = store.head_sequence(first.scope)
    with pytest.raises(RecoveryError, match="clock"):
        recovery.resume_run(**args, lookup_receiver=lambda *_: receipt)
    args["now"] = observed_at
    with pytest.raises(ValueError, match="reserved|lease"):
        recovery.resume_run(**args, lookup_receiver=lambda *_: receipt)
    scheduler.submit_result(
        token, authenticated=worker, result_digest="b" * 64, evidence_ref="work", now=observed_at
    )
    scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="receipt"),
        now=observed_at,
    )
    args["expected_head"] = store.head_sequence(first.scope)
    with pytest.raises(RecoveryError, match="receiver"):
        recovery.resume_run(**args)
    with pytest.raises(RecoveryError, match="receiver"):
        recovery.resume_run(
            **args, lookup_receiver=lambda *_: receipt.model_copy(update={"observed_version": "v3"})
        )
    receipts = {(intent, claim.claim_id): receipt}
    resumed = recovery.resume_run(**args, lookup_receiver=lambda i, key: receipts.get((i, key)))
    assert resumed.package_id == second.package_id
    assert scheduler.budget_accounting().steps == 1
    assert journal.inspect(intent).observation == receipt
