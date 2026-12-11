from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pytest

from alveo.storage import LocalEventStore, ProjectScope

_SCOPE = ProjectScope(tenant_id="owner", project_id="private-finance")


def test_source_and_request_keys_survive_reopen_and_cannot_be_reassigned(tmp_path: Path) -> None:
    from alveo.finance.ledger import Ledger, LedgerConflict, TransactionRequest

    request = TransactionRequest(
        source_ref="receipt-22",
        date=date(2026, 12, 10),
        account="cash",
        currency="USD",
        amount_minor=199,
        direction="expense",
    )
    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    receipt = ledger.record(request, "delivery-a")
    reopened = Ledger(LocalEventStore(tmp_path, create=False), _SCOPE, actor_id="owner")
    assert reopened.record(request, "delivery-a") == receipt
    assert reopened.record(request, "delivery-b") == receipt
    assert len(reopened.audit()) == 1
    with pytest.raises(LedgerConflict):
        reopened.record(request.model_copy(update={"amount_minor": 299}), "delivery-c")
    with pytest.raises(LedgerConflict):
        reopened.record(request.model_copy(update={"source_ref": "another-receipt"}), "delivery-b")


def test_parallel_source_deliveries_create_one_transaction(tmp_path: Path) -> None:
    from alveo.finance.ledger import Ledger, TransactionRequest

    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    request = TransactionRequest(
        source_ref="payroll-1",
        date=date(2026, 12, 1),
        account="checking",
        currency="USD",
        amount_minor=12345,
        direction="income",
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda key: ledger.record(request, key), ["one", "two"]))

    assert results[0] == results[1]
    assert len(ledger.entries()) == 1


def test_transfer_requires_matching_confirmation_and_posts_two_same_currency_legs(
    tmp_path: Path,
) -> None:
    from alveo.finance.ledger import (
        ConfirmationRequired,
        Ledger,
        TransactionRequest,
        TransferApproval,
        TransferRequest,
    )

    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    ledger.record(
        TransactionRequest(
            source_ref="deposit",
            date=date(2026, 12, 1),
            account="checking",
            currency="USD",
            amount_minor=501,
            direction="income",
        ),
        "deposit",
    )
    ledger.record(
        TransactionRequest(
            source_ref="yen",
            date=date(2026, 12, 1),
            account="checking",
            currency="JPY",
            amount_minor=133,
            direction="income",
        ),
        "yen",
    )
    transfer = TransferRequest(
        source_ref="transfer-1",
        date=date(2026, 12, 2),
        from_account="checking",
        to_account="savings",
        currency="USD",
        amount_minor=193,
    )
    with pytest.raises(ConfirmationRequired):
        ledger.transfer(transfer, None, "transfer")
    wrong = TransferApproval.for_request(transfer.model_copy(update={"amount_minor": 194}))
    with pytest.raises(ConfirmationRequired):
        ledger.transfer(transfer, wrong, "transfer")
    ledger.transfer(transfer, TransferApproval.for_request(transfer), "transfer")

    movements = ledger.entries()[-1].postings
    assert [(item.account, item.currency, item.amount_minor) for item in movements] == [
        ("checking", "USD", -193),
        ("savings", "USD", 193),
    ]
    assert [(item.account, item.currency, item.amount_minor) for item in ledger.reconcile()] == [
        ("checking", "JPY", 133),
        ("checking", "USD", 308),
        ("savings", "USD", 193),
    ]


def test_correction_keeps_original_audit_entry_and_replaces_effective_posting(
    tmp_path: Path,
) -> None:
    from alveo.finance.ledger import (
        CorrectionRequest,
        Ledger,
        LedgerConflict,
        TransactionRequest,
    )

    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    request = TransactionRequest(
        source_ref="receipt",
        date=date(2026, 12, 2),
        account="cash",
        currency="USD",
        amount_minor=139,
        direction="expense",
    )
    first = ledger.record(request, "first")
    correction = CorrectionRequest(
        source_ref="correction",
        date=request.date,
        account=request.account,
        currency=request.currency,
        amount_minor=193,
        direction=request.direction,
        target_entry_id=first.entry_id,
        reason="Corrected transposed digits",
    )
    second = ledger.correct(correction, "correct")
    assert ledger.correct(correction, "correct") == second
    assert [entry.receipt for entry in ledger.audit()] == [first, second]
    assert ledger.audit()[0].request == request
    assert ledger.audit()[1].request.reason == "Corrected transposed digits"
    assert ledger.entries()[0].receipt == second
    assert ledger.reconcile()[0].amount_minor == -193
    with pytest.raises(LedgerConflict):
        ledger.correct(correction.model_copy(update={"source_ref": "same-target"}), "another")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("date", "2026-02-29"),
        ("date", "20261202"),
        ("currency", "ZZZ"),
        ("amount_minor", True),
        ("amount_minor", "1"),
        ("amount_minor", 0),
        ("amount_minor", -1),
        ("direction", "unknown"),
    ],
)
def test_ambiguous_transaction_values_are_rejected(field: str, value: object) -> None:
    from pydantic import ValidationError

    from alveo.finance.ledger import TransactionRequest

    source = {
        "source_ref": "receipt",
        "date": "2026-12-02",
        "account": "cash",
        "currency": "USD",
        "amount_minor": 139,
        "direction": "expense",
    }
    source[field] = value
    with pytest.raises(ValidationError):
        TransactionRequest.model_validate(source)
