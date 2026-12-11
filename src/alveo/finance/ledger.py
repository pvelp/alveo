"""Exact minor-unit transactions on the owner-local event journal."""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date as CalendarDate
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from alveo.config.models import ConfigModel, StableId
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
)

type Currency = Literal[
    "AUD",
    "BHD",
    "CAD",
    "CHF",
    "CNY",
    "EUR",
    "GBP",
    "INR",
    "JPY",
    "KRW",
    "KWD",
    "NZD",
    "OMR",
    "SEK",
    "SGD",
    "TND",
    "USD",
]
type MinorUnits = Annotated[int, Field(gt=0, le=2**63 - 1)]
type SourceRef = Annotated[
    str, StringConstraints(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f\x7f]+$")
]
type EntryId = Annotated[str, StringConstraints(pattern=r"^finance-[a-f0-9]{64}$")]

_STREAM = "finance-ledger-v1"
_RECORDED = "finance.transaction-recorded"
_TRANSFERRED = "finance.transfer-recorded"
_CORRECTED = "finance.transaction-corrected"
_ALIAS = "finance.source-replayed"
_MAX_CAS_ATTEMPTS = 8


class LedgerError(ValueError):
    """The ledger operation cannot be performed safely."""


class LedgerConflict(LedgerError):
    """A source, request key or correction conflicts with committed ledger state."""


class LedgerBusy(LedgerError):
    """Concurrent writes exhausted the bounded retry limit."""


class ConfirmationRequired(LedgerError):
    """A transfer requires an owner confirmation bound to the exact request."""


class _PostingRequest(ConfigModel):
    model_config = ConfigDict(revalidate_instances="always")

    source_ref: SourceRef
    date: CalendarDate
    currency: Currency
    amount_minor: MinorUnits
    description: Annotated[str, StringConstraints(max_length=1024)] = ""

    @field_validator("date", mode="before")
    @classmethod
    def parse_date(cls, value: object) -> object:
        if isinstance(value, str):
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
                raise ValueError("Expected a complete calendar date in YYYY-MM-DD format.")
            return CalendarDate.fromisoformat(value)
        return value

    @field_validator("source_ref")
    @classmethod
    def validate_source_ref(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError("Expected a source reference without surrounding whitespace.")
        return value


class _DirectedRequest(_PostingRequest):
    account: StableId
    direction: Literal["income", "expense"]


class TransactionRequest(_DirectedRequest):
    """A confirmed income or expense in positive integer minor units."""


class TransferRequest(_PostingRequest):
    from_account: StableId
    to_account: StableId

    @model_validator(mode="after")
    def check_distinct_accounts(self) -> Self:
        if self.from_account == self.to_account:
            raise ValueError("A transfer requires two distinct accounts.")
        return self


class CorrectionRequest(_DirectedRequest):
    target_entry_id: EntryId
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)]


type PostingRequest = TransactionRequest | TransferRequest | CorrectionRequest

_EVENT_MODELS: dict[str, type[PostingRequest]] = {
    _RECORDED: TransactionRequest,
    _TRANSFERRED: TransferRequest,
    _CORRECTED: CorrectionRequest,
}


@dataclass(frozen=True, slots=True)
class TransferApproval:
    request_digest: str

    @classmethod
    def for_request(cls, request: TransferRequest) -> Self:
        """Bind an explicit owner confirmation to every field of a transfer."""
        validated = TransferRequest.model_validate(request)
        return cls(_digest(validated.model_dump(mode="json")))


@dataclass(frozen=True, slots=True)
class Receipt:
    entry_id: str
    sequence: int
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class Posting:
    account: str
    currency: Currency
    amount_minor: int


@dataclass(frozen=True, slots=True)
class Entry:
    receipt: Receipt
    request: PostingRequest

    @property
    def postings(self) -> tuple[Posting, ...]:
        request = self.request
        if isinstance(request, TransferRequest):
            return (
                Posting(request.from_account, request.currency, -request.amount_minor),
                Posting(request.to_account, request.currency, request.amount_minor),
            )
        amount = request.amount_minor if request.direction == "income" else -request.amount_minor
        return (Posting(request.account, request.currency, amount),)


@dataclass(slots=True)
class _Snapshot:
    head: int
    audit: dict[str, Entry]
    active: dict[str, Entry]
    sources: dict[str, Entry]
    requests: dict[str, Entry]


class Ledger:
    """Store private entries in a scope and directory supplied by the owner."""

    def __init__(self, store: LocalEventStore, scope: ProjectScope, *, actor_id: str) -> None:
        self._store = store
        self._scope = scope
        self._actor_id = actor_id

    def record(self, request: TransactionRequest, idempotency_key: str) -> Receipt:
        return self._save(_RECORDED, TransactionRequest.model_validate(request), idempotency_key)

    def _import_transaction(self, request: TransactionRequest, idempotency_key: str) -> Receipt:
        return self._save(_RECORDED, request, idempotency_key, snapshot_import=True)

    def transfer(
        self, request: TransferRequest, approval: TransferApproval | None, idempotency_key: str
    ) -> Receipt:
        validated = TransferRequest.model_validate(request)
        if approval is None or approval != TransferApproval.for_request(validated):
            raise ConfirmationRequired("Confirm the exact transfer before recording two legs.")
        return self._save(_TRANSFERRED, validated, idempotency_key)

    def correct(self, request: CorrectionRequest, idempotency_key: str) -> Receipt:
        return self._save(_CORRECTED, CorrectionRequest.model_validate(request), idempotency_key)

    def audit(self) -> tuple[Entry, ...]:
        """Include prior versions and corrections in recorded sequence order."""
        return tuple(self._snapshot().audit.values())

    def entries(self) -> tuple[Entry, ...]:
        """Return effective records after applying corrections."""
        return tuple(self._snapshot().active.values())

    def bounded_entries(self, sequence: int, max_events: int) -> tuple[Entry, ...]:
        """Read the effective entries at an inspected head under a finite replay budget."""
        if type(sequence) is not int or sequence < 0:
            raise LedgerError("The ledger snapshot requires a nonnegative sequence.")
        if type(max_events) is not int or not 1 <= max_events <= 10_000:
            raise LedgerError(
                "The ledger snapshot requires a replay budget from 1 to 10000 events."
            )
        return tuple(self._snapshot(sequence=sequence, max_events=max_events).active.values())

    def reconcile(self) -> tuple[Posting, ...]:
        """Sum signed postings independently for each account and currency."""
        return reconcile_entries(self.entries())

    def _save(
        self, kind: str, request: PostingRequest, key: str, *, snapshot_import: bool = False
    ) -> Receipt:
        if (
            not isinstance(key, str)
            or not 1 <= len(key) <= 256
            or key != key.strip()
            or re.search(r"[\x00-\x1f\x7f]", key)
        ):
            raise LedgerError("Supply one stable idempotency key without surrounding whitespace.")
        event_id = "finance-" + _digest(key)
        for _ in range(_MAX_CAS_ATTEMPTS):
            snapshot = self._snapshot()
            existing = snapshot.requests.get(event_id)
            if existing is not None:
                if not _matches(existing.request, request, snapshot_import):
                    raise LedgerConflict("The idempotency key identifies a different operation.")
                return existing.receipt

            duplicate = snapshot.sources.get(request.source_ref)
            if duplicate is not None:
                match_effective = snapshot_import and duplicate.receipt.entry_id in snapshot.active
                if not _matches(duplicate.request, request, match_effective):
                    raise LedgerConflict("The source reference identifies a different operation.")
                event = self._event(event_id, _ALIAS, {"entry_id": duplicate.receipt.entry_id})
            else:
                target_id = None
                if isinstance(request, CorrectionRequest):
                    target_id = request.target_entry_id
                    original = snapshot.active.get(target_id)
                    if original is None or isinstance(original.request, TransferRequest):
                        raise LedgerConflict("A correction requires a current income or expense.")
                event = self._event(event_id, kind, request.model_dump(mode="json"), target_id)
            try:
                saved = self._store.append(self._scope, event, expected_sequence=snapshot.head)
            except (ConcurrentWrite, IdempotencyConflict):
                continue
            return duplicate.receipt if duplicate is not None else _receipt(saved)
        raise LedgerBusy("The journal kept changing. Retry with the same idempotency key.")

    def _record_csv_import(self, digest: str, payload: dict[str, JsonValue]) -> StoredEvent:
        event = EventInput(
            event_id=f"finance-import-{digest}",
            actor_id=self._actor_id,
            kind="finance.csv-import-reviewed",
            correlation_id="finance-csv-v1",
            payload=payload,
        )
        return self._store.append(self._scope, event)

    def _event(
        self,
        event_id: str,
        kind: str,
        payload: dict[str, JsonValue],
        causation_id: str | None = None,
    ) -> EventInput:
        return EventInput(
            event_id=event_id,
            actor_id=self._actor_id,
            kind=kind,
            correlation_id=_STREAM,
            payload=payload,
            causation_id=causation_id,
        )

    def _snapshot(self, *, sequence: int | None = None, max_events: int | None = None) -> _Snapshot:
        head = self._store.head_sequence(self._scope)
        if sequence is not None and sequence > head:
            raise LedgerConflict("The inspected ledger snapshot no longer exists.")
        snapshot = _Snapshot(head if sequence is None else sequence, {}, {}, {}, {})
        cursor = 0
        read_events = 0
        while cursor < snapshot.head:
            limit = 1000 if max_events is None else min(1000, max_events - read_events + 1)
            page = self._store.read_events(
                self._scope, after_sequence=cursor, correlation_id=_STREAM, limit=limit
            )
            if not page:
                break
            for event in page:
                if event.sequence > snapshot.head:
                    return snapshot
                read_events += 1
                if max_events is not None and read_events > max_events:
                    raise LedgerError("The ledger event budget is exhausted.")
                _project(snapshot, event)
            cursor = page[-1].sequence
        return snapshot


def reconcile_entries(entries: Iterable[Entry]) -> tuple[Posting, ...]:
    balances: dict[tuple[str, Currency], int] = defaultdict(int)
    for entry in entries:
        for posting in entry.postings:
            balances[posting.account, posting.currency] += posting.amount_minor
    return tuple(
        Posting(account, currency, amount)
        for (account, currency), amount in sorted(balances.items())
    )


def _project(snapshot: _Snapshot, event: StoredEvent) -> None:
    try:
        if event.kind == _ALIAS:
            alias = json.loads(event.payload_json)
            snapshot.requests[event.event_id] = snapshot.audit[alias["entry_id"]]
            return
        model = _EVENT_MODELS[event.kind]
        request = model.model_validate_json(event.payload_json)
        if request.source_ref in snapshot.sources:
            raise LedgerError("The journal contains multiple events for one transaction source.")
        receipt = _receipt(event)
        entry = Entry(receipt, request)
        if isinstance(request, CorrectionRequest):
            snapshot.active.pop(request.target_entry_id)
        snapshot.audit[receipt.entry_id] = entry
        snapshot.active[receipt.entry_id] = entry
        snapshot.sources[request.source_ref] = entry
        snapshot.requests[receipt.entry_id] = entry
    except (KeyError, TypeError, ValidationError, json.JSONDecodeError):
        raise LedgerError("The journal contains an invalid finance event.") from None


def _matches(
    stored: PostingRequest, request: PostingRequest, allow_effective_correction: bool
) -> bool:
    if allow_effective_correction and isinstance(stored, CorrectionRequest):
        if isinstance(request, TransactionRequest):
            posting = stored.model_dump(exclude={"target_entry_id", "reason"})
            return posting == request.model_dump()
    return stored == request


def _digest(value: JsonValue) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _receipt(event: StoredEvent) -> Receipt:
    return Receipt(event.event_id, event.sequence, datetime.fromisoformat(event.created_at))
