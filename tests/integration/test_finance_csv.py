from datetime import date
from pathlib import Path

import pytest

from alveo.storage import LocalEventStore, ProjectScope

_SCOPE = ProjectScope(tenant_id="owner", project_id="local-finance")
_HEADER = (
    "alveo-finance-v1\r\n"
    "kind,source_ref,date,currency,amount_minor,account,direction,from_account,to_account,description\r\n"
)


def test_safe_csv_round_trip_and_repeated_import_are_idempotent(tmp_path: Path) -> None:
    from alveo.finance.csv import export_csv, import_csv, inspect_csv
    from alveo.finance.ledger import Ledger, TransactionRequest

    local_dir = tmp_path / "source"
    local_dir.mkdir(mode=0o700)
    original = Ledger(LocalEventStore(local_dir), _SCOPE, actor_id="owner")
    record = TransactionRequest(
        source_ref="=reference",
        date=date(2026, 12, 31),
        currency="USD",
        amount_minor=193,
        account="cash",
        direction="expense",
        description="\t=1+1",
    )
    original.record(record, "established")
    exported = export_csv(original.entries())
    assert b"'=reference" in exported
    assert b"'\t=1+1" in exported

    inspected = inspect_csv(exported)
    assert not inspected.issues
    assert inspected.rows[0].request == record

    output_dir = tmp_path / "destination"
    output_dir.mkdir(mode=0o700)
    into = Ledger(LocalEventStore(output_dir), _SCOPE, actor_id="owner")
    first = import_csv(into, inspected)
    assert first.conflicts == ()
    assert import_csv(into, inspected) == first
    assert len(into.entries()) == 1
    assert into.entries()[0].request == record


def test_corrected_balance_export_reimports_as_the_same_effective_entry(tmp_path: Path) -> None:
    from alveo.finance.csv import export_csv, import_csv, inspect_csv
    from alveo.finance.ledger import CorrectionRequest, Ledger, TransactionRequest

    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    initial = TransactionRequest(
        source_ref="first",
        date=date(2026, 12, 31),
        currency="USD",
        amount_minor=193,
        account="cash",
        direction="expense",
    )
    original = ledger.record(initial, "initial")
    corrected = ledger.correct(
        CorrectionRequest.model_validate(
            initial.model_dump()
            | {
                "source_ref": "amended",
                "amount_minor": 139,
                "target_entry_id": original.entry_id,
                "reason": "Correct transposed digits",
            }
        ),
        "correction",
    )
    preview = inspect_csv(export_csv(ledger.entries()))
    imported = import_csv(ledger, preview)
    assert imported.conflicts == ()
    assert imported.receipts == (corrected,)
    assert import_csv(ledger, preview) == imported
    assert [entry.receipt for entry in ledger.audit()] == [original, corrected]


def test_inspection_reports_invalid_date_and_currency_without_mutating_ledger(
    tmp_path: Path,
) -> None:
    from alveo.finance.csv import CsvError, import_csv, inspect_csv
    from alveo.finance.ledger import Ledger

    payload = _HEADER + (
        "transaction,bad-date,2026-02-29,USD,123,cash,expense,,,\r\n"
        "transaction,bad-currency,2026-12-01,ZZZ,123,cash,expense,,,\r\n"
        "transaction,good,2026-12-01,USD,123,cash,expense,,,\r\n"
    )
    preview = inspect_csv(payload.encode())
    assert [(issue.row, issue.field) for issue in preview.issues] == [(3, "date"), (4, "currency")]
    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    with pytest.raises(CsvError, match="invalid rows"):
        import_csv(ledger, preview)
    assert ledger.entries() == ()


def test_csv_records_auditable_conflict_and_keeps_unrelated_rows(tmp_path: Path) -> None:
    from alveo.finance.csv import import_csv, inspect_csv
    from alveo.finance.ledger import Ledger, TransactionRequest

    store = LocalEventStore(tmp_path)
    ledger = Ledger(store, _SCOPE, actor_id="owner")
    ledger.record(
        TransactionRequest(
            source_ref="existing",
            date=date(2026, 12, 4),
            currency="USD",
            amount_minor=200,
            account="cash",
            direction="expense",
        ),
        "original",
    )
    csv = _HEADER + (
        "transaction,existing,2026-12-04,USD,100,cash,expense,,,\r\n"
        "transaction,new,2026-12-05,USD,300,cash,expense,,,\r\n"
    )
    result = import_csv(ledger, inspect_csv(csv.encode()))
    assert [issue.row for issue in result.conflicts] == [3]
    assert len(result.receipts) == 1
    evidence = store.get_event(_SCOPE, result.import_id)
    assert evidence is not None
    assert evidence.kind == "finance.csv-import-reviewed"
    assert '"row":3' in evidence.payload_json
    assert ledger.reconcile()[0].amount_minor == -500


def test_csv_transfer_requires_confirmation_for_the_reviewed_input(tmp_path: Path) -> None:
    from alveo.finance.csv import CsvTransferApproval, import_csv, inspect_csv
    from alveo.finance.ledger import ConfirmationRequired, Ledger

    ledger = Ledger(LocalEventStore(tmp_path), _SCOPE, actor_id="owner")
    payload = _HEADER + "transfer,transfer,2026-12-01,USD,100,,,cash,savings,\r\n"
    inspection = inspect_csv(payload.encode())
    revised = inspect_csv(payload.replace(",100,", ",200,").encode())
    approval = CsvTransferApproval.for_inspection(inspection)
    with pytest.raises(ConfirmationRequired):
        import_csv(ledger, inspection)
    with pytest.raises(ConfirmationRequired):
        import_csv(ledger, revised, approval=approval)
    assert ledger.entries() == ()
    result = import_csv(ledger, inspection, approval=approval)
    assert len(result.receipts) == 1
    assert [posting.amount_minor for posting in ledger.entries()[0].postings] == [-100, 100]


def test_oversized_csv_is_rejected_before_parsing() -> None:
    from alveo.finance.csv import CsvError, inspect_csv

    with pytest.raises(CsvError, match="size limit"):
        inspect_csv(b"x" * (1024 * 1024 + 1))
