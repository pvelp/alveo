import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.ownership import apply_detach, compile_detach
from alveo.bootstrap.project import apply_plan, compile_plan, registered_manifest
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.orchestration.budget import BudgetLimits, DispatchBounds
from alveo.orchestration.packages import PackageRequest
from alveo.orchestration.runs import cancel_run, enqueue_run, plan_run, plan_work_package
from alveo.orchestration.scheduler import (
    CleanupEvidence,
    DurableScheduler,
    SchedulerLimits,
)
from alveo.providers.specs.task_updates import (
    TaskHandoffError,
    inspect_speckit_task_completion,
    publish_speckit_task_completion,
)
from alveo.security.approvals import EffectAuthority
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import (
    Action,
    Disposition,
    GateDeclaration,
    GateKind,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Principal,
)
from alveo.security.verification import (
    AcceptanceProfile,
    AcceptanceProof,
    ArtifactPin,
    CheckProfile,
    VerificationTarget,
    verify_acceptance,
)
from alveo.storage import EventInput, LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
FEATURE = "delivery/custom feature"
NOW = datetime(2026, 12, 11, tzinfo=UTC)
RESULT = "a" * 64


@pytest.fixture
def work(tmp_path: Path):
    root = tmp_path.resolve() / "work"
    directory = root / FEATURE
    directory.mkdir(parents=True)
    canon = root / ".specify/memory/constitution.md"
    canon.parent.mkdir(parents=True)
    canon.write_text("# Rules\n")
    (directory / "spec.md").write_text("# Requirements\n")
    (directory / "plan.md").write_text("# Plan\n")
    fixture = Path(__file__).parents[1] / "fixtures/specs/task_markdown/custom.md"
    preimage = b"\xef\xbb\xbf" + fixture.read_bytes().replace(b"\n", b"\r\n")
    tasks = directory / "tasks.md"
    tasks.write_bytes(preimage)
    for name in ("policy.lock", "skills.lock", "criteria.md", "contract.md"):
        (root / name).write_text(name)
    config = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "task-handoff", "kind": "software", "roots": ["."]},
        }
    )
    plan = compile_plan(config, root)
    assert apply_plan(plan, str(plan.to_dict()["digest"]))
    state = tmp_path.resolve() / "state"
    state.mkdir(mode=0o700)
    planned = plan_run(root, FEATURE, "T001", state)
    scope = planned.project.scope
    coordinator = Principal(actor_id="lead", tenant_id=scope.tenant_id, project_id=scope.project_id)
    worker = replace(coordinator, actor_id="worker")
    reviewer = replace(coordinator, actor_id="reviewer")
    roster = AuthorityRoster(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        assignments=(
            AuthorityAssignment(coordinator, AuthorityRole.COORDINATOR, IdentityKind.HUMAN),
            AuthorityAssignment(worker, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            AuthorityAssignment(reviewer, AuthorityRole.REVIEWER, IdentityKind.HUMAN),
        ),
    )
    limits = SchedulerLimits(
        max_leases=1,
        max_reserved_units=1,
        max_lease_seconds=60,
        heartbeat_seconds=30,
        dispatch_budget=BudgetLimits(max_steps=4),
    )
    scheduler = DurableScheduler(LocalEventStore(state), coordinator, roster, limits)
    return root, state, tasks, preimage, scheduler, coordinator, worker, reviewer


def accepted(work, task_id: str, *, review: bool = True, verified: bool = False):
    root, state, _, before, scheduler, coordinator, worker, reviewer = work
    plan = plan_run(root, FEATURE, task_id, state)
    enqueue_run(root, FEATURE, task_id, state, plan.digest)
    package = plan_work_package(
        root,
        FEATURE,
        task_id,
        state,
        PackageRequest(
            policy_lock="policy.lock",
            skill_lock="skills.lock",
            contracts=("contract.md",),
            criteria=("criteria.md",),
            resources=(),
            budget_units=1,
            timeout_seconds=60,
            dispatch_bounds=DispatchBounds(time_ms_bound=10),
        ),
    )
    scheduler.plan(package, now=NOW)
    proof = None
    if review:
        ready = scheduler.admit(
            package.package_id,
            reviewed_digest=package.digest,
            live_admission_digest=package.admission_digest,
            now=NOW,
        )
        token = scheduler.acquire(
            package.package_id,
            worker,
            expected_revision=ready.revision,
            live_admission_digest=package.admission_digest,
            deadline=NOW + timedelta(seconds=50),
            now=NOW,
        )
        scheduler.record_start(
            token, authenticated=worker, live_admission_digest=package.admission_digest, now=NOW
        )
        result = RESULT
        if verified:
            data = b"Independent local verification.\n"
            (root / "integrated-result.md").write_bytes(data)
            (root / "verified-check.md").write_bytes(data)
            result = hashlib.sha256(data).hexdigest()
        scheduler.submit_result(
            token,
            authenticated=worker,
            result_digest=result,
            evidence_ref="checked-fixture",
            now=NOW,
        )
        pending = scheduler.confirm_cleanup(
            token,
            evidence=CleanupEvidence(termination_ref="terminated", reconciliation_ref="checked"),
            now=NOW,
        )
        if verified:
            release = replace(coordinator, actor_id="release")
            scheduler._roster = replace(
                scheduler._roster,
                assignments=(
                    *scheduler._roster.assignments,
                    AuthorityAssignment(release, AuthorityRole.RELEASE, IdentityKind.SERVICE),
                ),
            )
            profile = AcceptanceProfile(
                target=VerificationTarget(
                    package_id=package.package_id,
                    package_sha256=package.digest,
                    task_revision=pending.revision,
                    admission_sha256=package.admission_digest,
                    result=ArtifactPin(path="integrated-result.md", sha256=result),
                ),
                checks=(
                    CheckProfile(id="independent", method="review"),
                    CheckProfile(
                        id="observed",
                        method="sha256",
                        artifact=ArtifactPin(path="verified-check.md", sha256=result),
                    ),
                ),
            )
            intent = profile.intent(release, package.scope, policy_revision="verification-one")
            rules = (
                PolicyRule(
                    "accept",
                    intent.scope,
                    Disposition.NEEDS_APPROVAL,
                    (
                        GateDeclaration("independent", GateKind.INDEPENDENT_REVIEW),
                        GateDeclaration("observed", GateKind.HARD_SECURITY_CONTROL),
                    ),
                ),
                PolicyRule(
                    "review",
                    PolicyScope(
                        reviewer,
                        intent.scope.resource,
                        Action(capability="verification", operation="review"),
                    ),
                    Disposition.ALLOW,
                ),
            )
            authority = EffectAuthority(
                roster=scheduler._roster,
                policy=PolicyContext(
                    revision="verification-one",
                    platform=rules,
                    user_org=rules,
                    project=rules,
                    role=rules,
                    skills_powers=rules,
                    task=rules,
                ),
                resource=intent.scope.resource,
                action=intent.scope.action,
                target_account=intent.target_account,
                context_revision=intent.context_revision,
                execution_role=AuthorityRole.RELEASE,
            )
            receipt = verify_acceptance(
                scheduler,
                reviewer,
                profile,
                intent=intent,
                authority=authority,
                review_outcome="pass",
                now=NOW,
            )
            proof = AcceptanceProof(
                event_id=receipt.event_id, profile=profile, intent=intent, authority=authority
            )
        scheduler.accept(
            package.package_id,
            reviewer=reviewer,
            result_digest=result,
            review_ref=proof.event_id if proof else "independent-check",
            live_admission_digest=package.admission_digest,
            now=NOW,
            verification=proof,
        )
    request = dict(
        root=root,
        authenticated=coordinator,
        run_id=plan.digest,
        package_id=package.package_id,
        expected_sha256=hashlib.sha256(before).hexdigest(),
    )
    return (request, proof) if verified else request


def test_handoff_preserves_every_original_byte_except_the_reviewed_checkbox(work) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    result = publish_speckit_task_completion(scheduler, **request)
    assert result.status == "awaiting-owner-application"
    assert result.task_id == "T001" and result.review_ref == "independent-check"
    after = result.apply_to(before)
    assert after == before.replace(b"- [ ] T001 [P] [US3]", b"- [x] T001 [P] [US3]")
    assert tasks.read_bytes() == before
    assert publish_speckit_task_completion(scheduler, **request) == result
    inspected = inspect_speckit_task_completion(root, state, result.handoff_id)
    assert inspected["state"] == "ready"
    assert inspected["handoff"]["preimage_sha256"] == request["expected_sha256"]
    cli = CliRunner().invoke(
        app,
        [
            "tasks",
            "inspect",
            result.handoff_id,
            "--store",
            str(state),
            "--root",
            str(root),
            "--json",
        ],
    )
    assert cli.exit_code == 0, cli.output
    assert json.loads(cli.stdout) == inspected
    tasks.write_bytes(after)
    assert inspect_speckit_task_completion(root, state, result.handoff_id)["state"] == "postimage"


def test_reattachment_isolates_handoff_refs_and_reuses_the_same_preimage(work) -> None:
    root, state, tasks, before, scheduler, *_ = work
    old = publish_speckit_task_completion(scheduler, **accepted(work, "T001"))
    manifest, _, old_registration = registered_manifest(root)
    detach = compile_detach(root)
    assert apply_detach(detach, str(detach.to_dict()["digest"]))
    attach = compile_plan(manifest, root)
    assert apply_plan(attach, str(attach.to_dict()["digest"]))
    assert registered_manifest(root)[2] == old_registration

    with pytest.raises(TaskHandoffError, match="not found"):
        inspect_speckit_task_completion(root, state, old.handoff_id)
    hidden = CliRunner().invoke(
        app,
        [
            "tasks",
            "inspect",
            old.handoff_id,
            "--store",
            str(state),
            "--root",
            str(root),
            "--json",
        ],
    )
    assert hidden.exit_code == 2, hidden.output
    assert old.review_ref not in hidden.output
    assert old.evidence_ref not in hidden.output
    assert old.package_id not in hidden.output

    current = publish_speckit_task_completion(scheduler, **accepted(work, "T001"))
    assert current.registration_instance != old.registration_instance
    assert current.handoff_id != old.handoff_id
    assert current.preimage_sha256 == old.preimage_sha256
    assert inspect_speckit_task_completion(root, state, current.handoff_id)["state"] == "ready"
    assert tasks.read_bytes() == before


def test_matching_legacy_handoff_remains_readable_and_deduplicates_same_instance(
    work, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    original_append = scheduler._store.append
    captured = []

    def interrupt(scope, event, *, expected_sequence=None):
        if event.kind == "spec-kit.task-handoff":
            captured.append(event)
            raise OSError("fixture stopped before publication")
        return original_append(scope, event, expected_sequence=expected_sequence)

    monkeypatch.setattr(scheduler._store, "append", interrupt)
    with pytest.raises(OSError, match="before publication"):
        publish_speckit_task_completion(scheduler, **request)
    monkeypatch.setattr(scheduler._store, "append", original_append)
    event = captured[0]
    original_key = json.dumps(
        [event.payload["path"], event.payload["preimage_sha256"]],
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode()
    legacy_id = "task-handoff-" + hashlib.sha256(original_key).hexdigest()
    store = LocalEventStore(state, create=False)
    saved = store.append(
        scheduler._scope,
        EventInput(
            event_id=legacy_id,
            actor_id=event.actor_id,
            kind=event.kind,
            correlation_id=event.correlation_id,
            causation_id=event.causation_id,
            payload={**event.payload, "handoff_id": legacy_id},
        ),
    )
    inspected = inspect_speckit_task_completion(root, state, legacy_id)
    assert inspected["state"] == "ready"
    assert publish_speckit_task_completion(scheduler, **request).handoff_id == legacy_id
    assert store.head_sequence(scheduler._scope) == saved.sequence
    assert tasks.read_bytes() == before


def test_conflicting_user_edit_preserves_source_and_blocks_publication(work) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    original = publish_speckit_task_completion(scheduler, **request)
    author_edit = before + b"\r\nOwner edit\r\n"
    tasks.write_bytes(author_edit)
    with pytest.raises(TaskHandoffError, match="preimage|changed|stale"):
        publish_speckit_task_completion(scheduler, **request)
    assert tasks.read_bytes() == author_edit
    assert inspect_speckit_task_completion(root, state, original.handoff_id)["state"] == "stale"
    with pytest.raises(TaskHandoffError, match="preimage"):
        original.apply_to(author_edit)


def test_concurrent_coordinator_handoffs_cannot_publish_competing_file_revisions(work) -> None:
    _, _, tasks, before, scheduler, *_ = work
    first, second = [accepted(work, task) for task in ("T001", "T002")]

    def publish(request):
        try:
            return publish_speckit_task_completion(scheduler, **request)
        except TaskHandoffError as exc:
            assert "competing" in str(exc)
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(publish, [first, second]))
    assert sum(result is not None for result in results) == 1
    assert tasks.read_bytes() == before


def test_missing_acceptance_and_wrong_actor_never_publish_handoff(work) -> None:
    _, _, tasks, before, scheduler, _, worker, _ = work
    request = accepted(work, "T001", review=False)
    for changed, error in (({}, "accepted evidence"), ({"authenticated": worker}, "coordinator")):
        with pytest.raises(TaskHandoffError, match=error):
            publish_speckit_task_completion(scheduler, **(request | changed))
    assert tasks.read_bytes() == before


def test_edits_in_the_publication_window_are_preserved_and_handoff_becomes_stale(
    work, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    original_append = LocalEventStore.append
    edited = before + b"\r\nAn owner edit during publication\r\n"

    def append(store, scope, event, **options):
        if event.kind == "spec-kit.task-handoff":
            tasks.write_bytes(edited)
        return original_append(store, scope, event, **options)

    monkeypatch.setattr(LocalEventStore, "append", append)
    result = publish_speckit_task_completion(scheduler, **request)
    assert inspect_speckit_task_completion(root, state, result.handoff_id)["state"] == "stale"
    assert tasks.read_bytes() == edited


def test_edit_during_readiness_revalidation_blocks_inspection_and_cli(work, monkeypatch) -> None:
    from alveo.providers.specs import task_updates

    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    handoff = publish_speckit_task_completion(scheduler, **request)
    original = task_updates._qualified_handoff
    edited = before + b"\r\nThe owner is editing during review\r\n"

    def qualify(*args):
        candidate = original(*args)
        tasks.write_bytes(edited)
        return candidate

    monkeypatch.setattr(task_updates, "_qualified_handoff", qualify)
    inspected = inspect_speckit_task_completion(root, state, handoff.handoff_id)
    assert inspected["state"] == "stale"
    assert tasks.read_bytes() == edited
    exposed = CliRunner().invoke(
        app,
        [
            "tasks",
            "inspect",
            handoff.handoff_id,
            "--store",
            str(state),
            "--root",
            str(root),
            "--json",
        ],
    )
    assert exposed.exit_code == 1, exposed.output
    assert json.loads(exposed.stdout) == inspected


@pytest.mark.parametrize("lock", ["contract.md", "policy.lock", "skills.lock", "criteria.md"])
def test_handoff_requires_live_package_evidence_at_publication_and_read(work, lock) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    handoff = publish_speckit_task_completion(scheduler, **request)
    (root / lock).write_text("revised")
    with pytest.raises(TaskHandoffError, match="package"):
        publish_speckit_task_completion(scheduler, **request)
    assert inspect_speckit_task_completion(root, state, handoff.handoff_id)["state"] == "stale"
    assert tasks.read_bytes() == before


@pytest.mark.parametrize(
    "old_state", ["unfrozen", "other-task", "other-feature", "no-review", "no-cleanup"]
)
def test_historical_package_evidence_requires_a_current_task_binding(
    work, old_state, monkeypatch
) -> None:
    from alveo.providers.specs import task_updates

    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    handoff = publish_speckit_task_completion(scheduler, **request)
    snapshot = task_updates._scheduler_snapshot
    package_id = request["package_id"]

    def historical_snapshot(*args):
        projected = snapshot(*args)
        accepted_task = projected.tasks[package_id]
        package = accepted_task.package
        frozen = package.frozen_inputs
        if old_state == "no-cleanup":
            updated = accepted_task.model_copy(update={"cleanup": None})
        elif old_state == "no-review":
            updated = accepted_task.model_copy(update={"review_ref": None})
        else:
            if old_state == "unfrozen":
                frozen = None
            elif old_state == "other-task":
                frozen = frozen.model_copy(update={"task_id": "T002"})
            else:
                frozen = frozen.model_copy(update={"feature": "another/feature"})
            updated = accepted_task.model_copy(
                update={"package": package.model_copy(update={"frozen_inputs": frozen})}
            )
        projected.tasks[package_id] = updated
        return projected

    monkeypatch.setattr(task_updates, "_scheduler_snapshot", historical_snapshot)
    with pytest.raises(TaskHandoffError, match="binding|evidence"):
        publish_speckit_task_completion(scheduler, **request)
    assert inspect_speckit_task_completion(root, state, handoff.handoff_id)["state"] == "stale"
    tasks.write_bytes(handoff.apply_to(before))
    assert inspect_speckit_task_completion(root, state, handoff.handoff_id)["state"] == "postimage"


def test_cancelled_run_invalidates_accepted_handoff(work) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request = accepted(work, "T001")
    handoff = publish_speckit_task_completion(scheduler, **request)
    cancel_run(root, state, handoff.run_id)
    with pytest.raises(TaskHandoffError, match="stale"):
        publish_speckit_task_completion(scheduler, **request)
    assert inspect_speckit_task_completion(root, state, handoff.handoff_id)["state"] == "stale"
    assert tasks.read_bytes() == before


def test_gated_task_handoff_rechecks_live_verification_before_ready_or_publication(work) -> None:
    root, state, tasks, before, scheduler, *_ = work
    request, proof = accepted(work, "T001", verified=True)
    with pytest.raises(TaskHandoffError, match="current verification"):
        publish_speckit_task_completion(scheduler, **request)
    handed = publish_speckit_task_completion(scheduler, **request, verification=proof)
    assert inspect_speckit_task_completion(root, state, handed.handoff_id)["state"] == "stale"
    assert (
        inspect_speckit_task_completion(
            root,
            state,
            handed.handoff_id,
            scheduler=scheduler,
            verification=proof,
        )["state"]
        == "ready"
    )
    (root / "verified-check.md").write_text("Edited after scheduler acceptance.")
    with pytest.raises(TaskHandoffError, match="changed after verification"):
        publish_speckit_task_completion(scheduler, **request, verification=proof)
    assert (
        inspect_speckit_task_completion(
            root,
            state,
            handed.handoff_id,
            scheduler=scheduler,
            verification=proof,
        )["state"]
        == "stale"
    )
    assert tasks.read_bytes() == before
