"""Owner-local, opt-in capture of metadata from durable task outcomes."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, StringConstraints, ValidationError, model_validator

from alveo.bootstrap.project import _lock_project, registered_manifest, registration_status
from alveo.config.models import ConfigModel, _check_version
from alveo.orchestration.events import HookJournal
from alveo.orchestration.schedule_journal import (
    ScheduleConflict,
    ScheduleJournal,
    ScheduleState,
    TickOutput,
    TickReceipt,
)
from alveo.orchestration.scheduler import (
    TaskPhase,
    TaskState,
    _project,
    _Record,
)
from alveo.orchestration.schedules import DailySchedule
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
)

_STREAM = "experience-v1"
_OBSERVATION_STREAM = "experience-observations-v1"
_CURSOR_STREAM = "experience-scan-v1"
_RECORDED = "experience.recorded"
_OBSERVED = "experience.observation-recorded"
_SCANNED = "experience.scan-completed"
_SCHEDULER_EVENT = "scheduler.task-state"
_SCHEDULER_STREAM = "scheduler-v1"
_SCHEDULER_ID = re.compile(r"scheduler-[a-f0-9]{32}")
_SCHEDULE_TARGET = "private-experience-capture"
_ACTOR = "learning-collector"
_BATCH_LIMIT = 64
_RETRIES = 4
type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Sequence = Annotated[int, Field(ge=0, le=2**63 - 1)]
type _SourceId = Annotated[str, StringConstraints(pattern=r"^scheduler-[a-f0-9]{32}$")]
type _Outcome = Literal["submitted-for-review", "accepted"]
type ObservationKind = Literal["test-outcome", "reviewer-feedback", "retrospective"]
type ObservationLabel = Literal[
    "passed",
    "failed",
    "blocked",
    "not-run",
    "clear",
    "follow-up",
    "uncertain",
    "worked",
    "needs-improvement",
]
_LABELS: dict[ObservationKind, frozenset[ObservationLabel]] = {
    "test-outcome": frozenset({"passed", "failed", "blocked", "not-run"}),
    "reviewer-feedback": frozenset({"clear", "follow-up", "uncertain"}),
    "retrospective": frozenset({"worked", "needs-improvement", "uncertain"}),
}


class ExperienceError(ValueError):
    """The owner consent, source or private journal could not be verified."""


class ExperienceRecord(ConfigModel):
    """Only constrained metadata is stored. The source remains in the project journal."""

    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)] = 1
    audience: Literal["private-project"] = "private-project"
    scope: ProjectScope
    source_event_id: _SourceId
    source_sequence: _Sequence
    source_sha256: _Digest
    consent_sha256: _Digest
    registration_instance: _Digest
    package_sha256: _Digest
    result_sha256: _Digest
    assessment: Literal["hypothesis", "reviewed"]
    outcome: _Outcome
    result_evidence_recorded: bool
    independent_review_recorded: bool

    @model_validator(mode="after")
    def check_review_binding(self) -> Self:
        if not (
            (self.assessment == "reviewed")
            == (self.outcome == "accepted")
            == self.independent_review_recorded
        ):
            raise ValueError("Experience review metadata must match its recorded outcome.")
        return self


class _Classification(ConfigModel):
    kind: ObservationKind
    label: ObservationLabel

    @model_validator(mode="after")
    def check_label(self) -> Self:
        if self.label not in _LABELS[self.kind]:
            raise ValueError("The label is unavailable for this observation kind.")
        return self


class ExperienceObservation(_Classification):
    """Redacted owner-local annotation of an exact durable task outcome."""

    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)] = 1
    audience: Literal["private-project"] = "private-project"
    reporter: Literal["owner-local"] = "owner-local"
    assessment: Literal["hypothesis"] = "hypothesis"
    scope: ProjectScope
    source_event_id: _SourceId
    source_sequence: _Sequence
    source_sha256: _Digest
    source_outcome: _Outcome
    consent_sha256: _Digest
    registration_instance: _Digest

    @model_validator(mode="after")
    def check_review_source(self) -> Self:
        if self.kind == "reviewer-feedback" and self.source_outcome != "accepted":
            raise ValueError("Reviewer feedback requires a recorded independent review.")
        return self


class _Scan(ConfigModel):
    after_sequence: _Sequence
    through_sequence: _Sequence


@dataclass(frozen=True, slots=True)
class ExperienceTick:
    event_id: str
    through_sequence: int | None
    records: tuple[ExperienceRecord, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "event_id": self.event_id,
            "through_sequence": self.through_sequence,
            "records": [item.model_dump(mode="json") for item in self.records],
        }


@dataclass(frozen=True, slots=True)
class ExperienceSource:
    event_id: str
    sequence: int
    phase: TaskPhase

    def to_dict(self) -> dict[str, JsonValue]:
        return {"event_id": self.event_id, "sequence": self.sequence, "phase": self.phase.value}


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def project_experience_scope(root: Path) -> ProjectScope:
    """Derive the same owner-local project key used for the durable task journal."""
    return _registered_scope(registration_status(root))


def _registered_scope(status: dict[str, object]) -> ProjectScope:
    if status.get("status") != "registered":
        raise ExperienceError("Experience requires an owner-registered project.")
    return ProjectScope(
        tenant_id="local", project_id=_digest([str(status["root"]), status["project_id"]])
    )


class ExperienceJournal:
    """Capture and read local project evidence under current owner consent."""

    def __init__(self, root: Path, directory: Path, *, create: bool = False) -> None:
        status = registration_status(root)
        self.root = Path(str(status["root"]))
        self.scope = _registered_scope(status)
        self._instance = str(status["registration_instance"])
        self._consent_sha256 = str(status["registration_sha256"])
        self._stream = f"{_STREAM}-{self._instance}"
        self._observation_stream = f"{_OBSERVATION_STREAM}-{self._instance}"
        self._cursor_stream = f"{_CURSOR_STREAM}-{self._instance}"
        self._schedule_id = f"learning-experience-{self._instance[:44]}"
        self._schedule_target = f"{_SCHEDULE_TARGET}:{self._instance}"
        if create:
            with _lock_project(self.root):
                self._require_consent()
                self._store = LocalEventStore(directory)
        else:
            self._store = LocalEventStore(directory, create=False)
        self._schedules = ScheduleJournal(self._store, self.scope)

    def _check_registration(self) -> None:
        status = registration_status(self.root)
        if (
            status.get("status") != "registered"
            or status.get("registration_sha256") != self._consent_sha256
            or status.get("registration_instance") != self._instance
        ):
            raise ExperienceError("Project registration changed. Resolve owner consent again.")

    def _require_consent(self) -> str:
        self._check_registration()
        manifest, _, digest = registered_manifest(self.root)
        if digest != self._consent_sha256:
            raise ExperienceError("Project registration changed. Resolve owner consent again.")
        if manifest.learning is None or manifest.learning.enabled is not True:
            raise ExperienceError("Experience capture is disabled in this project.")
        return digest

    def capture(self, event_id: str) -> ExperienceRecord:
        """Capture exactly one eligible task event, with repeatable and concurrent retries."""
        with _lock_project(self.root):
            return self._capture_locked(event_id)

    def _capture_locked(self, event_id: str) -> ExperienceRecord:
        for _ in range(_RETRIES):
            head = self._store.head_sequence(self.scope)
            consent = self._require_consent()
            source, state = self._load_source(event_id, head=head)
            record = self._capture_record(source, state, consent)
            key = _capture_id(self._instance, source.event_id)
            existing = self._store.get_event(self.scope, key)
            if existing is not None and existing.sequence <= head:
                replay = self._read_record(existing)
                if replay.source_sha256 != record.source_sha256:
                    raise ExperienceError("Recorded experience has different source provenance.")
                return replay
            self._confirm_source_history(source, state)
            self._require_consent()
            payload: dict[str, JsonValue] = record.model_dump(mode="json")
            try:
                HookJournal(self._store, registration_instance=self._instance).append_memory(
                    source,
                    EventInput(
                        event_id=key,
                        actor_id=_ACTOR,
                        kind=_RECORDED,
                        correlation_id=self._stream,
                        causation_id=event_id,
                        payload=payload,
                    ),
                    head,
                )
            except (ConcurrentWrite, IdempotencyConflict):
                continue
            return record
        raise ExperienceError("The project journal changed during experience capture. Retry.")

    def _capture_record(
        self, source: StoredEvent, state: TaskState, consent: str
    ) -> ExperienceRecord:
        assert state.result_digest is not None
        reviewed = state.phase is TaskPhase.ACCEPTED
        return ExperienceRecord(
            scope=self.scope,
            source_event_id=source.event_id,
            source_sequence=source.sequence,
            source_sha256=_event_digest(source),
            consent_sha256=consent,
            registration_instance=self._instance,
            package_sha256=state.package.digest,
            result_sha256=state.result_digest,
            assessment="reviewed" if reviewed else "hypothesis",
            outcome=_source_outcome(state),
            result_evidence_recorded=state.evidence_ref is not None,
            independent_review_recorded=reviewed,
        )

    def _load_source(self, event_id: str, *, head: int) -> tuple[StoredEvent, TaskState]:
        if not isinstance(event_id, str) or _SCHEDULER_ID.fullmatch(event_id) is None:
            raise ExperienceError("Select an exact durable scheduler event.")
        source = self._store.get_event(self.scope, event_id)
        if source is None or source.sequence > head:
            raise ExperienceError("The task event was not found in this project journal.")
        state = _outcome(source)
        if state is None or state.result_digest is None:
            raise ExperienceError("The source event has no supported reviewed outcome.")
        if not self._source_is_current(state):
            raise ExperienceError("The source has no frozen binding to this project registration.")
        return source, state

    def _source_is_current(self, state: TaskState) -> bool:
        binding = state.package.frozen_inputs
        return (
            binding is not None
            and binding.root == str(self.root)
            and binding.registration_sha256 == self._consent_sha256
            and binding.registration_instance == self._instance
        )

    def _confirm_source_history(self, source: StoredEvent, state: TaskState) -> None:
        recorded = _project(self._store, self.scope, source.sequence).tasks.get(
            state.package.package_id
        )
        if recorded != state:
            raise ExperienceError("The task event does not match the durable scheduler history.")

    def observe(self, event_id: str, *, kind: str, label: str) -> ExperienceObservation:
        """Store only an allowed classification, privately and bound to its original outcome."""
        try:
            classification = _Classification.model_validate({"kind": kind, "label": label})
        except ValidationError:
            raise ExperienceError(
                "Select a supported experience observation classification."
            ) from None
        with _lock_project(self.root):
            return self._observe_locked(event_id, classification)

    def _observe_locked(
        self, event_id: str, classification: _Classification
    ) -> ExperienceObservation:
        for _ in range(_RETRIES):
            head = self._store.head_sequence(self.scope)
            consent = self._require_consent()
            source, state = self._load_source(event_id, head=head)
            source_outcome = _source_outcome(state)
            if classification.kind == "reviewer-feedback" and source_outcome != "accepted":
                raise ExperienceError(
                    "Select an independently reviewed task for reviewer feedback."
                )
            event_key = _observation_id(self._instance, source.event_id, classification)
            existing = self._store.get_event(self.scope, event_key)
            if existing is not None and existing.sequence <= head:
                return self._read_observation(existing)

            self._confirm_source_history(source, state)
            self._require_consent()
            record = ExperienceObservation(
                kind=classification.kind,
                label=classification.label,
                scope=self.scope,
                source_event_id=source.event_id,
                source_sequence=source.sequence,
                source_sha256=_event_digest(source),
                source_outcome=source_outcome,
                consent_sha256=consent,
                registration_instance=self._instance,
            )
            try:
                HookJournal(self._store, registration_instance=self._instance).append_memory(
                    source,
                    EventInput(
                        event_id=event_key,
                        actor_id=_ACTOR,
                        kind=_OBSERVED,
                        correlation_id=self._observation_stream,
                        causation_id=source.event_id,
                        payload=record.model_dump(mode="json"),
                    ),
                    head,
                )
            except (ConcurrentWrite, IdempotencyConflict):
                continue
            return record
        raise ExperienceError("The project journal changed during observation capture. Retry.")

    def _read_observation(self, event: StoredEvent) -> ExperienceObservation:
        try:
            observation = ExperienceObservation.model_validate_json(event.payload_json)
        except ValidationError:
            raise ExperienceError("The project journal has an invalid observation.") from None
        if (
            event.kind != _OBSERVED
            or event.actor_id != _ACTOR
            or event.correlation_id != self._observation_stream
            or event.causation_id != observation.source_event_id
            or event.event_id
            != _observation_id(self._instance, observation.source_event_id, observation)
            or observation.scope != self.scope
            or observation.registration_instance != self._instance
            or observation.consent_sha256 != self._consent_sha256
        ):
            raise ExperienceError("The observation is outside the expected source or scope.")
        source, state = self._load_source(observation.source_event_id, head=event.sequence - 1)
        if (
            observation.source_sequence != source.sequence
            or observation.source_sha256 != _event_digest(source)
            or observation.source_outcome != _source_outcome(state)
        ):
            raise ExperienceError("The observation does not match its durable task outcome.")
        self._confirm_source_history(source, state)
        return observation

    def read_observations(
        self, *, after_sequence: int = 0, limit: int = 100
    ) -> tuple[tuple[ExperienceObservation, ...], int]:
        """Read a bounded private page using the underlying observation sequence cursor."""
        with _lock_project(self.root):
            self._check_registration()
            events = self._store.read_events(
                self.scope,
                correlation_id=self._observation_stream,
                after_sequence=after_sequence,
                limit=limit,
            )
            cursor = events[-1].sequence if events else after_sequence
            return tuple(self._read_observation(event) for event in events), cursor

    def _read_record(self, event: StoredEvent) -> ExperienceRecord:
        try:
            record = ExperienceRecord.model_validate_json(event.payload_json)
        except ValidationError:
            raise ExperienceError("The project journal has an invalid experience record.") from None
        if (
            event.kind != _RECORDED
            or event.actor_id != _ACTOR
            or event.correlation_id != self._stream
            or event.causation_id != record.source_event_id
            or event.event_id != _capture_id(self._instance, record.source_event_id)
            or record.scope != self.scope
            or record.registration_instance != self._instance
        ):
            raise ExperienceError("Recorded experience is outside the expected source or scope.")
        source, state = self._load_source(record.source_event_id, head=event.sequence - 1)
        if record != self._capture_record(source, state, self._consent_sha256):
            raise ExperienceError("Recorded experience does not match its durable task outcome.")
        self._confirm_source_history(source, state)
        return record

    def records(self, *, after_sequence: int = 0, limit: int = 100) -> tuple[ExperienceRecord, ...]:
        """Read a bounded private page using the underlying experience-event sequence cursor."""
        return self.read_page(after_sequence=after_sequence, limit=limit)[0]

    def read_page(
        self, *, after_sequence: int = 0, limit: int = 100
    ) -> tuple[tuple[ExperienceRecord, ...], int]:
        with _lock_project(self.root):
            self._check_registration()
            events = self._store.read_events(
                self.scope, correlation_id=self._stream, after_sequence=after_sequence, limit=limit
            )
            cursor = events[-1].sequence if events else after_sequence
            return tuple(self._read_record(event) for event in events), cursor

    def sources(
        self, *, after_sequence: int = 0, limit: int = _BATCH_LIMIT
    ) -> tuple[tuple[ExperienceSource, ...], int]:
        """Browse metadata for candidate source events without creating experience."""
        with _lock_project(self.root):
            self._require_consent()
            events = self._store.read_events(
                self.scope,
                correlation_id=_SCHEDULER_STREAM,
                after_sequence=after_sequence,
                limit=limit,
            )
            sources = tuple(
                ExperienceSource(event.event_id, event.sequence, outcome.phase)
                for event in events
                if (outcome := _outcome(event)) is not None and self._source_is_current(outcome)
            )
            return sources, events[-1].sequence if events else after_sequence

    def register_schedule(
        self, *, time_zone: str, local_time: str, start_date: date, request_id: str, now: datetime
    ) -> ScheduleState:
        """Record one opt-in daily capture policy. Invocations are explicit local ticks."""
        with _lock_project(self.root):
            self._require_consent()
            return self._schedules.register(
                DailySchedule(
                    id=self._schedule_id,
                    time_zone=time_zone,
                    local_time=local_time,
                    start_date=start_date,
                ),
                target=self._schedule_target,
                now=now,
                request_id=request_id,
                actor_id=_ACTOR,
            )

    def tick(self, *, request_id: str, now: datetime | None = None) -> ExperienceTick:
        with _lock_project(self.root):
            receipt = self._prepare_tick_locked(request_id, now)
        return self._collect_tick(receipt)

    def _prepare_tick_locked(self, request_id: str, now: datetime | None) -> TickReceipt:
        self._require_consent()
        as_of = now if now is not None else datetime.now(UTC)
        for _ in range(_RETRIES):
            tick = self._schedules.read_tick(
                self._schedule_id, request_id=request_id, actor_id=_ACTOR, as_of=now
            )
            if tick is not None:
                return tick
            plan = self._schedules.preview_tick(self._schedule_id, as_of=as_of)
            if plan.state.target != self._schedule_target:
                raise ExperienceError("The schedule is outside the experience capture policy.")
            cursor = self._cursor(plan.expected_sequence)
            due = [item.id for item in plan.occurrences if item.disposition == "due"]
            outputs: dict[str, TickOutput] = {}
            if due:
                rows = self._source_page(cursor, through_sequence=plan.expected_sequence)
                scan = _Scan(
                    after_sequence=cursor,
                    through_sequence=rows[-1].sequence if rows else plan.expected_sequence,
                )
                outputs = {key: TickOutput(report=scan.model_dump(mode="json")) for key in due}
            self._require_consent()
            try:
                tick = self._schedules.commit_tick(
                    plan, request_id=request_id, actor_id=_ACTOR, outputs=outputs
                )
            except ScheduleConflict:
                continue
            return tick
        raise ExperienceError("The project journal changed during the scheduled capture. Retry.")

    def _source_page(
        self, after_sequence: int, *, through_sequence: int, limit: int = _BATCH_LIMIT
    ) -> tuple[StoredEvent, ...]:
        return tuple(
            event
            for event in self._store.read_events(
                self.scope,
                correlation_id=_SCHEDULER_STREAM,
                after_sequence=after_sequence,
                limit=limit,
            )
            if event.sequence <= through_sequence
        )

    def _collect_tick(self, receipt: TickReceipt) -> ExperienceTick:
        self._require_consent()
        if receipt.state.target != self._schedule_target:
            raise ExperienceError("The schedule is outside the experience capture policy.")
        reports = [item.output.report for item in receipt.occurrences if item.output is not None]
        if not reports:
            return ExperienceTick(receipt.event_id, None, ())
        try:
            scan = _Scan.model_validate(reports[0])
        except ValidationError:
            raise ExperienceError("Invalid recorded experience scan.") from None
        if (
            any(other != reports[0] for other in reports)
            or not 0 <= scan.after_sequence <= scan.through_sequence < receipt.sequence
        ):
            raise ExperienceError("The recorded experience scan is outside its journal bounds.")
        rows = self._source_page(
            scan.after_sequence, through_sequence=scan.through_sequence, limit=_BATCH_LIMIT + 1
        )
        if len(rows) > _BATCH_LIMIT:
            raise ExperienceError("The scheduled experience scan exceeds its source event limit.")
        records = tuple(
            self.capture(event.event_id)
            for event in rows
            if (state := _outcome(event)) is not None and self._source_is_current(state)
        )
        with _lock_project(self.root):
            self._require_consent()
            self._store.append(
                self.scope,
                EventInput(
                    event_id=f"experience-scan-{_digest(receipt.event_id)}",
                    actor_id=_ACTOR,
                    kind=_SCANNED,
                    correlation_id=self._cursor_stream,
                    causation_id=receipt.event_id,
                    payload={"through_sequence": scan.through_sequence},
                ),
            )
        return ExperienceTick(receipt.event_id, scan.through_sequence, records)

    def _cursor(self, head: int) -> int:
        cursor = 0
        sequence = 0
        while page := self._store.read_events(
            self.scope, correlation_id=self._cursor_stream, after_sequence=sequence
        ):
            for event in page:
                if event.sequence > head:
                    return cursor
                stored = json.loads(event.payload_json)
                through = stored.get("through_sequence") if isinstance(stored, dict) else None
                tick = (
                    self._store.get_event(self.scope, event.causation_id)
                    if event.causation_id is not None
                    else None
                )
                if (
                    event.kind != _SCANNED
                    or event.actor_id != _ACTOR
                    or tick is None
                    or tick.kind != "schedule.ticked"
                    or tick.actor_id != _ACTOR
                    or tick.correlation_id != f"schedule-v1-{self._schedule_id}"
                    or event.event_id != f"experience-scan-{_digest(tick.event_id)}"
                    or type(through) is not int
                    or not 0 <= through < tick.sequence < event.sequence
                ):
                    raise ExperienceError("The private experience scan cursor is invalid.")
                cursor = max(cursor, through)
            sequence = page[-1].sequence
        return cursor


def _capture_id(instance: str, event_id: str) -> str:
    return f"experience-{_digest([instance, event_id])}"


def _observation_id(instance: str, event_id: str, classification: _Classification) -> str:
    digest = _digest([instance, event_id, classification.kind, classification.label])
    return f"experience-observation-{digest}"


def _source_outcome(state: TaskState) -> _Outcome:
    return "accepted" if state.phase is TaskPhase.ACCEPTED else "submitted-for-review"


def _event_digest(source: StoredEvent) -> str:
    return _digest(
        [
            source.scope.tenant_id,
            source.scope.project_id,
            source.sequence,
            source.event_id,
            source.kind,
            source.actor_id,
            source.correlation_id,
            source.causation_id,
            source.schema_version,
            source.revision,
            source.payload_json,
        ]
    )


def _outcome(event: StoredEvent) -> TaskState | None:
    if event.kind != _SCHEDULER_EVENT:
        return None
    try:
        record = _Record.model_validate_json(event.payload_json)
    except ValidationError:
        raise ExperienceError("The project journal has an invalid scheduler event.") from None
    task = record.state
    if (
        event.correlation_id != _SCHEDULER_STREAM
        or _SCHEDULER_ID.fullmatch(event.event_id) is None
        or task.package.scope != event.scope
    ):
        raise ExperienceError("The scheduler source is outside the expected project stream.")
    if task.phase is TaskPhase.REVIEW and task.cleanup is None and task.holds_resources:
        if task.lease is None or task.lease.worker.actor_id != event.actor_id:
            raise ExperienceError("The submitted task outcome lacks its recorded worker.")
        return task
    if task.phase is TaskPhase.ACCEPTED:
        if (
            task.lease is None
            or task.lease.worker.actor_id == event.actor_id
            or task.cleanup is None
            or task.holds_resources
            or task.review_ref is None
        ):
            raise ExperienceError("The accepted task lacks its recorded independent review.")
        return task
    return None
