from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from alveo.orchestration.schedules import DailySchedule, ScheduleError, preview_occurrences


def schedule(time: str, **fields: object) -> DailySchedule:
    return DailySchedule.model_validate(
        {
            "id": "monthly-summary",
            "time_zone": "America/New_York",
            "local_time": time,
            "start_date": date(2026, 1, 1),
            "catch_up_minutes": 1_440,
            **fields,
        }
    )


def test_spring_gap_is_skipped_and_fall_overlap_uses_earlier_instant() -> None:
    gap = preview_occurrences(
        schedule("02:30"), date(2026, 3, 7), datetime(2026, 3, 8, 12, tzinfo=UTC)
    )
    (missing,) = gap.occurrences
    assert missing.disposition == "nonexistent-local-time"
    assert missing.scheduled_at is None

    entry = schedule("01:30")
    overlap = preview_occurrences(entry, date(2026, 10, 31), datetime(2026, 11, 1, 7, tzinfo=UTC))
    (earlier,) = overlap.occurrences
    assert earlier.scheduled_at == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert earlier.disposition == "due"
    assert (
        preview_occurrences(entry, overlap.cursor, datetime(2026, 11, 1, 8, tzinfo=UTC)).occurrences
        == ()
    )


def test_quiet_hours_cross_midnight_and_pause_keeps_occurrences_inactive() -> None:
    until = datetime(2026, 4, 10, 10, tzinfo=UTC)
    cursor = date(2026, 4, 9)
    quiet = schedule("05:30", quiet_hours={"start": "22:00", "end": "06:00"})
    assert preview_occurrences(quiet, cursor, until).occurrences[0].disposition == "quiet-hours"
    paused = schedule("05:30", paused=True)
    assert preview_occurrences(paused, cursor, until).occurrences[0].disposition == "paused"


def test_catch_up_bounds_history_and_leaves_future_occurrence_pending() -> None:
    entry = schedule("22:30", catch_up_minutes=120)
    preview = preview_occurrences(entry, None, datetime(2026, 8, 1, 12, tzinfo=UTC))
    assert preview.prior_missed_days > 0
    assert len(preview.occurrences) == 30
    assert preview.cursor == date(2026, 7, 31)
    assert all(occurrence.disposition == "missed" for occurrence in preview.occurrences)


def test_schedule_edit_preserves_logical_occurrence_key() -> None:
    instant = datetime(2026, 8, 2, 18, tzinfo=UTC)
    cursor = date(2026, 8, 1)
    earlier = preview_occurrences(schedule("09:00"), cursor, instant)
    edited = preview_occurrences(schedule("11:00", time_zone="Europe/Moscow"), cursor, instant)
    assert earlier.occurrences[0].id == edited.occurrences[0].id
    assert earlier.occurrences[0].scheduled_at != edited.occurrences[0].scheduled_at


def test_schedule_rejects_bad_time_zones_times_and_naive_clocks() -> None:
    with pytest.raises(ValidationError):
        schedule("00:00", time_zone="Unknown/Test")
    with pytest.raises(ValidationError):
        schedule("24:00")
    with pytest.raises(ScheduleError, match="timezone-aware"):
        preview_occurrences(schedule("00:00"), None, datetime(2026, 1, 1))


def test_durable_dispatch_budget_survives_restart_and_settles_only_after_cleanup(tmp_path):
    from test_leases_and_cancel import (
        COORDINATOR,
        LIMITS,
        NOW,
        OTHER_WORKER,
        PACKAGE,
        ROSTER,
        WORKER,
        _lease,
        _ready,
    )

    from alveo.orchestration.budget import (
        BudgetError,
        BudgetLimits,
        BudgetUsage,
        DispatchBounds,
        UsageAmount,
    )
    from alveo.orchestration.scheduler import CleanupEvidence, DurableScheduler, TaskPhase
    from alveo.storage import LocalEventStore, supports_fixed_wal

    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    limits = LIMITS.model_copy(update={"dispatch_budget": BudgetLimits(max_tokens=10, max_steps=2)})

    def reopen():
        return DurableScheduler(
            LocalEventStore(tmp_path), COORDINATOR, ROSTER, limits, allow_legacy_admission=True
        )

    scheduler = reopen()
    first = PACKAGE.model_copy(update={"dispatch_bounds": DispatchBounds(token_bound=8)})
    second = first.model_copy(update={"package_id": "second", "resources": (), "budget_units": 1})
    _ready(scheduler, first)
    _ready(scheduler, second)
    token = _lease(scheduler, first)
    other = _lease(scheduler, second, worker=OTHER_WORKER)
    scheduler.record_start(
        token, authenticated=WORKER, now=NOW, live_admission_digest=first.admission_digest
    )
    scheduler.request_cancel(first.package_id, now=NOW)
    with pytest.raises(BudgetError, match="tokens"):
        reopen().record_start(
            other,
            authenticated=OTHER_WORKER,
            now=NOW,
            live_admission_digest=second.admission_digest,
        )
    assert reopen().inspect(second.package_id).phase == TaskPhase.LEASED
    assert reopen().budget_accounting().active_reservations == 1
    receipt = CleanupEvidence(termination_ref="stopped", reconciliation_ref="checked")
    usage = BudgetUsage(tokens=UsageAmount(kind="measured", amount=2))
    scheduler.confirm_cleanup(token, evidence=receipt, usage=usage, now=NOW)
    reopen().confirm_cleanup(token, evidence=receipt, usage=usage, now=NOW)
    reopened = reopen()
    reopened.record_start(
        other, authenticated=OTHER_WORKER, now=NOW, live_admission_digest=second.admission_digest
    )
    accounting = reopened.budget_accounting()
    assert (
        accounting.steps == 2
        and accounting.tokens.measured == 2
        and accounting.tokens.charged == 10
    )
    assert accounting.cost_micros.unknown == 1
    # Estimated usage remains distinguishable and cannot refund an unmeasured token ceiling.
    reopened.request_cancel(second.package_id, now=NOW)
    estimated = BudgetUsage(tokens=UsageAmount(kind="estimated", amount=1))
    reopened.confirm_cleanup(other, evidence=receipt, usage=estimated, now=NOW)
    settled = reopen().budget_accounting()
    assert settled.tokens.estimated == 1 and settled.tokens.charged == 10
    from alveo.orchestration.scheduler import SchedulerError

    with pytest.raises(SchedulerError, match="settlement"):
        reopened.confirm_cleanup(other, evidence=receipt, usage=usage, now=NOW)
    assert reopen().budget_accounting() == settled


def test_parallel_starts_cannot_overspend_one_last_step(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from test_leases_and_cancel import (
        COORDINATOR,
        LIMITS,
        NOW,
        OTHER_WORKER,
        PACKAGE,
        ROSTER,
        _lease,
        _ready,
    )

    from alveo.orchestration.budget import BudgetError, BudgetLimits
    from alveo.orchestration.scheduler import DurableScheduler
    from alveo.storage import LocalEventStore, supports_fixed_wal

    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    limits = LIMITS.model_copy(update={"dispatch_budget": BudgetLimits(max_steps=1)})

    def reopen():
        return DurableScheduler(
            LocalEventStore(tmp_path), COORDINATOR, ROSTER, limits, allow_legacy_admission=True
        )

    scheduler = reopen()
    other = PACKAGE.model_copy(update={"package_id": "other", "resources": (), "budget_units": 1})
    _ready(scheduler, PACKAGE)
    _ready(scheduler, other)
    leases = [_lease(scheduler, PACKAGE), _lease(scheduler, other, worker=OTHER_WORKER)]

    def start(token):
        try:
            reopen().record_start(
                token,
                authenticated=token.worker,
                now=NOW,
                live_admission_digest=PACKAGE.admission_digest,
            )
        except BudgetError as exc:
            assert exc.constraint == "steps"
            return False
        return True

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(start, leases)) == [False, True]
    assert reopen().budget_accounting().steps == 1


def test_legacy_package_digest_stays_stable_and_bounds_are_reviewed():
    import hashlib
    import json

    from test_leases_and_cancel import PACKAGE

    from alveo.orchestration.budget import DispatchBounds
    from alveo.orchestration.scheduler import WorkPackage

    legacy = PACKAGE.model_dump(mode="json", exclude={"dispatch_bounds"})
    legacy_digest = hashlib.sha256(
        json.dumps(legacy, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert WorkPackage.model_validate_json(json.dumps(legacy)).digest == legacy_digest
    guarded = PACKAGE.model_copy(update={"dispatch_bounds": DispatchBounds(cost_micros_bound=100)})
    assert guarded.digest != legacy_digest
