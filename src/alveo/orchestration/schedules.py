"""Resolve bounded daily occurrences in a configured IANA time zone."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, StringConstraints, field_validator, model_validator

from alveo.config.models import ConfigModel, StableId

type WallTime = Annotated[str, StringConstraints(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
type OccurrenceDisposition = Literal[
    "due", "missed", "paused", "quiet-hours", "nonexistent-local-time"
]
_MAX_PREVIEW_DAYS = 31


class ScheduleError(ValueError):
    """A schedule occurrence could not be calculated safely."""


class QuietHours(ConfigModel):
    start: WallTime
    end: WallTime

    @model_validator(mode="after")
    def distinct_endpoints(self) -> Self:
        if self.start == self.end:
            raise ValueError("Quiet hours require distinct start and end times.")
        return self

    def includes(self, local_time: str) -> bool:
        if self.start < self.end:
            return self.start <= local_time < self.end
        return local_time >= self.start or local_time < self.end


class DailySchedule(ConfigModel):
    id: StableId
    time_zone: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    local_time: WallTime
    start_date: date
    quiet_hours: QuietHours | None = None
    paused: bool = False
    catch_up_minutes: Annotated[int, Field(ge=1, le=31 * 24 * 60)] = 5

    @field_validator("time_zone")
    @classmethod
    def require_iana_zone(cls, key: str) -> str:
        try:
            ZoneInfo(key)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Use an IANA time zone available on this host.") from exc
        return key


@dataclass(frozen=True, slots=True)
class Occurrence:
    id: str
    local_date: date
    scheduled_at: datetime | None
    disposition: OccurrenceDisposition


@dataclass(frozen=True, slots=True)
class OccurrencePreview:
    occurrences: tuple[Occurrence, ...]
    cursor: date | None
    prior_missed_days: int


def _wall_instant(wall: datetime, zone: ZoneInfo) -> datetime | None:
    candidates = []
    for fold in (0, 1):
        instant = wall.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == wall:
            candidates.append(instant)
    return min(candidates, default=None)


def _disposition(
    schedule: DailySchedule, scheduled_at: datetime | None, now: datetime
) -> OccurrenceDisposition:
    if scheduled_at is None:
        return "nonexistent-local-time"
    if schedule.paused:
        return "paused"
    if schedule.quiet_hours is not None and schedule.quiet_hours.includes(schedule.local_time):
        return "quiet-hours"
    if now - scheduled_at > timedelta(minutes=schedule.catch_up_minutes):
        return "missed"
    return "due"


def preview_occurrences(
    schedule: DailySchedule, cursor: date | None, as_of: datetime
) -> OccurrencePreview:
    """Compute due or skipped dates after a previously committed schedule cursor."""
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ScheduleError("Schedule evaluation requires a timezone-aware clock.")
    if cursor is not None and type(cursor) is not date:
        raise ScheduleError("The schedule cursor must be a calendar date.")
    zone = ZoneInfo(schedule.time_zone)
    now = as_of.astimezone(UTC)
    local_now = now.astimezone(zone).replace(tzinfo=None)
    today = local_now.date().toordinal()
    start = schedule.start_date.toordinal()
    if cursor is not None:
        start = max(start, cursor.toordinal() + 1)
    first = max(start, today - _MAX_PREVIEW_DAYS + 1)
    missed = max(0, first - start)
    occurrences = []
    if missed:
        cursor = date.fromordinal(first - 1)
    for ordinal in range(first, today + 1):
        day = date.fromordinal(ordinal)
        wall = datetime.combine(day, time.fromisoformat(schedule.local_time))
        try:
            scheduled_at = _wall_instant(wall, zone)
        except OverflowError as exc:
            raise ScheduleError("The occurrence falls outside the supported clock range.") from exc
        if scheduled_at is None and wall > local_now:
            break
        if scheduled_at is not None and scheduled_at > now:
            break
        key = hashlib.sha256(f"{schedule.id}/{day.isoformat()}".encode()).hexdigest()
        occurrences.append(
            Occurrence(key, day, scheduled_at, _disposition(schedule, scheduled_at, now))
        )
        cursor = day
    return OccurrencePreview(tuple(occurrences), cursor, missed)
