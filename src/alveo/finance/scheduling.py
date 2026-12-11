"""Persist local report schedules and run bounded foreground polls."""

import fcntl
import os
import re
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from importlib.resources import files
from threading import Event
from time import monotonic
from typing import Annotated, Literal, Protocol
from uuid import uuid4

from pydantic import Field

from alveo.bootstrap.discovery import _directory
from alveo.config.models import ConfigModel
from alveo.domain.skills import PowerManifest
from alveo.orchestration.schedule_journal import (
    ScheduleConflict,
    ScheduleJournal,
    ScheduleState,
    TickOutput,
    TickReceipt,
    _decode,
    _receipt,
)
from alveo.orchestration.schedules import DailySchedule
from alveo.registry._local import MANIFEST_LIMIT, decode_definition, read_bounded
from alveo.storage import JsonValue

from .ledger import Currency, LedgerError, _digest
from .reports import monthly_entries
from .standalone import FinanceTarget, StandaloneFinance


class ReportSchedule(ConfigModel):
    schedule: DailySchedule
    currency: Currency


def load_finance_power() -> PowerManifest:
    """Load the bundled, declarative Power without activating it."""
    resource = files("alveo").joinpath("catalog", "powers", "local-finance-reports.json")
    with resource.open("rb") as stream:
        return decode_definition(
            read_bounded(stream, MANIFEST_LIMIT),
            PowerManifest,
            label="local finance reports Power",
            as_json=True,
        )


class ForegroundLimits(ConfigModel):
    poll_seconds: Annotated[int, Field(ge=1, le=60)] = 30
    max_polls: Annotated[int, Field(ge=1, le=10_080)] = 2880
    max_seconds: Annotated[int, Field(ge=1, le=604_800)] = 86_400


class ForegroundStop(Protocol):
    def is_set(self) -> bool: ...
    def wait(self, timeout: float) -> object: ...


@dataclass(frozen=True, slots=True)
class ForegroundResult:
    reason: Literal["stopped", "poll-limit", "deadline", "receipt-limit"]
    polls: int
    conflicts: int
    receipts: tuple[TickReceipt, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "reason": self.reason,
            "polls": self.polls,
            "conflicts": self.conflicts,
            "receipt_ids": [receipt.event_id for receipt in self.receipts],
        }


class FinanceSchedules:
    """Run bounded deterministic reports using the same scoped journal as the ledger."""

    def __init__(self, target: FinanceTarget) -> None:
        self._target = target

    def _open(self, *, create: bool = False) -> tuple[StandaloneFinance, ScheduleJournal]:
        finance = self._target.open("schedule", create=create)
        return finance, ScheduleJournal(finance.store, self._target.scope)

    def configure(
        self,
        config: ReportSchedule,
        *,
        expected_revision: int,
        request_id: str,
        now: datetime | None = None,
    ) -> ScheduleState:
        if type(expected_revision) is not int or expected_revision < 0:
            raise LedgerError("Supply the inspected schedule revision or zero for a new schedule.")
        initial = expected_revision == 0
        finance, journal = self._open(create=initial)
        clock = datetime.now(UTC) if now is None else now
        if initial:
            return journal.register(
                config.schedule,
                now=clock,
                actor_id=finance.agent.id,
                request_id=request_id,
                target=config.currency,
            )
        current = journal.inspect(config.schedule.id)
        if current is None or current.target != config.currency:
            raise LedgerError("A schedule edit must preserve the registered report currency.")
        return journal.edit(
            config.schedule,
            expected_revision=expected_revision,
            now=clock,
            actor_id=finance.agent.id,
            request_id=request_id,
        )

    def inspect(self, schedule_id: str) -> ScheduleState:
        _, journal = self._open()
        state = journal.inspect(schedule_id)
        if state is None:
            raise LedgerError("The finance report schedule is not registered.")
        return state

    def receipt(self, schedule_id: str, event_id: str) -> TickReceipt:
        """Recover one committed tick result within the owner-local finance scope."""
        finance, journal = self._open()
        if journal.inspect(schedule_id) is None or not re.fullmatch(
            r"schedule-event-[a-f0-9]{64}", event_id
        ):
            raise LedgerError("The finance report receipt was not found.")
        event = finance.store.get_event(self._target.scope, event_id)
        if event is None or event.kind != "schedule.ticked" or event.actor_id != finance.agent.id:
            raise LedgerError("The finance report receipt was not found.")
        record = _decode(event)
        if record.state.schedule.id != schedule_id:
            raise LedgerError("The finance report receipt was not found.")
        return _receipt(event, record)

    def set_paused(
        self,
        schedule_id: str,
        *,
        paused: bool,
        expected_revision: int,
        request_id: str,
        now: datetime | None = None,
    ) -> ScheduleState:
        finance, journal = self._open()
        change = journal.pause if paused else journal.resume
        return change(
            schedule_id,
            expected_revision=expected_revision,
            now=datetime.now(UTC) if now is None else now,
            actor_id=finance.agent.id,
            request_id=request_id,
        )

    def tick(
        self, schedule_id: str, *, request_id: str, as_of: datetime | None = None
    ) -> TickReceipt:
        receipt = self._tick(schedule_id, request_id=request_id, as_of=as_of, commit_empty=True)
        assert receipt is not None
        return receipt

    def _tick(
        self,
        schedule_id: str,
        *,
        request_id: str,
        as_of: datetime | None,
        commit_empty: bool,
    ) -> TickReceipt | None:
        finance, journal = self._open()
        previous = journal.read_tick(
            schedule_id, request_id=request_id, actor_id=finance.agent.id, as_of=as_of
        )
        if previous is not None:
            return previous
        plan = journal.preview_tick(
            schedule_id, as_of=datetime.now(UTC) if as_of is None else as_of
        )
        if not commit_empty and not plan.occurrences and not plan.prior_missed_days:
            return None
        if plan.state.target is None:
            raise LedgerError("The finance report schedule has no currency.")
        outputs = {}
        reports: dict[str, TickOutput] = {}
        due = tuple(item for item in plan.occurrences if item.disposition == "due")
        entries = finance.ledger.bounded_entries(plan.expected_sequence, 10_000) if due else ()
        for occurrence in due:
            month_start = occurrence.local_date.replace(day=1)
            if month_start == date.min:
                raise LedgerError("The scheduled date precedes the first full reporting month.")
            period = (month_start - timedelta(days=1)).isoformat()[:7]
            if period not in reports:
                report = monthly_entries(entries, period, plan.state.target)
                reports[period] = TickOutput(report=report.to_dict())
            outputs[occurrence.id] = reports[period]
        return journal.commit_tick(
            plan, outputs=outputs, request_id=request_id, actor_id=finance.agent.id
        )

    @contextmanager
    def _lock_file(self, schedule_id: str, *, create: bool) -> Iterator[int | None]:
        path, identity = self._target.location
        name = "finance-schedule-" + _digest([self._target.scope.project_id, schedule_id]) + ".lock"
        flags = os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW
        with _directory(None, path.parts[1:]) as directory:
            owner = os.fstat(directory)
            if (
                (owner.st_dev, owner.st_ino) != identity
                or owner.st_uid != os.geteuid()
                or owner.st_mode & 0o077
            ):
                raise LedgerError("The reviewed private scheduler directory changed.")
            try:
                fd = os.open(name, flags | (os.O_CREAT if create else 0), 0o600, dir_fd=directory)
            except FileNotFoundError:
                if create:
                    raise
                yield None
                return
            try:
                info = os.fstat(fd)
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077
                    or info.st_nlink != 1
                ):
                    raise LedgerError("The scheduler lock must be an owner-private regular file.")
                yield fd
            finally:
                os.close(fd)

    def status(self, schedule_id: str) -> Literal["active", "inactive"]:
        """Check contemporary lock ownership without creating a scheduler."""
        self.inspect(schedule_id)
        with self._lock_file(schedule_id, create=False) as fd:
            if fd is None:
                return "inactive"
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return "active"
            return "inactive"

    def run_foreground(
        self,
        schedule_id: str,
        limits: ForegroundLimits,
        *,
        stop: ForegroundStop | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        on_receipt: Callable[[TickReceipt], None] | None = None,
    ) -> ForegroundResult:
        """Poll explicitly in this process and stop between atomic journal commits."""
        limits = ForegroundLimits.model_validate(limits.model_dump())
        self.inspect(schedule_id)
        shutdown = stop if stop is not None else Event()
        deadline = monotonic() + limits.max_seconds
        session = uuid4().hex
        receipts: list[TickReceipt] = []
        polls = 0
        conflicts = 0
        reason: Literal["stopped", "poll-limit", "deadline", "receipt-limit"] = "poll-limit"
        with self._lock_file(schedule_id, create=True) as fd:
            assert fd is not None
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ScheduleConflict(
                    "A foreground runner is already active for this schedule."
                ) from None
            while polls < limits.max_polls:
                if shutdown.is_set():
                    reason = "stopped"
                    break
                if monotonic() >= deadline:
                    reason = "deadline"
                    break
                polls += 1
                try:
                    receipt = self._tick(
                        schedule_id,
                        request_id=f"foreground-{session}-{polls}",
                        as_of=now(),
                        commit_empty=False,
                    )
                except ScheduleConflict:
                    # A control change can win before either the preview or the commit.
                    conflicts += 1
                else:
                    if receipt is not None:
                        receipts.append(receipt)
                        if on_receipt is not None:
                            on_receipt(receipt)
                if shutdown.is_set():
                    reason = "stopped"
                    break
                if len(receipts) >= 128:
                    reason = "receipt-limit"
                    break
                if polls < limits.max_polls:
                    shutdown.wait(max(0, min(limits.poll_seconds, deadline - monotonic())))
        return ForegroundResult(reason, polls, conflicts, tuple(receipts))
