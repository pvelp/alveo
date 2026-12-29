"""Read a single local application snapshot without retaining paths or external event IDs."""

import re
from datetime import date, datetime, timedelta
from pathlib import Path
from unicodedata import normalize

from alveo.bootstrap.discovery import _safe_relative
from alveo.bootstrap.inventory import _sensitive
from alveo.bootstrap.professions import Record, digest, line
from alveo.config.loader import decode_document
from alveo.domain import deliverables
from alveo.knowledge.company_intake import _safe

_PRIVATE = re.compile(
    r"keychain|keyring|passphrase|service[ ._-]?account|id[ ._-]?(?:rsa|ed25519|ecdsa|dsa)|"
    r"(?:^|[ ._-])(?:env|keys?|private|auth|authority|oauth2?|vault|cookies?|sessions?)(?:$|[ ._-])"
)
_COMMON = {"source", "dataset", "start", "end", "as_of", "events"}
_BATCH = _COMMON | {"funnel", "currencies"}
_EVENT = {"id", "kind", "time", "subject", "currency", "value"}
_WIRE = {"id", "kind", "time", "channel"}
_MAX_EVENTS = 1000


def dataset_id(workspace: str, project: str, channel: str) -> str:
    return "data-" + digest(["application-v1", workspace, project, channel])[:24]


def _selection(path: str) -> None:
    from alveo.providers.runtimes.code_contract import _EXTRA_CREDENTIAL, _project_path

    relative = _safe_relative(line(path))
    if relative.as_posix() != path or relative.suffix.lower() != ".json":
        raise ValueError("Select one project-relative JSON file.")
    for part in relative.parts:
        name = normalize("NFKC", part).casefold()
        if (
            name.startswith((".", "~"))
            or name.endswith((".", " "))
            or len(part.encode()) > 255
            or _safe(part) != part
            or _sensitive(name)
            or _PRIVATE.search(name)
            or _EXTRA_CREDENTIAL.search(name)
            or any(c in name for c in "/\\:%@")
            or not _project_path(_safe_relative(name))
        ):
            raise ValueError("Select a visible, non-sensitive application export.")


def _matches(pattern: str, value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _instant(value: str) -> datetime:
    if _matches(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("Use exact UTC seconds for the production time and each event.")


def _day(value: str) -> date:
    if isinstance(value, str):
        try:
            day = date.fromisoformat(value)
            if day.isoformat() == value:
                return day
        except ValueError:
            pass
    raise ValueError("Use YYYY-MM-DD for both coverage dates.")


def _validate_events(batch: Record, start: date, end: date) -> None:
    leads: dict[str, str] = {}
    previous = ""
    for row in batch["events"]:
        if (
            not isinstance(row, dict)
            or row.keys() != _EVENT
            or not all(isinstance(v, str) for v in row.values())
            or not _matches("[0-9a-f]{64}", row["id"])
            or row["id"] <= previous
            or not start <= _instant(row["time"]).date() < end
        ):
            raise ValueError("Check normalized event identities and coverage dates.")
        previous = row["id"]
        kind, subject, value = row["kind"], row["subject"], row["value"]
        if kind in ("receipt", "refund"):
            if (
                subject
                or row["currency"] not in batch["currencies"]
                or not _matches(r"(?:0|[1-9][0-9]{0,11})\.[0-9]{2}", value)
                or value == "0.00"
            ):
                raise ValueError("Check transfer amounts and declared currencies.")
        elif (
            not batch["funnel"]
            or kind not in ("lead", "qualified", "sale")
            or value
            or row["currency"]
        ):
            raise ValueError("Check funnel coverage and stage fields.")
        elif kind == "lead":
            if subject:
                raise ValueError("A new lead cannot reference another lead.")
            leads[row["id"]] = row["time"]

    # Input order carries no meaning. UTC timestamps have one fixed representation.
    for row in batch["events"]:
        if row["kind"] in ("qualified", "sale"):
            acquired = leads.get(row["subject"])
            if acquired is None or acquired > row["time"]:
                raise ValueError("Link each transition to a lead acquired by that time.")


def validate_snapshot(batch: Record, *, dataset: str, now: datetime) -> None:
    """Check a normalized cumulative snapshot at intake or during journal replay."""
    from alveo.orchestration.business_reports import _CURRENCIES

    if (
        not isinstance(batch, dict)
        or not _BATCH <= batch.keys() <= _BATCH | {"duplicates", "sha256"}
        or not _matches("data-[0-9a-f]{24}", dataset)
        or batch["dataset"] != dataset
        or not _matches("src-[0-9a-f]{16}", batch["source"])
        or ("sha256" in batch and not _matches("[0-9a-f]{64}", batch["sha256"]))
    ):
        raise ValueError("Check the application source, dataset and snapshot fields.")
    start, end = _day(batch["start"]), _day(batch["end"])
    as_of = _instant(batch["as_of"])
    if now.utcoffset() != timedelta(0) or not start < end <= as_of.date() or as_of > now:
        raise ValueError("Cover complete UTC days before or at the production cutoff.")
    codes = batch["currencies"]
    if (
        type(batch["funnel"]) is not bool
        or not isinstance(codes, list)
        or not (batch["funnel"] or codes)
        or codes != sorted(code for code in _CURRENCIES if code in codes)
    ):
        raise ValueError("Declare complete funnel or supported currency coverage.")
    duplicates = batch.get("duplicates", 0)
    if (
        not isinstance(batch["events"], list)
        or type(duplicates) is not int
        or not 0 <= duplicates <= _MAX_EVENTS - len(batch["events"])
        or (duplicates and not batch["events"])
    ):
        raise ValueError("Supply at most 1,000 events including retries.")
    _validate_events(batch, start, end)


def _event(row: Record, dataset: str, source: str, channel: str) -> Record:
    def identity(value: object) -> str:
        if not _matches("ev-[0-9a-f]{16}", value):
            raise ValueError("Use opaque event identifiers.")
        return digest([dataset, source, value])

    if not isinstance(row, dict) or row.get("channel") != channel or not _WIRE <= row.keys():
        raise ValueError("Supply events for the selected channel.")
    kind = row["kind"]
    subject = currency = value = ""
    if kind in ("receipt", "refund") and row.keys() == _WIRE | {"minor", "currency"}:
        minor = row["minor"]
        if type(minor) is not int or not 1 <= minor <= 99_999_999_999_999:
            raise ValueError("Use positive integer amounts in minor units.")
        value = f"{minor // 100}.{minor % 100:02d}"
        currency = row["currency"]
    elif kind in ("qualified", "sale") and row.keys() == _WIRE | {"lead"}:
        subject = identity(row["lead"])
    elif kind != "lead" or row.keys() != _WIRE:
        raise ValueError("Use only the required fields for each event kind.")
    return dict(
        id=identity(row["id"]),
        kind=kind,
        time=row["time"],
        subject=subject,
        currency=currency,
        value=value,
    )


def read_export(root: Path, path: str, *, dataset: str, channel: str, now: datetime) -> Record:
    """Read exactly the selected bytes and validate the full file before returning any rows."""
    from alveo.orchestration.business_reports import _CHANNELS

    if channel not in _CHANNELS or not _matches("data-[0-9a-f]{24}", dataset):
        raise ValueError("Select a known channel and dataset.")
    _selection(path)
    try:
        pin, text = deliverables._read(root, path)
        # The file reader already consumed the optional UTF-8 byte order mark.
        if text.startswith("\ufeff"):
            raise ValueError("Unexpected second byte order mark.")
        doc = decode_document(text.encode(), as_json=True)
    except (ValueError, RecursionError):
        raise ValueError("Select one readable, unambiguous JSON export up to 1 MiB.") from None
    if (
        not isinstance(doc, dict)
        or doc.keys() != _COMMON | {"version", "completeness"}
        or type(doc["version"]) is not int
        or doc["version"] != 1
        or doc["dataset"] != dataset
        or not _matches("src-[0-9a-f]{16}", doc["source"])
        or not isinstance(doc["events"], list)
        or len(doc["events"]) > _MAX_EVENTS
    ):
        raise ValueError("Use a version 1 export for this dataset with at most 1,000 events.")
    coverage = doc["completeness"]
    if not isinstance(coverage, dict) or not coverage.keys() <= {"funnel", "cash"}:
        raise ValueError("Declare funnel or cash coverage.")
    cash = coverage.get("cash", {})
    if (
        coverage.get("funnel", "complete") != "complete"
        or not isinstance(cash, dict)
        or ("cash" in coverage and not cash)
        or any(status != "complete" for status in cash.values())
    ):
        raise ValueError("Export complete groups only.")
    events: dict[str, Record] = {}
    for raw in doc["events"]:
        row = _event(raw, dataset, doc["source"], channel)
        if events.setdefault(row["id"], row) != row:
            raise ValueError("An event ID has conflicting content in this snapshot.")
    batch = {
        **{key: doc[key] for key in _COMMON},
        "funnel": "funnel" in coverage,
        "currencies": sorted(cash),
        "duplicates": len(doc["events"]) - len(events),
        "sha256": pin["sha256"],
        "events": [events[key] for key in sorted(events)],
    }
    validate_snapshot(batch, dataset=dataset, now=now)
    return batch
