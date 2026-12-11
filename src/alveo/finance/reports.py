"""Deterministic reports over local actuals and explicitly supplied forecasts."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from pydantic import Field, TypeAdapter, ValidationError

from alveo.config.models import ConfigModel
from alveo.storage import JsonValue

from .ledger import Currency, Entry, Ledger, LedgerError, TransferRequest, _DirectedRequest

_CURRENCY = TypeAdapter(Currency)


class ForecastInput(_DirectedRequest):
    """One user-supplied estimate, separate from persisted transactions."""


class ForecastBatch(ConfigModel):
    forecasts: tuple[ForecastInput, ...] = Field(strict=False, max_length=1000)


@dataclass(frozen=True, slots=True)
class MonthlyTotals:
    income_minor: int
    expense_minor: int
    count: int

    @property
    def net_minor(self) -> int:
        return self.income_minor - self.expense_minor

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "income_minor": self.income_minor,
            "expense_minor": self.expense_minor,
            "net_minor": self.net_minor,
            "count": self.count,
        }


@dataclass(frozen=True, slots=True)
class MonthlyReport:
    period: str
    currency: Currency
    actual: MonthlyTotals
    forecast: MonthlyTotals | None
    transfer_count: int

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "period": self.period,
            "currency": self.currency,
            "actual": self.actual.to_dict(),
            "forecast": self.forecast.to_dict() if self.forecast is not None else None,
            "transfer_count": self.transfer_count,
        }


def monthly(
    ledger: Ledger,
    period: str,
    currency: str,
    *,
    forecasts: Iterable[ForecastInput] = (),
) -> MonthlyReport:
    """Summarize one calendar month in one currency without exchanging currencies."""
    return monthly_entries(ledger.entries(), period, currency, forecasts=forecasts)


def monthly_entries(
    entries: Iterable[Entry],
    period: str,
    currency: str,
    *,
    forecasts: Iterable[ForecastInput] = (),
) -> MonthlyReport:
    """Derive a month from an exact already-read ledger snapshot."""
    if not isinstance(period, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}", period) is None:
        raise LedgerError("Supply the reporting period in YYYY-MM format.")
    try:
        month = date.fromisoformat(f"{period}-01")
    except ValueError:
        raise LedgerError("Supply a valid calendar reporting month.") from None
    try:
        selected_currency = _CURRENCY.validate_python(currency, strict=True)
    except ValidationError:
        raise LedgerError("The reporting currency is unsupported.") from None

    actual: list[_DirectedRequest] = []
    transfer_count = 0
    for entry in entries:
        request = entry.request
        if request.currency != selected_currency or request.date.replace(day=1) != month:
            continue
        if isinstance(request, TransferRequest):
            transfer_count += 1
        else:
            actual.append(request)

    future: list[_DirectedRequest] = []
    seen_sources: set[str] = set()
    for item in forecasts:
        forecast = ForecastInput.model_validate(item)
        if forecast.source_ref in seen_sources:
            raise LedgerError("Forecast inputs contain a duplicate source reference.")
        seen_sources.add(forecast.source_ref)
        if forecast.currency == selected_currency and forecast.date.replace(day=1) == month:
            future.append(forecast)

    return MonthlyReport(
        period,
        selected_currency,
        _total(actual),
        _total(future) if future else None,
        transfer_count,
    )


def _total(requests: list[_DirectedRequest]) -> MonthlyTotals:
    income = sum(request.amount_minor for request in requests if request.direction == "income")
    expenses = sum(request.amount_minor for request in requests if request.direction == "expense")
    return MonthlyTotals(income, expenses, len(requests))
