from datetime import date
from pathlib import Path

import pytest

from alveo.security.policy import Action
from alveo.storage import LocalEventStore, ProjectScope


def test_monthly_report_keeps_explicit_forecasts_and_transfers_out_of_actual_totals(
    tmp_path: Path,
) -> None:
    from alveo.finance.ledger import (
        Ledger,
        TransactionRequest,
        TransferApproval,
        TransferRequest,
    )
    from alveo.finance.reports import ForecastInput, monthly

    scope = ProjectScope(tenant_id="owner", project_id="local-finance")
    ledger = Ledger(LocalEventStore(tmp_path), scope, actor_id="owner")
    for source, day, currency, direction, amount in [
        ("dec-pay", "2026-12-01", "USD", "income", 123456),
        ("dec-shop", "2026-12-31", "USD", "expense", 3199),
        ("dec-yen", "2026-12-07", "JPY", "income", 122),
        ("jan-pay", "2027-01-01", "USD", "income", 100000),
    ]:
        ledger.record(
            TransactionRequest.model_validate(
                {
                    "source_ref": source,
                    "date": day,
                    "currency": currency,
                    "direction": direction,
                    "account": "cash",
                    "amount_minor": amount,
                }
            ),
            source,
        )

    transfer = TransferRequest(
        source_ref="move",
        date=date(2026, 12, 14),
        from_account="cash",
        to_account="savings",
        currency="USD",
        amount_minor=2468,
    )
    ledger.transfer(transfer, TransferApproval.for_request(transfer), "move")
    forecast = ForecastInput(
        source_ref="pending-expense",
        date=date(2026, 12, 21),
        account="cash",
        currency="USD",
        direction="expense",
        amount_minor=3000,
    )
    report = monthly(ledger, "2026-12", "USD", forecasts=(forecast,)).to_dict()
    assert report == {
        "period": "2026-12",
        "currency": "USD",
        "actual": {"income_minor": 123456, "expense_minor": 3199, "net_minor": 120257, "count": 2},
        "forecast": {"income_minor": 0, "expense_minor": 3000, "net_minor": -3000, "count": 1},
        "transfer_count": 1,
    }
    assert monthly(ledger, "2026-12", "JPY").forecast is None


@pytest.mark.parametrize(
    "capability,operation",
    [
        ("finance", "pay"),
        ("finance", "trade"),
        ("finance", "bank-login"),
        ("credentials", "read"),
        ("payments", "send"),
        ("network", "request"),
        ("finance", "unknown"),
        ("shell", "record"),
    ],
)
def test_finance_permission_ceiling_denies_external_or_unknown_requests(
    capability: str,
    operation: str,
) -> None:
    from alveo.finance.policy import finance_operation_allowed

    assert not finance_operation_allowed(Action(capability=capability, operation=operation))
    assert finance_operation_allowed(Action(capability="finance", operation="record"))
