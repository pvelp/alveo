from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from alveo.orchestration.budget import (
    BudgetDemand,
    BudgetError,
    BudgetLedger,
    BudgetLimits,
    BudgetUsage,
    RollingRate,
    UsageAmount,
)

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


def demand(identifier: str, agent_id: str | None = "worker", **limits: int) -> BudgetDemand:
    return BudgetDemand(reservation_id=identifier, agent_id=agent_id, **limits)


def measured(amount: int) -> UsageAmount:
    return UsageAmount(kind="measured", amount=amount)


def test_reservations_limit_concurrent_workers_and_release_only_on_settlement() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_concurrent_agents=1, max_total_agents=2))
    allocated = ledger.reserve(demand("first"), now=NOW)
    assert ledger.reservations == ()
    assert allocated.accounting().active_agents == 1
    with pytest.raises(BudgetError) as denied:
        allocated.reserve(demand("second", "reviewer"), now=NOW)
    assert denied.value.constraint == "concurrent-agents"

    settled = allocated.settle("first", BudgetUsage(), now=NOW)
    assert settled.accounting().active_agents == 0
    second = settled.reserve(demand("second", "reviewer"), now=NOW)
    assert second.accounting().total_agents == 2


def test_total_agents_counts_distinct_identities_including_settled() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_total_agents=1))
    first = ledger.reserve(demand("first"), now=NOW).settle("first", BudgetUsage(), now=NOW)
    reused = first.reserve(demand("reuse"), now=NOW).settle("reuse", BudgetUsage(), now=NOW)
    assert reused.accounting().total_agents == 1
    assert reused.accounting().steps == 2
    with pytest.raises(BudgetError) as denied:
        reused.reserve(demand("new", "reviewer"), now=NOW)
    assert denied.value.constraint == "total-agents"


def test_an_agent_cannot_hold_overlapping_reservations() -> None:
    ledger = BudgetLedger(limits=BudgetLimits()).reserve(demand("first"), now=NOW)
    with pytest.raises(BudgetError, match="already active"):
        ledger.reserve(demand("another"), now=NOW)


def test_step_budget_applies_to_operations_without_agent_reservations() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_steps=2, max_total_agents=0))
    ledger = ledger.reserve(demand("local-tools", None, steps=2), now=NOW)
    assert ledger.accounting().active_agents == ledger.accounting().total_agents == 0
    assert ledger.accounting().steps == 2
    with pytest.raises(BudgetError) as denied:
        ledger.reserve(demand("extra-step", None), now=NOW)
    assert denied.value.constraint == "steps"


@pytest.mark.parametrize(
    ("limit", "bound", "constraint"),
    [
        ("max_tokens", "token_bound", "tokens"),
        ("max_cost_micros", "cost_micros_bound", "cost-micros"),
        ("max_time_ms", "time_ms_bound", "time-ms"),
    ],
)
def test_hard_metric_limit_requires_a_known_upper_bound_and_counts_prior_reservations(
    limit: str, bound: str, constraint: str
) -> None:
    ledger = BudgetLedger(limits=BudgetLimits(**{limit: 10}))
    with pytest.raises(BudgetError, match="upper bound") as unknown:
        ledger.reserve(demand("missing", None), now=NOW)
    assert unknown.value.constraint == constraint

    ledger = ledger.reserve(demand("first", None, **{bound: 7}), now=NOW)
    with pytest.raises(BudgetError) as over_limit:
        ledger.reserve(demand("second", None, **{bound: 4}), now=NOW)
    assert over_limit.value.constraint == constraint


def test_measured_settlement_releases_safe_headroom_but_estimates_do_not() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_tokens=10))
    ledger = ledger.reserve(demand("first", None, token_bound=6), now=NOW)
    estimated = ledger.settle(
        "first", BudgetUsage(tokens=UsageAmount(kind="estimated", amount=1)), now=NOW
    )
    measure = estimated.accounting().tokens
    assert (measure.measured, measure.estimated, measure.unknown, measure.charged) == (
        None,
        1,
        0,
        6,
    )
    with pytest.raises(BudgetError):
        estimated.reserve(demand("another", None, token_bound=5), now=NOW)

    measured_ledger = ledger.settle("first", BudgetUsage(tokens=measured(2)), now=NOW)
    assert (
        measured_ledger.reserve(demand("another", None, token_bound=8), now=NOW)
        .accounting()
        .tokens.charged
        == 10
    )


def test_unknown_receipt_keeps_hard_bound_and_never_appears_as_zero_usage() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_tokens=3))
    ledger = ledger.reserve(demand("first", None, token_bound=3), now=NOW)
    unknown = ledger.settle("first", BudgetUsage(), now=NOW)
    measure = unknown.accounting().tokens
    assert measure.unknown == 1
    assert measure.measured is None
    assert measure.estimated is None
    assert measure.charged == 3
    with pytest.raises(BudgetError):
        unknown.reserve(demand("another", None, token_bound=1), now=NOW)


def test_unbounded_missing_telemetry_discloses_unknown_charge() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_steps=2))
    ledger = ledger.reserve(demand("first", None), now=NOW).settle("first", BudgetUsage(), now=NOW)
    assert ledger.accounting().tokens.charged is None
    assert ledger.accounting().tokens.unknown == 1
    ledger.reserve(demand("another", None), now=NOW)


def test_measured_zero_distinguishes_no_measurement() -> None:
    ledger = BudgetLedger(limits=BudgetLimits())
    assert ledger.accounting().tokens.measured is None
    ledger = ledger.reserve(demand("first", None, token_bound=10), now=NOW)
    assert ledger.accounting().active_reservations == 1
    ledger = ledger.settle("first", BudgetUsage(tokens=measured(0)), now=NOW)
    assert ledger.accounting().active_reservations == 0
    assert ledger.accounting().tokens.measured == 0
    assert ledger.accounting().tokens.charged == 0


def test_measured_reservation_overrun_is_recorded_and_blocks_future_admission() -> None:
    ledger = BudgetLedger(limits=BudgetLimits(max_tokens=100))
    ledger = ledger.reserve(demand("first", None, token_bound=2), now=NOW)
    settled = ledger.settle("first", BudgetUsage(tokens=measured(3)), now=NOW)
    assert settled.accounting().tokens.measured == 3
    assert settled.accounting().overruns == ("first",)
    with pytest.raises(BudgetError, match="overrun"):
        settled.reserve(demand("another", None, token_bound=1), now=NOW)


def test_rate_counts_admissions_in_a_half_open_rolling_window() -> None:
    ledger = BudgetLedger(
        limits=BudgetLimits(rate=RollingRate(max_dispatches=1, window_seconds=10))
    )
    ledger = ledger.reserve(demand("first", None), now=NOW)
    ledger = ledger.settle("first", BudgetUsage(), now=NOW + timedelta(seconds=1))
    with pytest.raises(BudgetError) as denied:
        ledger.reserve(demand("soon", None), now=NOW + timedelta(seconds=9, milliseconds=999))
    assert denied.value.constraint == "rate"
    ledger.reserve(demand("later", None), now=NOW + timedelta(seconds=10))


def test_deadline_uses_declared_elapsed_bound_and_absolute_utc_comparison() -> None:
    deadline = NOW + timedelta(seconds=1)
    ledger = BudgetLedger(limits=BudgetLimits(deadline=deadline))
    clock = NOW.astimezone(timezone(timedelta(hours=3)))
    with pytest.raises(BudgetError, match="upper bound"):
        ledger.reserve(demand("unknown", None), now=clock)
    with pytest.raises(BudgetError, match="deadline"):
        ledger.reserve(demand("late", None, time_ms_bound=1001), now=clock)
    ledger.reserve(demand("within", None, time_ms_bound=1000), now=clock)


def test_settlement_is_idempotent_and_reservation_id_cannot_be_reused() -> None:
    ledger = BudgetLedger(limits=BudgetLimits())
    ledger = ledger.reserve(demand("once", None), now=NOW)
    usage = BudgetUsage(tokens=measured(7))
    once = ledger.settle("once", usage, now=NOW)
    assert once.settle("once", usage, now=NOW + timedelta(seconds=1)) is once
    with_later_entry = once.reserve(demand("later", None), now=NOW + timedelta(seconds=2))
    assert with_later_entry.settle("once", usage, now=NOW) is with_later_entry
    with pytest.raises(BudgetError, match="conflicting"):
        once.settle("once", BudgetUsage(), now=NOW)
    with pytest.raises(BudgetError, match="already recorded"):
        once.reserve(demand("once", None), now=NOW)
    restored = BudgetLedger.model_validate_json(once.model_dump_json())
    assert restored.accounting() == once.accounting()


def test_naive_or_rolled_back_clock_cannot_reopen_capacity() -> None:
    ledger = BudgetLedger(limits=BudgetLimits())
    with pytest.raises(BudgetError, match="timezone-aware"):
        ledger.reserve(demand("naive", None), now=NOW.replace(tzinfo=None))
    ledger = ledger.reserve(demand("first", None), now=NOW)
    with pytest.raises(BudgetError, match="backward"):
        ledger.reserve(demand("backward", None), now=NOW - timedelta(seconds=1))


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "unknown", "amount": 0},
        {"kind": "measured"},
        {"kind": "estimated", "amount": -1},
        {"kind": "measured", "amount": True},
    ],
)
def test_usage_values_cannot_conflate_unknown_zero_and_malformed_telemetry(
    values: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        UsageAmount.model_validate(values)
