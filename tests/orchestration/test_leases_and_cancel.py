from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.orchestration.scheduler import (
    CleanupEvidence,
    DurableScheduler,
    LeaseToken,
    SchedulerError,
    SchedulerLimits,
    TaskPhase,
    WorkPackage,
    project_task,
)
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal
from alveo.storage import LocalEventStore, ProjectScope, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")

NOW = datetime(2026, 12, 11, tzinfo=UTC)
SCOPE = ProjectScope(tenant_id="tenant", project_id="project")
COORDINATOR = Principal(actor_id="coordinator", tenant_id="tenant", project_id="project")
WORKER = replace(COORDINATOR, actor_id="worker")
OTHER_WORKER = replace(COORDINATOR, actor_id="other-worker")
REVIEWER = replace(COORDINATOR, actor_id="reviewer")
ROSTER = AuthorityRoster(
    tenant_id="tenant",
    project_id="project",
    assignments=(
        AuthorityAssignment(COORDINATOR, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
        AuthorityAssignment(WORKER, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
        AuthorityAssignment(OTHER_WORKER, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
        AuthorityAssignment(REVIEWER, AuthorityRole.REVIEWER, IdentityKind.HUMAN),
    ),
)
LIMITS = SchedulerLimits(
    max_leases=2,
    max_reserved_units=3,
    heartbeat_seconds=10,
    max_lease_seconds=60,
    max_generations=3,
)
PACKAGE = WorkPackage(
    scope=SCOPE,
    package_id="package-1",
    run_id="run-1",
    input_digest="a" * 64,
    admission_digest="b" * 64,
    resources=("schema",),
    budget_units=2,
)


def _scheduler(tmp_path: Path) -> DurableScheduler:
    return DurableScheduler(
        LocalEventStore(tmp_path), COORDINATOR, ROSTER, LIMITS, allow_legacy_admission=True
    )


def _ready(
    scheduler: DurableScheduler,
    package: WorkPackage = PACKAGE,
    now: datetime = NOW,
) -> None:
    scheduler.plan(package, now=now)
    scheduler.admit(
        package.package_id,
        reviewed_digest=package.digest,
        live_admission_digest=package.admission_digest,
        now=now,
    )


def _lease(
    scheduler: DurableScheduler,
    package: WorkPackage = PACKAGE,
    now: datetime = NOW,
    *,
    worker: Principal = WORKER,
) -> LeaseToken:
    task = scheduler.inspect(package.package_id)
    assert task is not None
    return scheduler.acquire(
        package.package_id,
        worker,
        expected_revision=task.revision,
        live_admission_digest=package.admission_digest,
        deadline=now + timedelta(seconds=50),
        now=now,
    )


def test_admission_is_exact_and_immutable_across_restart(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    planned = scheduler.plan(PACKAGE, now=NOW)
    assert planned.phase == TaskPhase.PLANNED
    with pytest.raises(SchedulerError, match="immutable"):
        scheduler.plan(PACKAGE.model_copy(update={"input_digest": "c" * 64}), now=NOW)
    for reviewed, live in ((("d" * 64), PACKAGE.admission_digest), (PACKAGE.digest, "e" * 64)):
        with pytest.raises(SchedulerError, match="reviewed|admission"):
            scheduler.admit(
                PACKAGE.package_id,
                reviewed_digest=reviewed,
                live_admission_digest=live,
                now=NOW,
            )
    scheduler.admit(
        PACKAGE.package_id,
        reviewed_digest=PACKAGE.digest,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )

    projected = project_task(LocalEventStore(tmp_path, create=False), SCOPE, PACKAGE.package_id)
    assert projected is not None
    assert projected.package == PACKAGE
    assert projected.to_dict()["phase"] == "ready"
    assert (
        project_task(
            LocalEventStore(tmp_path, create=False),
            replace(SCOPE, tenant_id="other"),
            PACKAGE.package_id,
        )
        is None
    )


def test_dependency_must_be_accepted_before_admission(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    dependent = PACKAGE.model_copy(update={"dependency_ids": ("missing",)})
    scheduler.plan(dependent, now=NOW)

    with pytest.raises(SchedulerError, match="dependency"):
        scheduler.admit(
            dependent.package_id,
            reviewed_digest=dependent.digest,
            live_admission_digest=dependent.admission_digest,
            now=NOW,
        )


def test_acquisition_checks_revision_live_refs_role_and_deadline(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    _ready(scheduler)
    state = scheduler.inspect(PACKAGE.package_id)
    assert state is not None
    for actor, revision, digest, deadline in (
        (WORKER, state.revision - 1, PACKAGE.admission_digest, NOW + timedelta(seconds=50)),
        (WORKER, state.revision, "c" * 64, NOW + timedelta(seconds=50)),
        (REVIEWER, state.revision, PACKAGE.admission_digest, NOW + timedelta(seconds=50)),
        (WORKER, state.revision, PACKAGE.admission_digest, NOW),
        (WORKER, state.revision, PACKAGE.admission_digest, NOW + timedelta(seconds=61)),
    ):
        with pytest.raises(SchedulerError):
            scheduler.acquire(
                PACKAGE.package_id,
                actor,
                expected_revision=revision,
                live_admission_digest=digest,
                deadline=deadline,
                now=NOW,
            )
    assert scheduler.inspect(PACKAGE.package_id) == state


def test_capacity_and_exclusive_resources_hold_until_safe_release(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    overlap = PACKAGE.model_copy(update={"package_id": "overlap"})
    budget = PACKAGE.model_copy(update={"package_id": "budget", "resources": ("database",)})
    for package in (PACKAGE, overlap, budget):
        _ready(scheduler, package)
    _lease(scheduler)
    with pytest.raises(SchedulerError, match="capacity|resource"):
        _lease(scheduler, overlap, worker=OTHER_WORKER)
    with pytest.raises(SchedulerError, match="capacity|resource"):
        _lease(scheduler, budget, worker=OTHER_WORKER)
    scheduler.request_cancel(PACKAGE.package_id, now=NOW)
    assert _lease(scheduler, overlap).generation == 1


def test_acquisition_preserves_fifo_for_eligible_ready_work(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    second = PACKAGE.model_copy(update={"package_id": "second", "resources": ("other",)})
    _ready(scheduler)
    _ready(scheduler, second)
    with pytest.raises(SchedulerError, match="earlier"):
        _lease(scheduler, second)
    assert _lease(scheduler).generation == 1


def test_concurrent_acquisition_cannot_allocate_one_resource_twice(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    another = PACKAGE.model_copy(update={"package_id": "another", "budget_units": 1})
    _ready(scheduler)
    _ready(scheduler, another)

    def try_lease(package: WorkPackage) -> bool:
        try:
            _lease(scheduler, package, worker=WORKER if package == PACKAGE else OTHER_WORKER)
        except SchedulerError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(try_lease, [PACKAGE, another])) == 1


def test_expired_running_work_stays_fenced_until_confirmed_cleanup(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    overlap = PACKAGE.model_copy(update={"package_id": "overlap"})
    _ready(scheduler)
    _ready(scheduler, overlap)
    token = _lease(scheduler)
    with pytest.raises(SchedulerError, match="admission"):
        scheduler.record_start(token, authenticated=WORKER, live_admission_digest="c" * 64, now=NOW)
    scheduler.record_start(
        token,
        authenticated=WORKER,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    with pytest.raises(SchedulerError, match="identity"):
        scheduler.heartbeat(token, authenticated=OTHER_WORKER, now=NOW)
    expired_at = NOW + timedelta(seconds=11)

    reopened = _scheduler(tmp_path)
    state = reopened.expire(PACKAGE.package_id, now=expired_at)
    assert state.phase == TaskPhase.BLOCKED
    assert state.holds_resources
    with pytest.raises(SchedulerError):
        _lease(reopened, overlap, expired_at, worker=OTHER_WORKER)
    with pytest.raises(SchedulerError):
        reopened.submit_result(
            token,
            authenticated=WORKER,
            result_digest="d" * 64,
            evidence_ref="result",
            now=expired_at,
        )

    confirmed = reopened.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="terminated", reconciliation_ref="clear"),
        now=expired_at,
    )
    assert not confirmed.holds_resources
    reopened.admit(
        PACKAGE.package_id,
        reviewed_digest=PACKAGE.digest,
        live_admission_digest=PACKAGE.admission_digest,
        now=expired_at,
    )
    successor = _lease(reopened, overlap, expired_at)
    assert successor.generation == 1
    reopened.request_cancel(overlap.package_id, now=expired_at)
    replacement = _lease(reopened, PACKAGE, expired_at)
    assert replacement.generation == 2
    with pytest.raises(SchedulerError, match="generation"):
        reopened.record_start(
            token,
            authenticated=WORKER,
            live_admission_digest=PACKAGE.admission_digest,
            now=expired_at,
        )


def test_expired_unstarted_lease_releases_without_cleanup_and_fences_old_token(
    tmp_path: Path,
) -> None:
    scheduler = _scheduler(tmp_path)
    _ready(scheduler)
    previous = _lease(scheduler)
    later = NOW + timedelta(seconds=51)
    state = scheduler.expire(PACKAGE.package_id, now=later)
    assert state.phase == TaskPhase.READY
    assert not state.holds_resources

    replacement = _lease(scheduler, now=later)
    assert replacement.generation == previous.generation + 1
    with pytest.raises(SchedulerError, match="generation"):
        scheduler.record_start(
            previous,
            authenticated=WORKER,
            live_admission_digest=PACKAGE.admission_digest,
            now=later,
        )


def test_heartbeat_cannot_extend_the_hard_deadline_or_move_clock_backwards(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    _ready(scheduler)
    token = _lease(scheduler)
    scheduler.record_start(
        token,
        authenticated=WORKER,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    for offset in (9, 18, 27, 36, 45):
        scheduler.heartbeat(token, authenticated=WORKER, now=NOW + timedelta(seconds=offset))
    with pytest.raises(SchedulerError, match="clock"):
        scheduler.heartbeat(token, authenticated=WORKER, now=NOW + timedelta(seconds=44))
    with pytest.raises(SchedulerError, match="deadline"):
        scheduler.heartbeat(token, authenticated=WORKER, now=NOW + timedelta(seconds=50))


def test_running_cancellation_waits_for_cleanup_and_reconciliation(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    _ready(scheduler)
    token = _lease(scheduler)
    scheduler.record_start(
        token,
        authenticated=WORKER,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    pending = scheduler.request_cancel(PACKAGE.package_id, now=NOW)
    assert pending.phase == TaskPhase.BLOCKED
    assert pending.cancel_requested
    assert pending.holds_resources

    reopened = _scheduler(tmp_path)
    finished = reopened.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="settled"),
        now=NOW,
    )
    assert finished.phase == TaskPhase.CANCELLED
    assert not finished.holds_resources


def test_review_requires_distinct_role_exact_result_and_confirmed_cleanup(tmp_path: Path) -> None:
    scheduler = _scheduler(tmp_path)
    _ready(scheduler)
    token = _lease(scheduler)
    scheduler.record_start(
        token,
        authenticated=WORKER,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    digest = "d" * 64
    state = scheduler.submit_result(
        token,
        authenticated=WORKER,
        result_digest=digest,
        evidence_ref="outcome",
        now=NOW,
    )
    assert state.phase == TaskPhase.REVIEW
    assert state.holds_resources
    with pytest.raises(SchedulerError):
        scheduler.accept(
            PACKAGE.package_id,
            reviewer=REVIEWER,
            result_digest=digest,
            review_ref="review",
            live_admission_digest=PACKAGE.admission_digest,
            now=NOW,
        )
    scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="settled"),
        now=NOW,
    )
    for reviewer, result in ((WORKER, digest), (REVIEWER, "f" * 64)):
        with pytest.raises(SchedulerError):
            scheduler.accept(
                PACKAGE.package_id,
                reviewer=reviewer,
                result_digest=result,
                review_ref="review",
                live_admission_digest=PACKAGE.admission_digest,
                now=NOW,
            )
    accepted = scheduler.accept(
        PACKAGE.package_id,
        reviewer=REVIEWER,
        result_digest=digest,
        review_ref="review",
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    assert accepted.phase == TaskPhase.ACCEPTED
    assert accepted.review_ref == "review"

    dependent = PACKAGE.model_copy(
        update={"package_id": "dependent", "dependency_ids": (PACKAGE.package_id,)}
    )
    _ready(scheduler, dependent)
    assert _lease(scheduler, dependent).generation == 1


def test_reported_failure_needs_cleanup_before_terminal_state_and_budgeted_retry(
    tmp_path: Path,
) -> None:
    store = LocalEventStore(tmp_path)
    scheduler = DurableScheduler(
        store,
        COORDINATOR,
        ROSTER,
        LIMITS.model_copy(update={"max_generations": 1}),
        allow_legacy_admission=True,
    )
    _ready(scheduler)
    token = _lease(scheduler)
    scheduler.record_start(
        token,
        authenticated=WORKER,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    failed = scheduler.report_failure(token, authenticated=WORKER, evidence_ref="failure", now=NOW)
    assert failed.phase == TaskPhase.BLOCKED
    assert failed.holds_resources

    terminal = scheduler.confirm_cleanup(
        token,
        evidence=CleanupEvidence(termination_ref="stopped", reconciliation_ref="settled"),
        now=NOW,
    )
    assert terminal.phase == TaskPhase.FAILED
    assert not terminal.holds_resources
    with pytest.raises(SchedulerError, match="exhausted"):
        scheduler.admit(
            PACKAGE.package_id,
            reviewed_digest=PACKAGE.digest,
            live_admission_digest=PACKAGE.admission_digest,
            now=NOW,
        )


def test_reopening_with_wider_limits_cannot_expand_committed_capacity(tmp_path: Path) -> None:
    _ready(_scheduler(tmp_path))
    changed = DurableScheduler(
        LocalEventStore(tmp_path),
        COORDINATOR,
        ROSTER,
        LIMITS.model_copy(update={"max_reserved_units": 4}),
    )
    with pytest.raises(SchedulerError, match="differ"):
        _lease(changed)


def test_reopening_cannot_replace_the_committed_coordinator_identity(tmp_path: Path) -> None:
    _ready(_scheduler(tmp_path))
    changed = DurableScheduler(
        LocalEventStore(tmp_path),
        WORKER,
        replace(
            ROSTER,
            assignments=(
                AuthorityAssignment(WORKER, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
                AuthorityAssignment(COORDINATOR, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),
            ),
        ),
        LIMITS,
    )
    with pytest.raises(SchedulerError, match="coordinator"):
        changed.request_cancel(PACKAGE.package_id, now=NOW)

    projected = project_task(LocalEventStore(tmp_path, create=False), SCOPE, PACKAGE.package_id)
    assert projected is not None
    assert projected.phase == TaskPhase.READY


def test_budget_blocked_ready_head_does_not_starve_eligible_independent_work(
    tmp_path: Path,
) -> None:
    from alveo.orchestration.budget import BudgetError, BudgetLimits, DispatchBounds

    limits = LIMITS.model_copy(update={"dispatch_budget": BudgetLimits(max_tokens=10)})
    scheduler = DurableScheduler(
        LocalEventStore(tmp_path), COORDINATOR, ROSTER, limits, allow_legacy_admission=True
    )
    too_large = PACKAGE.model_copy(update={"dispatch_bounds": DispatchBounds(token_bound=11)})
    eligible = PACKAGE.model_copy(
        update={
            "package_id": "eligible",
            "resources": ("other-schema",),
            "dispatch_bounds": DispatchBounds(token_bound=2),
        }
    )
    _ready(scheduler, too_large)
    _ready(scheduler, eligible)

    with pytest.raises(BudgetError, match="tokens"):
        _lease(scheduler, too_large)
    too_large_state = scheduler.inspect(too_large.package_id)
    assert too_large_state is not None
    assert too_large_state.phase is TaskPhase.READY
    acquired = _lease(scheduler, eligible, worker=OTHER_WORKER)
    scheduler.record_start(
        acquired,
        authenticated=OTHER_WORKER,
        now=NOW,
        live_admission_digest=eligible.admission_digest,
    )
    assert scheduler.budget_accounting().tokens.charged == 2


def test_coordinator_checkpoints_verified_stale_head_without_blocking_independent_lease(tmp_path):
    scheduler = _scheduler(tmp_path)
    later = PACKAGE.model_copy(update={"package_id": "later", "resources": (), "budget_units": 1})
    _ready(scheduler, PACKAGE)
    _ready(scheduler, later)
    ready = scheduler.inspect(PACKAGE.package_id)
    assert ready is not None
    changed = "e" * 64
    with pytest.raises(SchedulerError, match="admission"):
        scheduler.acquire(
            PACKAGE.package_id,
            WORKER,
            expected_revision=ready.revision,
            live_admission_digest=changed,
            deadline=NOW + timedelta(seconds=50),
            now=NOW,
        )
    assert scheduler.inspect(PACKAGE.package_id) == ready
    with pytest.raises(SchedulerError, match="earlier"):
        _lease(scheduler, later)
    args = dict(
        authenticated=COORDINATOR,
        expected_revision=ready.revision,
        reviewed_digest=PACKAGE.digest,
        observed_digest=changed,
        evidence_ref="recheck-1",
        now=NOW,
    )
    for invalid in (
        {"authenticated": WORKER},
        {"observed_digest": PACKAGE.admission_digest},
        {"reviewed_digest": "0" * 64},
        {"expected_revision": ready.revision - 1},
    ):
        with pytest.raises(SchedulerError):
            scheduler.checkpoint_stale_ready(PACKAGE.package_id, **(args | invalid))
    assert scheduler.inspect(PACKAGE.package_id) == ready
    blocked = scheduler.checkpoint_stale_ready(PACKAGE.package_id, **args)
    assert blocked.phase is TaskPhase.BLOCKED and blocked.reason == "stale-admission"
    assert blocked.stale_admission_digest == changed and blocked.evidence_ref == "recheck-1"
    assert not blocked.holds_resources and blocked.generation == 0
    reopened = _scheduler(tmp_path)
    assert reopened.checkpoint_stale_ready(PACKAGE.package_id, **args) == blocked
    with pytest.raises(SchedulerError):
        reopened.checkpoint_stale_ready(
            PACKAGE.package_id, **(args | {"evidence_ref": "different"})
        )
    assert _lease(reopened, later).package_id == later.package_id
    with pytest.raises(SchedulerError, match="admission"):
        reopened.admit(
            PACKAGE.package_id,
            reviewed_digest=PACKAGE.digest,
            live_admission_digest=changed,
            now=NOW,
        )
    restored = reopened.admit(
        PACKAGE.package_id,
        reviewed_digest=PACKAGE.digest,
        live_admission_digest=PACKAGE.admission_digest,
        now=NOW,
    )
    assert restored.phase is TaskPhase.READY and restored.stale_admission_digest is None
