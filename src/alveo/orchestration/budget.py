"""Pure budget accounting for the coordinator's durable admission transaction."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BeforeValidator,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from alveo.config.models import ConfigModel, _check_version

type Count = Annotated[int, Field(ge=0)]
type PositiveCount = Annotated[int, Field(ge=1)]
type BudgetId = Annotated[
    str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]*$", max_length=128)
]
type Constraint = Literal[
    "clock",
    "reservation",
    "agent",
    "concurrent-agents",
    "total-agents",
    "steps",
    "tokens",
    "cost-micros",
    "time-ms",
    "deadline",
    "rate",
    "overrun",
]
_ONE_SECOND = timedelta(seconds=1)
_ONE_MILLISECOND = timedelta(milliseconds=1)


class BudgetError(ValueError):
    """A budget transition was refused without changing the ledger."""

    def __init__(self, constraint: Constraint, message: str) -> None:
        super().__init__(message)
        self.constraint = constraint


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise BudgetError("clock", "Budget accounting requires a timezone-aware clock.")
    try:
        return value.astimezone(UTC)
    except (OverflowError, ValueError):
        raise BudgetError("clock", "Budget clock is outside the supported UTC range.") from None


class RollingRate(ConfigModel):
    max_dispatches: Count
    window_seconds: PositiveCount


class BudgetLimits(ConfigModel):
    """Per-ledger hard ceilings. Time is summed worker time in milliseconds."""

    max_concurrent_agents: Count | None = None
    max_total_agents: Count | None = None
    max_steps: Count | None = None
    max_tokens: Count | None = None
    max_cost_micros: Count | None = None
    max_time_ms: Count | None = None
    deadline: AwareDatetime | None = None
    rate: RollingRate | None = None

    @field_validator("deadline")
    @classmethod
    def normalize_deadline(cls, deadline: datetime | None) -> datetime | None:
        return _utc(deadline) if deadline is not None else None


class DispatchBounds(ConfigModel):
    """Reviewed per-attempt work ceiling for the selected dispatch adapter."""

    steps: PositiveCount = 1
    token_bound: Count | None = None
    cost_micros_bound: Count | None = None
    time_ms_bound: Count | None = None


class BudgetDemand(DispatchBounds):
    """A distinct dispatch. An absent agent ID represents a non-agent operation."""

    reservation_id: BudgetId
    agent_id: BudgetId | None = None


class UsageAmount(ConfigModel):
    kind: Literal["measured", "estimated", "unknown"] = "unknown"
    amount: Count | None = None

    @model_validator(mode="after")
    def check_known_amount(self) -> Self:
        if (self.kind == "unknown") != (self.amount is None):
            raise ValueError(
                "Measured and estimated usage require amounts. Unknown usage has none."
            )
        return self


class BudgetUsage(ConfigModel):
    """Reported telemetry. A missing measurement remains explicitly unknown."""

    tokens: UsageAmount = Field(default_factory=UsageAmount)
    cost_micros: UsageAmount = Field(default_factory=UsageAmount)
    time_ms: UsageAmount = Field(default_factory=UsageAmount)


class BudgetReservation(ConfigModel):
    demand: BudgetDemand
    admitted_at: AwareDatetime
    usage: BudgetUsage | None = None
    settled_at: AwareDatetime | None = None

    @field_validator("admitted_at", "settled_at")
    @classmethod
    def normalize_times(cls, value: datetime | None) -> datetime | None:
        return _utc(value) if value is not None else None

    @model_validator(mode="after")
    def check_close(self) -> Self:
        if (self.usage is None) != (self.settled_at is None):
            raise ValueError("A settled reservation requires both a receipt and its timestamp.")
        if self.settled_at is not None and self.settled_at < self.admitted_at:
            raise ValueError("Settlement must follow admission.")
        return self


@dataclass(frozen=True, slots=True)
class MetricAccounting:
    """Reported totals, absent-measurement count and conservative budget charge."""

    measured: int | None
    estimated: int | None
    unknown: int
    charged: int | None


@dataclass(frozen=True, slots=True)
class BudgetAccounting:
    active_reservations: int
    active_agents: int
    total_agents: int
    steps: int
    tokens: MetricAccounting
    cost_micros: MetricAccounting
    time_ms: MetricAccounting
    overruns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Metric:
    constraint: Constraint
    limit: Callable[[BudgetLimits], int | None]
    bound: Callable[[DispatchBounds], int | None]
    usage: Callable[[BudgetUsage], UsageAmount]


_TOKENS = _Metric(
    "tokens",
    lambda limits: limits.max_tokens,
    lambda demand: demand.token_bound,
    lambda usage: usage.tokens,
)
_COST = _Metric(
    "cost-micros",
    lambda limits: limits.max_cost_micros,
    lambda demand: demand.cost_micros_bound,
    lambda usage: usage.cost_micros,
)
_TIME = _Metric(
    "time-ms",
    lambda limits: limits.max_time_ms,
    lambda demand: demand.time_ms_bound,
    lambda usage: usage.time_ms,
)
_METRICS = (_TOKENS, _COST, _TIME)


def _metric_accounting(
    reservations: tuple[BudgetReservation, ...], metric: _Metric
) -> MetricAccounting:
    measured: int | None = None
    estimated: int | None = None
    unknown = 0
    charge: int | None = 0
    for reservation in reservations:
        debit = metric.bound(reservation.demand)
        if reservation.usage is not None:
            usage = metric.usage(reservation.usage)
            if usage.amount is None:
                unknown += 1
            elif usage.kind == "measured":
                measured = (measured or 0) + usage.amount
                debit = usage.amount
            else:
                estimated = (estimated or 0) + usage.amount
        charge = charge + debit if charge is not None and debit is not None else None
    return MetricAccounting(measured, estimated, unknown, charge)


def _overran(reservation: BudgetReservation, metric: _Metric) -> bool:
    if reservation.usage is None:
        return False
    usage = metric.usage(reservation.usage)
    bound = metric.bound(reservation.demand)
    return (
        usage.kind == "measured"
        and usage.amount is not None
        and bound is not None
        and usage.amount > bound
    )


class BudgetLedger(ConfigModel):
    """A pure snapshot for one budget scope, backed by the coordinator's journal."""

    schema_version: Annotated[Literal[1], BeforeValidator(_check_version)] = 1
    limits: BudgetLimits
    reservations: tuple[BudgetReservation, ...] = ()

    @model_validator(mode="after")
    def check_identities(self) -> Self:
        if len({item.demand.reservation_id for item in self.reservations}) != len(
            self.reservations
        ):
            raise ValueError("Budget snapshot has duplicate reservation IDs.")
        active_agents = [
            item.demand.agent_id
            for item in self.reservations
            if item.usage is None and item.demand.agent_id is not None
        ]
        if len(set(active_agents)) != len(active_agents):
            raise ValueError("Budget snapshot has overlapping reservations for the same agent.")
        return self

    def _clock(self, now: datetime) -> datetime:
        instant = _utc(now)
        if any(instant < (item.settled_at or item.admitted_at) for item in self.reservations):
            raise BudgetError("clock", "The budget clock moved backward.")
        return instant

    def accounting(self) -> BudgetAccounting:
        agents = {item.demand.agent_id for item in self.reservations}
        active = [item for item in self.reservations if item.usage is None]
        active_agents = {item.demand.agent_id for item in active}
        return BudgetAccounting(
            active_reservations=len(active),
            active_agents=len(active_agents - {None}),
            total_agents=len(agents - {None}),
            steps=sum(item.demand.steps for item in self.reservations),
            tokens=_metric_accounting(self.reservations, _TOKENS),
            cost_micros=_metric_accounting(self.reservations, _COST),
            time_ms=_metric_accounting(self.reservations, _TIME),
            overruns=tuple(
                item.demand.reservation_id
                for item in self.reservations
                if any(_overran(item, metric) for metric in _METRICS)
            ),
        )

    def check_bounds(self, demand: DispatchBounds, accounting: BudgetAccounting) -> None:
        """Check declared consumption against the supplied ledger totals before a reservation."""
        if (
            self.limits.max_steps is not None
            and accounting.steps + demand.steps > self.limits.max_steps
        ):
            raise BudgetError("steps", "Step budget is exhausted.")
        for metric, subtotal in zip(
            _METRICS, (accounting.tokens, accounting.cost_micros, accounting.time_ms), strict=True
        ):
            limit = metric.limit(self.limits)
            if limit is None:
                continue
            bound = metric.bound(demand)
            if bound is None or subtotal.charged is None:
                raise BudgetError(
                    metric.constraint, f"Budget requires a known {metric.constraint} upper bound."
                )
            if subtotal.charged + bound > limit:
                raise BudgetError(
                    metric.constraint, f"Budget would exceed its {metric.constraint} limit."
                )

    def reserve(self, demand: BudgetDemand, *, now: datetime) -> Self:
        """Reserve capacity prior to dispatch. The caller must commit before dispatching."""
        instant = self._clock(now)
        if any(item.demand.reservation_id == demand.reservation_id for item in self.reservations):
            raise BudgetError("reservation", "Budget reservation ID is already recorded.")

        accounting = self.accounting()
        if accounting.overruns:
            raise BudgetError("overrun", "An observed reservation overrun needs reconciliation.")
        self._check_agents(demand, accounting)
        self.check_bounds(demand, accounting)
        self._check_time(demand, instant)
        item = BudgetReservation(demand=demand, admitted_at=instant)
        return self.model_copy(update={"reservations": (*self.reservations, item)})

    def _check_agents(self, demand: BudgetDemand, accounting: BudgetAccounting) -> None:
        if demand.agent_id is None:
            return
        seen_agent = False
        for item in self.reservations:
            if item.demand.agent_id == demand.agent_id:
                seen_agent = True
                if item.usage is None:
                    raise BudgetError("agent", "A reservation for this agent is already active.")
        limit = self.limits.max_concurrent_agents
        if limit is not None and accounting.active_agents >= limit:
            raise BudgetError("concurrent-agents", "Concurrent agent budget is exhausted.")
        limit = self.limits.max_total_agents
        if limit is not None and accounting.total_agents + int(not seen_agent) > limit:
            raise BudgetError("total-agents", "Total agent budget is exhausted.")

    def _check_time(self, demand: BudgetDemand, instant: datetime) -> None:
        deadline = self.limits.deadline
        if deadline is not None:
            remaining = (deadline - instant) // _ONE_MILLISECOND
            if demand.time_ms_bound is None:
                raise BudgetError("deadline", "A deadline requires a known time upper bound.")
            if instant >= deadline or demand.time_ms_bound > remaining:
                raise BudgetError("deadline", "Dispatch cannot fit before the budget deadline.")
        rate = self.limits.rate
        if rate is not None:
            dispatches = sum(
                (instant - item.admitted_at) // _ONE_SECOND < rate.window_seconds
                for item in self.reservations
            )
            if dispatches >= rate.max_dispatches:
                raise BudgetError("rate", "Rolling dispatch rate is exhausted.")

    def settle(self, reservation_id: str, usage: BudgetUsage, *, now: datetime) -> Self:
        """Settle a confirmed terminal dispatch. Unknown metrics retain their full ceiling.

        If the worker may still be running, retain its active reservation.
        """
        for i, item in enumerate(self.reservations):
            if item.demand.reservation_id != reservation_id:
                continue
            if item.usage is not None:
                if item.usage == usage:
                    return self
                raise BudgetError("reservation", "A conflicting settlement is already recorded.")
            instant = self._clock(now)
            settled = item.model_copy(update={"usage": usage, "settled_at": instant})
            return self.model_copy(
                update={
                    "reservations": (*self.reservations[:i], settled, *self.reservations[i + 1 :])
                }
            )
        raise BudgetError("reservation", "Budget reservation was not found.")
