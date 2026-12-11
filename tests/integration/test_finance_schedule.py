from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.finance.ledger import TransactionRequest
from alveo.finance.scheduling import FinanceSchedules, ReportSchedule
from alveo.finance.standalone import finance_target
from alveo.orchestration.schedules import DailySchedule, QuietHours
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="SQLite runtime needs WAL fix")


def test_finance_tick_records_only_due_reports_and_uses_previous_local_month(
    tmp_path: Path,
) -> None:
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "household", "kind": "standalone", "roots": ["."]}}
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    target = finance_target(tmp_path, directory)
    finance = target.open("record", create=True)
    finance.ledger.record(
        TransactionRequest(
            source_ref="receipt",
            date=date(2026, 2, 28),
            currency="USD",
            amount_minor=400,
            account="cash",
            direction="expense",
        ),
        "receipt-1",
    )
    daily = DailySchedule(
        id="monthly-report",
        start_date=date(2026, 3, 8),
        time_zone="America/New_York",
        local_time="02:30",
        catch_up_minutes=60,
    )
    service = FinanceSchedules(target)
    initial = service.configure(
        ReportSchedule(schedule=daily, currency="USD"),
        expected_revision=0,
        request_id="first",
        now=datetime(2026, 3, 7, 18, tzinfo=UTC),
    )
    skipped = service.tick(daily.id, request_id="gap", as_of=datetime(2026, 3, 8, 8, tzinfo=UTC))
    assert initial.revision == 1
    assert skipped.occurrences[0].occurrence.disposition == "nonexistent-local-time"
    assert skipped.occurrences[0].output is None

    updated = DailySchedule.model_validate(
        daily.model_dump() | {"time_zone": "UTC", "local_time": "00:30"}
    )
    revision = service.configure(
        ReportSchedule(schedule=updated, currency="USD"),
        expected_revision=skipped.state.revision,
        request_id="edit",
        now=datetime(2026, 3, 8, 9, tzinfo=UTC),
    )
    assert revision.cursor == date(2026, 3, 8)
    now = datetime(2026, 3, 9, 1, tzinfo=UTC)
    receipt = service.tick(daily.id, request_id="report", as_of=now)
    output = receipt.occurrences[0].output
    assert output is not None
    assert output.report == {
        "period": "2026-02",
        "currency": "USD",
        "actual": {"income_minor": 0, "expense_minor": 400, "net_minor": -400, "count": 1},
        "forecast": None,
        "transfer_count": 0,
    }
    reopened = FinanceSchedules(finance_target(tmp_path, directory))
    assert reopened.tick(daily.id, request_id="report", as_of=now) == receipt
    assert reopened.tick(daily.id, request_id="another-tick", as_of=now).occurrences == ()
    assert reopened.receipt(daily.id, receipt.event_id) == receipt


def test_foreground_preserves_durable_quiet_hours_pause_and_retimed_days(tmp_path: Path) -> None:
    from alveo.finance.scheduling import ForegroundLimits

    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "household", "kind": "standalone", "roots": ["."]}}
    )
    setup = compile_plan(manifest, tmp_path)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    service = FinanceSchedules(finance_target(tmp_path, directory))
    limits = ForegroundLimits(max_polls=1)
    daily = DailySchedule(
        id="monthly-report",
        start_date=date(2026, 3, 1),
        time_zone="UTC",
        local_time="00:00",
        quiet_hours=QuietHours(start="23:00", end="01:00"),
    )
    service.configure(
        ReportSchedule(schedule=daily, currency="USD"),
        expected_revision=0,
        request_id="set",
        now=datetime(2026, 2, 28, 12, tzinfo=UTC),
    )
    quiet = service.run_foreground(
        daily.id, limits, now=lambda: datetime(2026, 3, 1, 0, 1, tzinfo=UTC)
    ).receipts[0]
    assert quiet.occurrences[0].occurrence.disposition == "quiet-hours"
    assert quiet.occurrences[0].output is None

    service.set_paused(
        daily.id,
        paused=True,
        expected_revision=quiet.state.revision,
        request_id="pause",
        now=datetime(2026, 3, 1, 2, tzinfo=UTC),
    )
    paused = service.run_foreground(
        daily.id, limits, now=lambda: datetime(2026, 3, 2, 0, 1, tzinfo=UTC)
    ).receipts[0]
    assert paused.occurrences[0].occurrence.disposition == "paused"
    assert paused.occurrences[0].output is None
    resumed = service.set_paused(
        daily.id,
        paused=False,
        expected_revision=paused.state.revision,
        request_id="resume",
        now=datetime(2026, 3, 2, 2, tzinfo=UTC),
    )
    replacement = daily.model_copy(update={"time_zone": "America/New_York", "local_time": "02:00"})
    service.configure(
        ReportSchedule(schedule=replacement, currency="USD"),
        expected_revision=resumed.revision,
        request_id="edit",
        now=datetime(2026, 3, 2, 8, tzinfo=UTC),
    )
    now = datetime(2026, 3, 3, 7, 1, tzinfo=UTC)
    due = service.run_foreground(daily.id, limits, now=lambda: now).receipts[0]
    assert due.occurrences[0].output.report["period"] == "2026-02"
    assert len({receipt.occurrences[0].occurrence.id for receipt in (quiet, paused, due)}) == 3
    assert service.run_foreground(daily.id, limits, now=lambda: now).receipts == ()


def test_foreground_runner_reports_real_status_and_deduplicates_after_restart(
    tmp_path: Path,
) -> None:
    from threading import Event

    from alveo.finance.scheduling import ForegroundLimits
    from alveo.orchestration.schedule_journal import ScheduleConflict

    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "household", "kind": "standalone", "roots": ["."]}}
    )
    setup = compile_plan(manifest, tmp_path)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    target = finance_target(tmp_path, directory)
    service = FinanceSchedules(target)
    schedule = DailySchedule(
        id="daily", time_zone="UTC", local_time="00:00", start_date=date(2026, 3, 1)
    )
    service.configure(
        ReportSchedule(schedule=schedule, currency="USD"),
        expected_revision=0,
        request_id="set",
        now=datetime(2026, 2, 28, 23, tzinfo=UTC),
    )
    instant = datetime(2026, 3, 1, 0, 1, tzinfo=UTC)
    limits = ForegroundLimits(max_polls=4, max_seconds=5, poll_seconds=1)
    stop = Event()

    def clock() -> datetime:
        assert service.status("daily") == "active"
        with pytest.raises(ScheduleConflict, match="active"):
            service.run_foreground("daily", limits, now=lambda: instant)
        return instant

    result = service.run_foreground(
        "daily", limits, stop=stop, now=clock, on_receipt=lambda receipt: stop.set()
    )
    assert result.reason == "stopped"
    assert result.polls == 1
    assert len(result.receipts) == 1
    assert result.receipts[0].occurrences[0].output.report["period"] == "2026-02"
    assert service.status("daily") == "inactive"

    reopened = FinanceSchedules(finance_target(tmp_path, directory))
    repeated = reopened.run_foreground(
        "daily",
        ForegroundLimits(max_polls=1, max_seconds=5, poll_seconds=1),
        now=lambda: instant,
    )
    assert repeated.reason == "poll-limit"
    assert repeated.receipts == ()
    assert reopened.inspect("daily").revision == result.receipts[0].state.revision


def test_foreground_recovers_when_pause_wins_before_tick_preview(tmp_path: Path) -> None:
    from alveo.finance.scheduling import ForegroundLimits
    from alveo.orchestration.schedule_journal import ScheduleConflict

    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "household", "kind": "standalone", "roots": ["."]}}
    )
    setup = compile_plan(manifest, tmp_path)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    target = finance_target(tmp_path, directory)
    service = FinanceSchedules(target)
    operator = FinanceSchedules(target)
    schedule = DailySchedule(
        id="daily", time_zone="UTC", local_time="00:00", start_date=date(2026, 3, 1)
    )
    initial = service.configure(
        ReportSchedule(schedule=schedule, currency="USD"),
        expected_revision=0,
        request_id="set",
        now=datetime(2026, 2, 28, 23, tzinfo=UTC),
    )
    sampled = datetime(2026, 3, 1, 0, 1, tzinfo=UTC)
    times = iter((sampled, datetime(2026, 3, 2, 0, 1, tzinfo=UTC)))

    def clock() -> datetime:
        instant = next(times)
        if instant == sampled:
            operator.set_paused(
                schedule.id,
                paused=True,
                expected_revision=initial.revision,
                request_id="pause",
                now=datetime(2026, 3, 1, 0, 2, tzinfo=UTC),
            )
        return instant

    result = service.run_foreground(
        schedule.id, ForegroundLimits(max_polls=2, poll_seconds=1), now=clock
    )
    assert result.reason == "poll-limit"
    assert (result.polls, result.conflicts) == (2, 1)
    (receipt,) = result.receipts
    (occurrence,) = receipt.occurrences
    assert occurrence.occurrence.disposition == "paused"
    assert occurrence.output is None
    with pytest.raises(ScheduleConflict, match="clock moved backward"):
        service.tick(schedule.id, request_id="manual", as_of=sampled)


def test_solo_foreground_cli_handles_sigterm_and_releases_status_lock(tmp_path: Path) -> None:
    import json
    import signal
    import subprocess
    import sys
    from time import monotonic, sleep

    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "household", "kind": "standalone", "roots": ["."]}}
    )
    setup = compile_plan(manifest, tmp_path)
    apply_plan(setup, str(setup.to_dict()["digest"]))
    directory = tmp_path / "ledger"
    directory.mkdir(mode=0o700)
    service = FinanceSchedules(finance_target(tmp_path, directory))
    service.configure(
        ReportSchedule(
            schedule=DailySchedule(
                id="daily", time_zone="UTC", local_time="00:00", start_date=date(2099, 1, 1)
            ),
            currency="USD",
        ),
        expected_revision=0,
        request_id="set",
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "alveo",
            "solo",
            "schedule",
            "run",
            "daily",
            "--root",
            str(tmp_path),
            "--store",
            str(directory),
            "--poll-seconds",
            "60",
            "--max-seconds",
            "30",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        until = monotonic() + 5
        while service.status("daily") != "active":
            assert process.poll() is None
            assert monotonic() < until, "foreground service did not acquire its lock"
            sleep(0.02)
        process.send_signal(signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=5)
        assert process.returncode == 0, (stdout, stderr)
        summary = json.loads(stdout.splitlines()[-1])
        assert summary["foreground"]["reason"] == "stopped"
        assert summary["scheduler_service"] == "inactive"
        assert service.status("daily") == "inactive"
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=5)


def test_packaged_finance_power_declares_only_local_reporting() -> None:
    from alveo.finance.scheduling import load_finance_power
    from alveo.registry import resolve_power_graph

    power = load_finance_power()
    assert power.identity.key == ("alveo", "local-finance-reports", "1.0.0")
    assert power.trust == "review-required"
    assert power.resources.max_parallel_agents == 1
    assert power.components == ()
    resolution = resolve_power_graph(
        power.identity,
        (power,),
        available_capabilities={"finance"},
    )
    assert {
        (item.capability, item.operation, item.scope) for item in resolution.requested_permissions
    } == {
        ("finance", "report", "project"),
        ("finance", "reconcile", "project"),
        ("finance", "schedule", "project"),
    }
