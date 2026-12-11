from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from alveo.orchestration.schedule_journal import (
    ScheduleConflict,
    ScheduleJournal,
    ScheduleJournalError,
    TickOutput,
)
from alveo.orchestration.schedules import DailySchedule
from alveo.storage import EventInput, LocalEventStore, ProjectScope, supports_fixed_wal

pytestmark = pytest.mark.skipif(
    not supports_fixed_wal(), reason="Requires SQLite with the concurrent WAL fix"
)
SCOPE = ProjectScope(tenant_id="local", project_id="fixture")
START = datetime(2026, 9, 1, 8, tzinfo=UTC)
AT = START + timedelta(hours=1)
ACTOR = "owner"


def settings(**overrides: object) -> DailySchedule:
    return DailySchedule.model_validate(
        {
            "id": "report",
            "time_zone": "UTC",
            "local_time": "09:00",
            "start_date": date(2026, 9, 1),
            "catch_up_minutes": 60,
        }
        | overrides
    )


@pytest.fixture
def store(tmp_path: Path) -> LocalEventStore:
    return LocalEventStore(tmp_path)


def registered(store: LocalEventStore, **overrides: object) -> ScheduleJournal:
    journal = ScheduleJournal(store, SCOPE)
    journal.register(
        settings(**overrides), now=START, actor_id=ACTOR, request_id="setup", target="USD"
    )
    return journal


def test_preview_is_read_only_and_tick_atomically_records_report_and_cursor(
    store: LocalEventStore,
) -> None:
    journal = registered(store)
    before = store.head_sequence(SCOPE)
    plan = journal.preview_tick("report", as_of=AT)
    assert store.head_sequence(SCOPE) == before
    assert plan.expected_sequence == before
    occurrence = plan.occurrences[0]
    assert occurrence.disposition == "due"
    output = TickOutput(report={"period": "2026-08", "net_minor": 800})
    first = journal.commit_tick(
        plan, actor_id=ACTOR, request_id="tick", outputs={occurrence.id: output}
    )

    reopened = ScheduleJournal(store, SCOPE)
    state = reopened.inspect("report")
    assert state is not None
    assert state.cursor == date(2026, 9, 1)
    assert state.target == "USD"
    assert first.state == state
    assert first.occurrences[0].output == output
    assert first.sequence == before + 1
    assert store.head_sequence(SCOPE) == before + 1
    assert reopened.preview_tick("report", as_of=AT).occurrences == ()


def test_same_request_restores_report_without_new_effects_and_rejects_conflicts(
    store: LocalEventStore,
) -> None:
    journal = registered(store)
    plan = journal.preview_tick("report", as_of=AT)
    key = plan.occurrences[0].id
    outputs = {key: TickOutput(reference="artifact:monthly/2026-08")}
    first = journal.commit_tick(plan, actor_id=ACTOR, request_id="tick", outputs=outputs)
    reopened = ScheduleJournal(store, SCOPE)

    assert reopened.read_tick("report", actor_id=ACTOR, request_id="tick", as_of=AT) == first
    assert reopened.commit_tick(plan, actor_id=ACTOR, request_id="tick", outputs=outputs) == first
    assert store.head_sequence(SCOPE) == first.sequence
    with pytest.raises(ScheduleConflict):
        reopened.read_tick(
            "report", actor_id=ACTOR, request_id="tick", as_of=AT + timedelta(seconds=1)
        )
    with pytest.raises(ScheduleConflict):
        reopened.commit_tick(
            plan, actor_id=ACTOR, request_id="tick", outputs={key: TickOutput(reference="other")}
        )
    with pytest.raises(ScheduleConflict):
        reopened.read_tick("report", actor_id="different-owner", request_id="tick")


def test_pause_resume_retires_elapsed_dates_without_queuing_retroactive_report(
    store: LocalEventStore,
) -> None:
    journal = registered(store, catch_up_minutes=2000)
    paused = journal.pause(
        "report", expected_revision=1, now=START, actor_id=ACTOR, request_id="pause"
    )
    resumed = journal.resume(
        "report",
        expected_revision=paused.revision,
        now=START + timedelta(days=1, minutes=59),
        actor_id=ACTOR,
        request_id="resume",
    )
    assert resumed.cursor == date(2026, 9, 1)
    assert resumed.schedule.paused is False
    later = journal.preview_tick("report", as_of=AT + timedelta(days=1))
    assert [(item.local_date, item.disposition) for item in later.occurrences] == [
        (date(2026, 9, 2), "due")
    ]
    rows = store.read_events(SCOPE)
    assert [row.kind for row in rows] == [
        "schedule.registered",
        "schedule.paused",
        "schedule.resumed",
    ]
    assert rows[-1].correlation_id == rows[0].correlation_id
    assert rows[-1].causation_id == rows[-2].event_id
    assert '"disposition":"paused"' in rows[-1].payload_json


def test_control_retry_returns_original_revision_even_if_server_clock_advanced(
    store: LocalEventStore,
) -> None:
    journal = registered(store)
    original = journal.pause(
        "report", expected_revision=1, now=START, actor_id=ACTOR, request_id="once"
    )
    later = journal.pause("report", expected_revision=1, now=AT, actor_id=ACTOR, request_id="once")
    assert later == original
    assert store.head_sequence(SCOPE) == 2


def test_register_revalidates_settings_before_writing_a_definition(store: LocalEventStore) -> None:
    journal = ScheduleJournal(store, SCOPE)
    invalid = settings().model_copy(update={"time_zone": "Invalid/Zone"})
    with pytest.raises(ScheduleJournalError, match="definition"):
        journal.register(invalid, now=START, actor_id=ACTOR, request_id="incorrect")
    assert store.head_sequence(SCOPE) == 0


def test_paused_tick_records_skips_and_never_takes_an_output(store: LocalEventStore) -> None:
    journal = registered(store, paused=True)
    plan = journal.preview_tick("report", as_of=AT)
    assert plan.occurrences[0].disposition == "paused"
    with pytest.raises(ScheduleJournalError, match="due occurrence"):
        journal.commit_tick(
            plan,
            actor_id=ACTOR,
            request_id="paused-tick",
            outputs={plan.occurrences[0].id: TickOutput(reference="unexpected")},
        )
    receipt = journal.commit_tick(plan, actor_id=ACTOR, request_id="paused-tick", outputs={})
    assert receipt.occurrences[0].output is None
    assert receipt.state.cursor == date(2026, 9, 1)


def test_edits_preserve_consumed_dates_and_refuse_stale_revisions(store: LocalEventStore) -> None:
    journal = registered(store)
    plan = journal.preview_tick("report", as_of=AT)
    receipt = journal.commit_tick(
        plan,
        actor_id=ACTOR,
        request_id="tick",
        outputs={plan.occurrences[0].id: TickOutput(reference="done")},
    )

    replacement = settings(time_zone="Europe/Moscow", local_time="12:30")
    with pytest.raises(ScheduleConflict, match="revision"):
        journal.edit(replacement, expected_revision=1, now=AT, actor_id=ACTOR, request_id="old")
    new_config = journal.edit(
        replacement,
        expected_revision=receipt.state.revision,
        now=AT,
        actor_id=ACTOR,
        request_id="new-config",
    )
    assert new_config.cursor == date(2026, 9, 1)
    assert new_config.target == "USD"
    assert journal.preview_tick("report", as_of=AT + timedelta(minutes=31)).occurrences == ()


def test_clock_backwards_or_unrelated_writes_block_stale_report_preview(
    store: LocalEventStore,
) -> None:
    journal = registered(store)
    with pytest.raises(ScheduleConflict, match="backward"):
        journal.preview_tick("report", as_of=START - timedelta(seconds=1))
    with pytest.raises(ScheduleJournalError, match="timezone-aware"):
        journal.preview_tick("report", as_of=AT.replace(tzinfo=None))
    plan = journal.preview_tick("report", as_of=AT.astimezone(timezone(timedelta(hours=3))))
    assert plan.as_of == AT and plan.as_of.tzinfo is UTC
    store.append(
        SCOPE,
        EventInput(
            event_id="finance-change",
            actor_id=ACTOR,
            kind="finance.example",
            correlation_id="finance",
            payload={},
        ),
    )
    with pytest.raises(ScheduleConflict, match="sequence"):
        journal.commit_tick(
            plan,
            actor_id=ACTOR,
            request_id="stale",
            outputs={plan.occurrences[0].id: TickOutput(reference="stale-source")},
        )
    assert journal.inspect("report") == plan.state


def test_concurrent_ticks_claim_one_occurrence_once(store: LocalEventStore) -> None:
    journal = registered(store)
    plan = journal.preview_tick("report", as_of=AT)
    output = {plan.occurrences[0].id: TickOutput(report={"net_minor": 4})}

    def commit(request_id: str) -> bool:
        try:
            journal.commit_tick(plan, actor_id=ACTOR, request_id=request_id, outputs=output)
        except ScheduleConflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(commit, ("claim-one", "claim-two"))) == [False, True]
    assert store.head_sequence(SCOPE) == 2


def test_concurrent_replays_of_same_request_return_one_receipt(store: LocalEventStore) -> None:
    journal = registered(store)
    plan = journal.preview_tick("report", as_of=AT)
    outputs = {plan.occurrences[0].id: TickOutput(reference="artifact:report")}

    def commit(request_id: str):
        return journal.commit_tick(plan, actor_id=ACTOR, request_id=request_id, outputs=outputs)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, retry = pool.map(commit, ("claim", "claim"))
    assert first == retry
    assert store.head_sequence(SCOPE) == 2


def test_same_scope_in_a_different_store_cannot_commit_the_preview(
    store: LocalEventStore, tmp_path: Path
) -> None:
    journal = registered(store)
    plan = journal.preview_tick("report", as_of=AT)
    other_path = tmp_path / "other"
    other_path.mkdir(mode=0o700)
    other_store = LocalEventStore(other_path)
    other_journal = registered(other_store)
    with pytest.raises(ScheduleConflict, match="storage scope"):
        other_journal.commit_tick(
            plan,
            actor_id=ACTOR,
            request_id="other",
            outputs={plan.occurrences[0].id: TickOutput(reference="artifact:report")},
        )
    assert other_store.head_sequence(SCOPE) == 1


def test_rejects_foreign_or_tampered_plans_and_missing_outputs(store: LocalEventStore) -> None:
    journal = registered(store)
    plan = journal.preview_tick("report", as_of=AT)

    def commit(candidate, **outputs):
        return journal.commit_tick(candidate, actor_id=ACTOR, request_id="tick", outputs=outputs)

    with pytest.raises(ScheduleJournalError, match="due occurrence"):
        commit(plan)
    with pytest.raises(ScheduleConflict, match="preview"):
        commit(replace(plan, occurrences=()))
    with pytest.raises(ScheduleConflict, match="scope"):
        commit(replace(plan, scope=ProjectScope(tenant_id="local", project_id="other")))
    assert store.head_sequence(SCOPE) == 1


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"reference": "x", "report": {}},
        {"report": {"data": "x" * 32769}},
        {"report": {"amount": float("nan")}},
    ],
)
def test_tick_outputs_are_exclusive_and_bounded(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TickOutput.model_validate(values)
