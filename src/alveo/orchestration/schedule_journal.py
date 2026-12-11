"""Durable, owner-local schedule revisions and compare-and-set tick receipts."""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BeforeValidator,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from alveo.config.loader import _validate_text
from alveo.config.models import ConfigModel, StableId, _check_version
from alveo.orchestration.schedules import DailySchedule, Occurrence, preview_occurrences
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StorageLocation,
    StoredEvent,
)

type _Operation = Literal["registered", "edited", "paused", "resumed", "ticked"]
type _ControlOperation = Literal["registered", "edited", "paused", "resumed"]
type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Label = Annotated[
    str, StringConstraints(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f\x7f]+$")
]
_SCHEDULE_ID = TypeAdapter(StableId)
_MAX_REPORT_BYTES = 32 * 1024
_MAX_RESULTS = 31


class ScheduleJournalError(ValueError):
    """A schedule operation could not be completed safely."""


class ScheduleConflict(ScheduleJournalError):
    """A schedule request or snapshot conflicts with the committed journal."""


class ScheduleState(ConfigModel):
    scope: ProjectScope
    schedule: DailySchedule
    target: _Label | None = None
    revision: Annotated[int, Field(ge=1)]
    cursor: date | None = None
    observed_at: AwareDatetime

    def to_dict(self) -> dict[str, JsonValue]:
        return self.model_dump(mode="json")


@dataclass(frozen=True, slots=True)
class TickPlan:
    scope: ProjectScope
    location: StorageLocation
    state: ScheduleState
    expected_sequence: int
    as_of: datetime
    occurrences: tuple[Occurrence, ...]
    cursor: date | None
    prior_missed_days: int


class TickOutput(ConfigModel):
    """A local evidence reference or one bounded deterministic report."""

    reference: _Label | None = None
    report: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def check_contents(self) -> Self:
        if (self.reference is None) == (self.report is None):
            raise ValueError("An occurrence output requires exactly one reference or report.")
        if self.reference is not None and not self.reference.strip():
            raise ValueError("An occurrence reference must not be blank.")
        if self.report is not None:
            try:
                encoded = _encode(self.report)
                _validate_text(self.report)
            except (TypeError, ValueError, RecursionError):
                raise ValueError("An occurrence report must contain finite UTF-8 JSON.") from None
            if len(encoded) > _MAX_REPORT_BYTES:
                raise ValueError("An occurrence report exceeds the 32 KiB limit.")
        return self


class TickResult(ConfigModel):
    occurrence: Occurrence
    output: TickOutput | None = None

    @model_validator(mode="after")
    def check_due_output(self) -> Self:
        if (self.occurrence.disposition == "due") != (self.output is not None):
            raise ValueError("Each due occurrence requires an output. Skips have none.")
        return self


@dataclass(frozen=True, slots=True)
class TickReceipt:
    event_id: str
    sequence: int
    expected_sequence: int
    state: ScheduleState
    occurrences: tuple[TickResult, ...]
    prior_missed_days: int

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "event_id": self.event_id,
            "sequence": self.sequence,
            "expected_sequence": self.expected_sequence,
            "state": self.state.to_dict(),
            "occurrences": [item.model_dump(mode="json") for item in self.occurrences],
            "prior_missed_days": self.prior_missed_days,
        }


class _Record(ConfigModel):
    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)] = 1
    operation: _Operation
    request_digest: _Digest
    expected_sequence: Annotated[int, Field(ge=0)]
    state: ScheduleState
    occurrences: Annotated[tuple[TickResult, ...], Field(max_length=_MAX_RESULTS)] = ()
    prior_missed_days: Annotated[int, Field(ge=0)] = 0


@dataclass(frozen=True, slots=True)
class _Snapshot:
    state: ScheduleState | None
    event_id: str | None
    sequence: int


def _encode(data: object) -> bytes:
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode()


def _digest(data: object) -> str:
    return hashlib.sha256(_encode(data)).hexdigest()


def _schedule_id(value: str) -> str:
    try:
        return _SCHEDULE_ID.validate_python(value, strict=True)
    except ValidationError:
        raise ScheduleJournalError("Invalid schedule ID.") from None


def _request_key(schedule_id: str, request_id: str) -> str:
    if (
        not isinstance(request_id, str)
        or not 1 <= len(request_id) <= 128
        or not request_id.isprintable()
        or request_id != request_id.strip()
    ):
        raise ScheduleJournalError("A printable schedule request ID is required.")
    return "schedule-event-" + _digest([schedule_id, request_id])


def _stream(schedule_id: str) -> str:
    return "schedule-v1-" + schedule_id


def _moment(now: datetime, previous: ScheduleState | None = None) -> datetime:
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ScheduleJournalError("Schedule operations require a timezone-aware clock.")
    try:
        instant = now.astimezone(UTC)
    except (ValueError, OverflowError):
        raise ScheduleJournalError("Schedule clock is outside the supported UTC range.") from None
    if previous is not None and instant < previous.observed_at:
        raise ScheduleConflict("The schedule clock moved backward.")
    return instant


def _decode(event: StoredEvent) -> _Record:
    try:
        record = _Record.model_validate_json(event.payload_json)
    except ValidationError:
        raise ScheduleJournalError("The schedule journal contains an invalid record.") from None
    if (
        event.kind != "schedule." + record.operation
        or event.correlation_id != _stream(record.state.schedule.id)
        or event.sequence != record.expected_sequence + 1
        or event.scope != record.state.scope
    ):
        raise ScheduleJournalError("The schedule journal contains an inconsistent record.")
    return record


def _receipt(event: StoredEvent, record: _Record) -> TickReceipt:
    return TickReceipt(
        event.event_id,
        event.sequence,
        record.expected_sequence,
        record.state,
        record.occurrences,
        record.prior_missed_days,
    )


class ScheduleJournal:
    """Schedule state for an already authorized scope in the owner-local event store."""

    def __init__(self, store: LocalEventStore, scope: ProjectScope) -> None:
        self._store = store
        self._scope = scope

    def _snapshot(self, schedule_id: str) -> _Snapshot:
        head = self._store.head_sequence(self._scope)
        state: ScheduleState | None = None
        previous_id: str | None = None
        cursor = 0
        while cursor < head:
            page = self._store.read_events(
                self._scope, after_sequence=cursor, correlation_id=_stream(schedule_id)
            )
            if not page:
                break
            for event in page:
                if event.sequence > head:
                    return _Snapshot(state, previous_id, head)
                record = _decode(event)
                current = record.state
                if event.causation_id != previous_id:
                    raise ScheduleJournalError("The schedule event chain is broken.")
                if state is None:
                    if current.revision != 1 or record.operation != "registered":
                        raise ScheduleJournalError(
                            "The schedule journal lacks its initial revision."
                        )
                elif (
                    record.operation == "registered"
                    or current.revision != state.revision + 1
                    or current.target != state.target
                    or current.observed_at < state.observed_at
                    or state.cursor is not None
                    and (current.cursor is None or current.cursor < state.cursor)
                ):
                    raise ScheduleJournalError(
                        "The schedule journal contains a conflicting revision."
                    )
                state, previous_id = current, event.event_id
            cursor = page[-1].sequence
        return _Snapshot(state, previous_id, head)

    def inspect(self, schedule_id: str) -> ScheduleState | None:
        return self._snapshot(_schedule_id(schedule_id)).state

    def _require_state(self, snapshot: _Snapshot) -> ScheduleState:
        if snapshot.state is None:
            raise ScheduleJournalError("The schedule is not registered.")
        return snapshot.state

    def _lookup(
        self,
        key: str,
        schedule_id: str,
        operation: _Operation,
        actor_id: str,
        *,
        request_digest: str | None = None,
    ) -> tuple[StoredEvent, _Record] | None:
        event = self._store.get_event(self._scope, key)
        if event is None:
            return None
        record = _decode(event)
        if (
            record.operation != operation
            or record.state.schedule.id != schedule_id
            or event.actor_id != actor_id
            or request_digest is not None
            and record.request_digest != request_digest
        ):
            raise ScheduleConflict(
                "The schedule request ID already identifies a different operation."
            )
        return event, record

    def _append(self, snapshot: _Snapshot, record: _Record, key: str, actor_id: str) -> StoredEvent:
        try:
            return self._store.append(
                self._scope,
                EventInput(
                    event_id=key,
                    actor_id=actor_id,
                    kind="schedule." + record.operation,
                    correlation_id=_stream(record.state.schedule.id),
                    causation_id=snapshot.event_id,
                    payload=record.model_dump(mode="json"),
                ),
                expected_sequence=snapshot.sequence,
            )
        except ConcurrentWrite:
            raise ScheduleConflict("The project journal sequence changed. Preview again.") from None
        except IdempotencyConflict:
            raise ScheduleConflict(
                "The schedule request ID already identifies another operation."
            ) from None

    def register(
        self,
        schedule: DailySchedule,
        *,
        now: datetime,
        actor_id: str,
        request_id: str,
        target: str | None = None,
    ) -> ScheduleState:
        return self._change(
            schedule.id,
            "registered",
            now=now,
            actor_id=actor_id,
            request_id=request_id,
            replacement=schedule,
            target=target,
        )

    def edit(
        self,
        schedule: DailySchedule,
        *,
        expected_revision: int,
        now: datetime,
        actor_id: str,
        request_id: str,
    ) -> ScheduleState:
        return self._change(
            schedule.id,
            "edited",
            expected_revision=expected_revision,
            now=now,
            actor_id=actor_id,
            request_id=request_id,
            replacement=schedule,
        )

    def pause(
        self,
        schedule_id: str,
        *,
        expected_revision: int,
        now: datetime,
        actor_id: str,
        request_id: str,
    ) -> ScheduleState:
        return self._change(
            schedule_id,
            "paused",
            expected_revision=expected_revision,
            now=now,
            actor_id=actor_id,
            request_id=request_id,
        )

    def resume(
        self,
        schedule_id: str,
        *,
        expected_revision: int,
        now: datetime,
        actor_id: str,
        request_id: str,
    ) -> ScheduleState:
        return self._change(
            schedule_id,
            "resumed",
            expected_revision=expected_revision,
            now=now,
            actor_id=actor_id,
            request_id=request_id,
        )

    def _change(
        self,
        schedule_id: str,
        operation: _ControlOperation,
        *,
        now: datetime,
        actor_id: str,
        request_id: str,
        expected_revision: int | None = None,
        replacement: DailySchedule | None = None,
        target: str | None = None,
    ) -> ScheduleState:
        schedule_id = _schedule_id(schedule_id)
        if replacement is not None:
            try:
                replacement = DailySchedule.model_validate_json(replacement.model_dump_json())
            except ValidationError:
                raise ScheduleJournalError("Invalid schedule definition.") from None
        key = _request_key(schedule_id, request_id)
        request_digest = _digest(
            [
                operation,
                expected_revision,
                target,
                replacement.model_dump(mode="json") if replacement is not None else None,
            ]
        )
        snapshot = self._snapshot(schedule_id)
        replay = self._lookup(key, schedule_id, operation, actor_id, request_digest=request_digest)
        if replay is not None:
            return replay[1].state

        as_of = _moment(now, snapshot.state)
        results: tuple[TickResult, ...] = ()
        missed = 0
        if operation == "registered":
            if snapshot.state is not None or replacement is None:
                raise ScheduleConflict("The schedule is already registered.")
            current = ScheduleState(
                scope=self._scope,
                schedule=replacement,
                target=target,
                revision=1,
                observed_at=as_of,
            )
        else:
            previous = self._require_state(snapshot)
            if type(expected_revision) is not int or expected_revision != previous.revision:
                raise ScheduleConflict("The schedule revision changed. Inspect it again.")
            updated_schedule = self._update_schedule(operation, previous.schedule, replacement)
            cursor = previous.cursor
            if previous.schedule.paused or operation == "paused":
                # Close out elapsed times while paused before resuming or replacing its settings.
                paused = previous.schedule.model_copy(update={"paused": True})
                skipped = preview_occurrences(paused, cursor, as_of)
                cursor, missed = skipped.cursor, skipped.prior_missed_days
                results = tuple(TickResult(occurrence=item) for item in skipped.occurrences)
            current = previous.model_copy(
                update={
                    "schedule": updated_schedule,
                    "revision": previous.revision + 1,
                    "observed_at": as_of,
                    "cursor": cursor,
                }
            )
        record = _Record(
            operation=operation,
            request_digest=request_digest,
            expected_sequence=snapshot.sequence,
            state=current,
            occurrences=results,
            prior_missed_days=missed,
        )
        return _decode(self._append(snapshot, record, key, actor_id)).state

    def _update_schedule(
        self,
        operation: _ControlOperation,
        previous: DailySchedule,
        replacement: DailySchedule | None,
    ) -> DailySchedule:
        if operation == "edited":
            if replacement is None or replacement.paused != previous.paused:
                raise ScheduleJournalError("Use pause or resume to change schedule availability.")
            return replacement
        paused = operation == "paused"
        if previous.paused == paused:
            raise ScheduleConflict("The schedule already has the requested paused state.")
        return previous.model_copy(update={"paused": paused})

    def _plan(self, snapshot: _Snapshot, as_of: datetime) -> TickPlan:
        state = self._require_state(snapshot)
        instant = _moment(as_of, state)
        preview = preview_occurrences(state.schedule, state.cursor, instant)
        return TickPlan(
            self._scope,
            self._store.location,
            state,
            snapshot.sequence,
            instant,
            preview.occurrences,
            preview.cursor,
            preview.prior_missed_days,
        )

    def preview_tick(self, schedule_id: str, *, as_of: datetime) -> TickPlan:
        """Read a fixed journal head before calculating local outputs."""
        return self._plan(self._snapshot(_schedule_id(schedule_id)), as_of)

    def read_tick(
        self, schedule_id: str, *, request_id: str, actor_id: str, as_of: datetime | None = None
    ) -> TickReceipt | None:
        """Resolve a retry without recalculating the due outputs from a newer cursor."""
        schedule_id = _schedule_id(schedule_id)
        found = self._lookup(_request_key(schedule_id, request_id), schedule_id, "ticked", actor_id)
        if found is None:
            return None
        event, record = found
        if as_of is not None and _moment(as_of) != record.state.observed_at:
            raise ScheduleConflict("The schedule request ID already identifies another tick time.")
        return _receipt(event, record)

    def commit_tick(
        self, plan: TickPlan, *, request_id: str, actor_id: str, outputs: Mapping[str, TickOutput]
    ) -> TickReceipt:
        """Atomically append the cursor, outcomes and caller's local outputs at the preview head."""
        if plan.scope != self._scope or plan.location != self._store.location:
            raise ScheduleConflict("The schedule preview belongs to another storage scope.")
        schedule_id = _schedule_id(plan.state.schedule.id)
        key = _request_key(schedule_id, request_id)
        if len(plan.occurrences) > _MAX_RESULTS or len(outputs) > _MAX_RESULTS:
            raise ScheduleJournalError("The schedule tick exceeds the occurrence limit.")
        if {item.id for item in plan.occurrences if item.disposition == "due"} != set(outputs):
            raise ScheduleJournalError("Provide exactly one output for each due occurrence.")
        results = tuple(
            TickResult(
                occurrence=item,
                output=TickOutput.model_validate(outputs[item.id].model_dump(mode="python"))
                if item.id in outputs
                else None,
            )
            for item in plan.occurrences
        )
        request_digest = _digest(
            [
                plan.expected_sequence,
                plan.state.to_dict(),
                plan.as_of.isoformat(),
                plan.cursor.isoformat() if plan.cursor is not None else None,
                plan.prior_missed_days,
                [item.model_dump(mode="json") for item in results],
            ]
        )
        replay = self._lookup(key, schedule_id, "ticked", actor_id, request_digest=request_digest)
        if replay is not None:
            return _receipt(*replay)

        snapshot = self._snapshot(schedule_id)
        if snapshot.sequence != plan.expected_sequence:
            # A matching concurrent delivery may have won the append.
            replay = self._lookup(
                key, schedule_id, "ticked", actor_id, request_digest=request_digest
            )
            if replay is not None:
                return _receipt(*replay)
            raise ScheduleConflict("The project journal sequence changed. Preview again.")
        if self._plan(snapshot, plan.as_of) != plan:
            raise ScheduleConflict(
                "The schedule preview no longer matches the committed definition."
            )
        record = _Record(
            operation="ticked",
            request_digest=request_digest,
            expected_sequence=snapshot.sequence,
            state=plan.state.model_copy(
                update={
                    "revision": plan.state.revision + 1,
                    "observed_at": plan.as_of,
                    "cursor": plan.cursor,
                }
            ),
            occurrences=results,
            prior_missed_days=plan.prior_missed_days,
        )
        event = self._append(snapshot, record, key, actor_id)
        return _receipt(event, _decode(event))
