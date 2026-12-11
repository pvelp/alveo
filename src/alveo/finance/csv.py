"""Versioned, bounded CSV interchange for effective local ledger entries."""

import csv
import io
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from pydantic import ValidationError

from alveo.storage import JsonValue

from .ledger import (
    ConfirmationRequired,
    Entry,
    Ledger,
    LedgerConflict,
    LedgerError,
    Receipt,
    TransactionRequest,
    TransferApproval,
    TransferRequest,
    _digest,
)

_VERSION = "alveo-finance-v1"
_LEGACY_VERSION = "agentfactory-finance-v1"
_COLUMNS = (
    "kind",
    "source_ref",
    "date",
    "currency",
    "amount_minor",
    "account",
    "direction",
    "from_account",
    "to_account",
    "description",
)
_MAX_BYTES = 1024 * 1024
_MAX_ROWS = 1000
_FORMULA_PREFIXES = ("=", "+", "-", "@", "＝", "＋", "－", "＠")


class CsvError(LedgerError):
    """The CSV document cannot be inspected or imported safely."""


@dataclass(frozen=True, slots=True)
class CsvIssue:
    row: int
    field: str
    code: str


@dataclass(frozen=True, slots=True)
class CsvRow:
    number: int
    request: TransactionRequest | TransferRequest


@dataclass(frozen=True, slots=True)
class CsvInspection:
    rows: tuple[CsvRow, ...]
    issues: tuple[CsvIssue, ...]

    @property
    def digest(self) -> str:
        return _digest(
            [
                {
                    "row": row.number,
                    "kind": type(row.request).__name__,
                    "request": row.request.model_dump(mode="json"),
                }
                for row in self.rows
            ]
        )


@dataclass(frozen=True, slots=True)
class CsvTransferApproval:
    digest: str

    @classmethod
    def for_inspection(cls, inspection: CsvInspection) -> Self:
        """Bind confirmation to the exact normalized CSV preview."""
        return cls(inspection.digest)


@dataclass(frozen=True, slots=True)
class CsvImportReceipt:
    import_id: str
    receipts: tuple[Receipt, ...]
    conflicts: tuple[CsvIssue, ...]


def _escaped(value: str) -> str:
    if value.startswith(("'", "\t", "\r", "\n")) or value.lstrip().startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _unescaped(value: str) -> str:
    if value.startswith("'") and _escaped(value[1:]) == value:
        return value[1:]
    return value


def _parse_row(number: int, fields: list[str]) -> CsvRow | CsvIssue:
    if len(fields) != len(_COLUMNS):
        return CsvIssue(number, "row", "wrong-column-count")
    cells = dict(zip(_COLUMNS, fields, strict=True))
    amount = cells["amount_minor"]
    if re.fullmatch(r"[1-9][0-9]{0,18}", amount) is None:
        return CsvIssue(number, "amount_minor", "invalid-minor-units")
    input_fields: dict[str, object] = {
        "source_ref": _unescaped(cells["source_ref"]),
        "date": cells["date"],
        "currency": cells["currency"],
        "amount_minor": int(amount),
        "description": _unescaped(cells["description"]),
    }
    try:
        if cells["kind"] == "transaction":
            if cells["from_account"] or cells["to_account"]:
                return CsvIssue(number, "kind", "mixed-transaction-and-transfer-fields")
            return CsvRow(
                number,
                TransactionRequest.model_validate(
                    {
                        **input_fields,
                        "account": cells["account"],
                        "direction": cells["direction"],
                    }
                ),
            )
        if cells["kind"] == "transfer":
            if cells["account"] or cells["direction"]:
                return CsvIssue(number, "kind", "mixed-transaction-and-transfer-fields")
            return CsvRow(
                number,
                TransferRequest.model_validate(
                    {
                        **input_fields,
                        "from_account": cells["from_account"],
                        "to_account": cells["to_account"],
                    }
                ),
            )
        return CsvIssue(number, "kind", "unsupported-entry-kind")
    except ValidationError as invalid:
        first_issue = invalid.errors(include_url=False, include_context=False, include_input=False)[
            0
        ]
        field = str(first_issue["loc"][0]) if first_issue["loc"] else "row"
        return CsvIssue(number, field, "invalid-field")


def inspect_csv(data: bytes) -> CsvInspection:
    """Validate a versioned UTF-8 document and return a read-only preview."""
    if len(data) > _MAX_BYTES:
        raise CsvError("Finance CSV exceeds the one MiB size limit.")
    rows: list[CsvRow] = []
    issues: list[CsvIssue] = []
    try:
        source = io.StringIO(data.decode("utf-8-sig"), newline="")
        reader = csv.reader(source, strict=True)
        if next(reader, None) not in ([_VERSION], [_LEGACY_VERSION]) or next(reader, None) != list(
            _COLUMNS
        ):
            raise CsvError("Finance CSV requires the v1 version and exact column headings.")
        for number, fields in enumerate(reader, start=3):
            if number - 2 > _MAX_ROWS:
                raise CsvError("Finance CSV exceeds the 1000-row limit.")
            parsed = _parse_row(number, fields)
            if isinstance(parsed, CsvIssue):
                issues.append(parsed)
            else:
                rows.append(parsed)
    except (UnicodeError, csv.Error):
        raise CsvError("Finance CSV is malformed or is not UTF-8.") from None
    return CsvInspection(tuple(rows), tuple(issues))


def import_csv(
    ledger: Ledger, inspection: CsvInspection, *, approval: CsvTransferApproval | None = None
) -> CsvImportReceipt:
    """Apply a validated preview with stable per-row retries and a durable audit receipt."""
    if inspection.issues:
        raise CsvError("Resolve invalid rows before importing the CSV.")
    digest = inspection.digest
    if any(isinstance(row.request, TransferRequest) for row in inspection.rows):
        if approval != CsvTransferApproval(digest):
            raise ConfirmationRequired("Confirm all transfer rows in the exact CSV preview.")

    receipts: list[Receipt] = []
    conflicts: list[CsvIssue] = []
    outcomes: list[JsonValue] = []
    for row in inspection.rows:
        key = f"csv-{digest}-{row.number}"
        try:
            request = row.request
            if isinstance(request, TransferRequest):
                receipt = ledger.transfer(request, TransferApproval.for_request(request), key)
            else:
                receipt = ledger._import_transaction(request, key)
        except LedgerConflict:
            conflicts.append(CsvIssue(row.number, "source_ref", "source-conflict"))
            outcomes.append({"row": row.number, "outcome": "source-conflict"})
        else:
            receipts.append(receipt)
            outcomes.append(
                {"row": row.number, "outcome": "recorded", "entry_id": receipt.entry_id}
            )
    audit = ledger._record_csv_import(digest, {"schema_version": 1, "rows": outcomes})
    return CsvImportReceipt(audit.event_id, tuple(receipts), tuple(conflicts))


def export_csv(entries: Iterable[Entry]) -> bytes:
    """Export a bounded effective ledger snapshot with spreadsheet-safe text cells."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([_VERSION])
    writer.writerow(_COLUMNS)
    for count, entry in enumerate(entries, start=1):
        if count > _MAX_ROWS:
            raise CsvError("Finance CSV exceeds the 1000-row limit.")
        request = entry.request
        if isinstance(request, TransferRequest):
            kind = "transfer"
            account, direction = "", ""
            from_account, to_account = request.from_account, request.to_account
        else:
            kind = "transaction"
            account, direction = request.account, request.direction
            from_account, to_account = "", ""
        writer.writerow(
            [
                kind,
                _escaped(request.source_ref),
                request.date.isoformat(),
                request.currency,
                request.amount_minor,
                account,
                direction,
                from_account,
                to_account,
                _escaped(request.description),
            ]
        )

    data = stream.getvalue().encode("utf-8")
    if len(data) > _MAX_BYTES:
        raise CsvError("Finance CSV exceeds the one MiB size limit.")
    return data
