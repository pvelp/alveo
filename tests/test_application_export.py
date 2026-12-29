"""One synthetic application export, read only from an explicitly selected file."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from alveo.bootstrap.professions import Record
from alveo.domain import deliverables
from alveo.orchestration import application_export as export

PRODUCER = (
    Path(__file__).resolve().parents[1] / "specs/037-business-portfolio/contracts/example_export.py"
)
DATASET = "data-0123456789abcdef01234567"
NOW = datetime(2026, 1, 8, 2, tzinfo=UTC)
SOURCE = "src-0123456789abcdef"
LEAD = "ev-0000000000000001"
AT = "2026-01-02T10:00:00Z"


def test_dataset_is_specific_to_workspace_team_and_channel() -> None:
    scope = export.dataset_id("agency", "sales", "website")
    assert scope == "data-0c139a3540ff27fc7bef9c84"
    assert scope != export.dataset_id("wedding", "sales", "website")
    assert scope != export.dataset_id("agency", "marketing", "website")
    assert scope != export.dataset_id("agency", "sales", "direct")


def produce(root: Path, channel: str = "website", end: str = "2026-01-08") -> Record:
    assert PRODUCER.is_file()
    command = [sys.executable, "-I", str(PRODUCER), "--dataset", DATASET, "--channel", channel]
    if end:
        command.extend(["--end", end])
    result = subprocess.run(
        command,
        cwd=root,
        check=True,
        capture_output=True,
        timeout=10,
    )
    document: Record = json.loads(result.stdout)
    return document


def test_synthetic_producer_covers_the_last_30_complete_utc_days(tmp_path: Path) -> None:
    before = datetime.now(UTC).date()
    document = produce(tmp_path, end="")
    after = datetime.now(UTC).date()
    assert document["end"] in (before.isoformat(), after.isoformat())
    cutoff = datetime.fromisoformat(document["end"]).date()
    assert document["start"] == (cutoff - timedelta(days=30)).isoformat()
    assert document["as_of"] == document["end"] + "T00:00:00Z"


def test_synthetic_producer_reports_only_committed_activity(tmp_path: Path) -> None:
    document = produce(tmp_path, "referral")
    assert document == produce(tmp_path, "referral")
    assert document["end"] == "2026-01-08"
    assert document["dataset"] == DATASET
    assert document["source"] != produce(tmp_path)["source"]
    assert document["completeness"] == {"funnel": "complete", "cash": {"EUR": "complete"}}
    rows = document["events"]
    assert {row["channel"] for row in rows} == {"referral"}
    leads = {row["id"] for row in rows if row["kind"] == "lead"}
    sales = [row for row in rows if row["kind"] == "sale"]
    assert len(leads) == 3
    assert len(sales) == 3 and len({row["id"] for row in sales}) == 2
    assert len({row["lead"] for row in sales} & leads) == 2
    assert sorted((r["kind"], r["minor"]) for r in rows if "minor" in r) == [
        ("receipt", 10_000),
        ("refund", 2_000),
    ]
    result = read(tmp_path, document, channel="referral")
    assert result["duplicates"] == 1
    assert len(result["events"]) == 7
    assert sorted(e["value"] for e in result["events"] if e["currency"]) == ["100.00", "20.00"]


def event(index: int, kind: str, **fields: object) -> Record:
    return dict(id=f"ev-{index:016x}", time=AT, channel="website", kind=kind, **fields)


def snapshot(*events: Record) -> Record:
    return dict(
        version=1,
        dataset=DATASET,
        source=SOURCE,
        start="2026-01-01",
        end="2026-01-08",
        as_of="2026-01-08T02:00:00Z",
        completeness=dict(funnel="complete", cash={"USD": "complete", "EUR": "complete"}),
        events=list(events),
    )


def read(root: Path, document: object, *, channel: str = "website") -> Record:
    raw = document if isinstance(document, bytes) else json.dumps(document).encode()
    (root / "selected.json").write_bytes(raw)
    return export.read_export(root, "selected.json", dataset=DATASET, channel=channel, now=NOW)


def test_original_bytes_pinned_and_only_normalized_fields_returned(tmp_path: Path) -> None:
    raw = b"\xef\xbb\xbf" + json.dumps(snapshot(event(1, "lead")), indent=2).encode() + b"\r\n"
    name = "Reports/Daily Feed.JSON"
    (tmp_path / "Reports").mkdir()
    (tmp_path / name).write_bytes(raw)
    assert export.read_export(tmp_path, name, dataset=DATASET, channel="website", now=NOW) == {
        "dataset": DATASET,
        "source": SOURCE,
        "start": "2026-01-01",
        "end": "2026-01-08",
        "as_of": "2026-01-08T02:00:00Z",
        "funnel": True,
        "currencies": ["EUR", "USD"],
        "duplicates": 0,
        "sha256": sha256(raw).hexdigest(),
        "events": [
            {
                "id": "7a8aab3962f172de9b495285626fda17ad41851a8fcc449ff5f279f9c5f6a426",
                "kind": "lead",
                "time": AT,
                "subject": "",
                "value": "",
                "currency": "",
            }
        ],
    }


def test_links_and_transfers_are_order_independent_and_scoped(tmp_path: Path) -> None:
    amount = 99_999_999_999_999
    doc = snapshot(
        event(3, "sale", lead=LEAD),
        event(2, "qualified", lead=LEAD),
        event(1, "lead"),
        event(4, "receipt", currency="EUR", minor=amount),
        event(5, "receipt", currency="EUR", minor=amount),
        event(6, "refund", currency="USD", minor=1),
        event(3, "sale", lead=LEAD),
    )
    doc["events"][2]["time"] = "2026-01-01T00:00:00Z"
    doc["events"][5]["time"] = "2026-01-07T23:59:59Z"
    batch = read(tmp_path, doc)
    assert batch["duplicates"] == 1
    rows = batch["events"]
    lead = next(r["id"] for r in rows if r["kind"] == "lead")
    assert [r["subject"] for r in rows if r["subject"]] == [lead, lead]
    assert sorted(r["value"] for r in rows if r["value"]) == [
        "0.01",
        "999999999999.99",
        "999999999999.99",
    ]
    assert len(rows) == 6 and rows == sorted(rows, key=lambda row: row["id"])
    doc["events"].reverse()
    assert read(tmp_path, doc)["events"] == rows
    doc["source"] = "src-ffffffffffffffff"
    other = read(tmp_path, doc)["events"]
    assert {r["id"] for r in rows}.isdisjoint(r["id"] for r in other)
    assert "ev-" not in json.dumps(batch)


def test_file_and_retry_limits_are_inclusive(tmp_path: Path) -> None:
    doc = snapshot(*[event(1, "lead")] * 1000)
    raw = json.dumps(doc).encode().ljust(1024 * 1024)
    assert read(tmp_path, raw)["duplicates"] == 999
    with pytest.raises(ValueError):
        read(tmp_path, raw + b" ")
    doc["events"].append(event(1, "lead"))
    with pytest.raises(ValueError):
        read(tmp_path, doc)


@pytest.mark.parametrize(
    "coverage, funnel, currencies",
    [
        ({"funnel": "complete"}, True, []),
        ({"cash": {"RUB": "complete", "GBP": "complete"}}, False, ["GBP", "RUB"]),
    ],
)
def test_empty_but_complete_groups_are_valid(
    tmp_path: Path, coverage: Record, funnel: bool, currencies: list[str]
) -> None:
    doc = dict(snapshot(), completeness=coverage, as_of="2026-01-08T00:00:00Z")
    result = read(tmp_path, doc)
    assert result["events"] == []
    assert result["funnel"] is funnel and result["currencies"] == currencies


@pytest.mark.parametrize(
    "fields",
    [
        dict(version=True),
        dict(version=1.0),
        dict(version=2),
        dict(customer="customer@example.test"),
        dict(dataset="data-" + "0" * 24),
        dict(source="src-ABCDEF0123456789"),
        dict(source="customer@example.test"),
        dict(source=[]),
        dict(start="20260101"),
        dict(start="2026-01-08"),
        dict(start=None),
        dict(end="2026-01-09"),
        dict(end="2025-02-29"),
        dict(as_of="2026-01-07T23:59:59Z"),
        dict(as_of="2026-01-08T02:00:01Z"),
        dict(as_of="2026-01-08T00:00:00+00:00"),
        dict(as_of="2026-01-08T00:00:00.000Z"),
        dict(completeness={}),
        dict(completeness={"funnel": True}),
        dict(completeness={"cash": {}}),
        dict(completeness={"cash": None}),
        dict(completeness={"cash": {"EUR": "partial"}}),
        dict(completeness={"cash": {"CAD": "complete"}}),
        dict(completeness={"cash": {"EUR": "complete"}, "funnel": "partial"}),
        dict(completeness={"funnel": "complete", "name": "customer@example.test"}),
        dict(events={}),
        dict(events=[None]),
    ],
)
def test_invalid_scope_coverage_or_range_fails_closed(tmp_path: Path, fields: Record) -> None:
    with pytest.raises(ValueError) as error:
        read(tmp_path, dict(snapshot(), **fields))
    assert "customer" not in str(error.value)


@pytest.mark.parametrize(
    "row",
    [
        dict(event(2, "lead"), id="booking-12"),
        dict(event(2, "lead"), id=["ev-0000000000000002"]),
        dict(event(2, "lead"), channel="email"),
        dict(event(2, "lead"), kind=[]),
        dict(event(2, "lead"), time="2025-12-31T23:59:59Z"),
        dict(event(2, "lead"), time="2026-01-08T00:00:00Z"),
        dict(event(2, "lead"), time="2026-01-02 10:00:00Z"),
        dict(event(2, "lead"), time="2026-01-02T10:00Z"),
        dict(event(2, "lead"), time="2026-01-02T24:00:00Z"),
        event(2, "lead", name="customer@example.test"),
        event(2, "lead", lead=LEAD),
        event(2, "expense", currency="EUR", minor=2),
        event(2, "sale"),
        event(2, "sale", lead=LEAD, currency="EUR"),
        event(2, "sale", lead="ev-0000000000000002"),
        event(2, "qualified", lead="ev-ffffffffffffffff"),
        dict(event(2, "sale", lead=LEAD), time="2026-01-02T09:59:59Z"),
        event(1, "receipt", currency="EUR", minor=1),
        event(2, "receipt", currency="GBP", minor=1),
        event(2, "receipt", currency="EUR"),
        event(2, "refund", minor=100),
        event(2, "refund", currency="EUR", minor=100, lead=LEAD),
        *[event(2, "receipt", currency="EUR", minor=v) for v in (0, -1, 10**14, True, 1.0, "1")],
    ],
)
def test_invalid_last_event_rejects_the_snapshot(tmp_path: Path, row: Record) -> None:
    with pytest.raises(ValueError) as error:
        read(tmp_path, snapshot(event(1, "lead"), row))
    assert "customer" not in str(error.value) and LEAD not in str(error.value)


def test_declared_groups_and_known_destination_are_required(tmp_path: Path) -> None:
    for unsupported in ("new", "all", ""):
        with pytest.raises(ValueError):
            read(tmp_path, snapshot(), channel=unsupported)
    for coverage, row in [
        ({"funnel": "complete"}, event(1, "receipt", currency="USD", minor=5)),
        ({"cash": {"USD": "complete"}}, event(1, "lead")),
    ]:
        with pytest.raises(ValueError):
            read(tmp_path, dict(snapshot(row), completeness=coverage))


def test_strict_json_at_every_depth(tmp_path: Path) -> None:
    raw = json.dumps(snapshot(event(1, "lead"))).encode()
    for name in (b'"version": 1', b'"USD": "complete"', b'"kind": "lead"'):
        with pytest.raises(ValueError):
            read(tmp_path, raw.replace(name, name + b", " + name))
    for invalid in (
        raw + b" // customer",
        raw + b"\xff",
        b"\xef\xbb\xbf" * 2 + raw,
        b"[" * 2000 + b"]" * 2000,
        b"[]",
        b"null",
        b"",
        raw.replace(b'"version": 1', b'"version": NaN'),
        raw.replace(b'"version": 1', b'"version": 1e500'),
    ):
        with pytest.raises(ValueError) as error:
            read(tmp_path, invalid)
        assert "customer" not in str(error.value)


@pytest.mark.parametrize(
    "name",
    [
        "/feed.json",
        "../feed.json",
        "data/../feed.json",
        "data//feed.json",
        "data/./feed.json",
        "data\\feed.json",
        "https://example.test/data.json",
        "data.json/",
        "feed.zip",
        ".private/feed.json",
        "data/.feed.json",
        "node_modules/feed.json",
        "data.json\x00",
        "customer@example.test.json",
        "sEcREts/feed.json",
        "private-key.json",
        "api.key.json",
        "credentials-2026.json",
        "id_ed25519.json",
        "ｓｅｃｒｅｔｓ.json",
        "auth.json",
        "keys.json",
        "prod.env.json",
        "accessToken.json",
        "vault/feed.json",
        "id_dsa.json",
        "service-account.json",
        "exchange-authority.json",
        "netrc/export.json",
        "glpat-XYZ0987654.json",
        "archive.zip.json",
        "wallet.json",
        "feed.p8.json",
        "ｎｏｄｅ＿ｍｏｄｕｌｅｓ/feed.json",
        "a" * 260 + ".json",
    ],
)
def test_unsafe_selection_stops_before_reading(
    tmp_path: Path, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object) -> None:
        pytest.fail("Unsafe name reached the file reader")

    monkeypatch.setattr(deliverables, "_read", forbidden)
    with pytest.raises(ValueError) as error:
        export.read_export(tmp_path, name, dataset=DATASET, channel="website", now=NOW)
    assert name not in str(error.value)


@pytest.mark.parametrize("kind", ["file", "parent", "hard", "directory", "fifo", "missing"])
def test_links_or_non_regular_files_are_rejected(tmp_path: Path, kind: str) -> None:
    root = tmp_path / "project"
    root.mkdir()
    target = tmp_path / "outside.json"
    target.write_text(json.dumps(snapshot()))
    selected = root / "outside.json"
    if kind == "file":
        selected.symlink_to(target)
    elif kind == "parent":
        (root / "alias").symlink_to(tmp_path, target_is_directory=True)
        selected = root / "alias" / target.name
    elif kind == "hard":
        os.link(target, selected)
    elif kind == "directory":
        selected.mkdir()
    elif kind == "fifo":
        os.mkfifo(selected)
    with pytest.raises(ValueError) as error:
        export.read_export(
            root, str(selected.relative_to(root)), dataset=DATASET, channel="website", now=NOW
        )
    assert target.name not in str(error.value)


def test_history_validation_accepts_only_canonical_snapshots(tmp_path: Path) -> None:
    batch = read(
        tmp_path,
        snapshot(
            event(1, "lead"),
            event(2, "sale", lead=LEAD),
            event(3, "receipt", currency="EUR", minor=100),
        ),
    )
    export.validate_snapshot(batch, dataset=DATASET, now=NOW)
    del batch["duplicates"], batch["sha256"]
    export.validate_snapshot(batch, dataset=DATASET, now=NOW)
    events = batch["events"]
    for change in (
        dict(duplicates=True),
        dict(duplicates=-1),
        dict(duplicates=998),
        dict(sha256=LEAD),
        dict(source="foreign"),
        dict(dataset="data-" + "0" * 24),
        dict(path="outside.json"),
        dict(as_of="2026-01-07T14:00:00Z"),
        dict(funnel=1),
        dict(funnel=False),
        dict(currencies=["USD", "EUR"]),
        dict(currencies=["EUR", "EUR"]),
        dict(currencies=["EUR", "XYZ"]),
        dict(events=events[::-1]),
        dict(events=[events[0]] * 2),
    ):
        with pytest.raises(ValueError):
            export.validate_snapshot(dict(batch, **change), dataset=DATASET, now=NOW)
    for kind, change in (
        ("lead", dict(id=LEAD)),
        ("lead", dict(subject="a" * 64)),
        ("lead", dict(value="0.00")),
        ("sale", dict(subject="b" * 64)),
        ("sale", dict(time="2026-01-02T09:59:59Z")),
        ("sale", dict(kind="other")),
        ("sale", dict(currency="USD")),
        ("receipt", dict(customer="customer@example.test")),
        ("receipt", dict(currency="GBP")),
        ("receipt", dict(subject=False)),
        ("receipt", dict(value="1")),
        ("receipt", dict(value="01.00")),
        ("receipt", dict(value="0.00")),
        ("receipt", dict(value="1000000000000.00")),
    ):
        changed = [dict(row, **change) if row["kind"] == kind else row for row in events]
        with pytest.raises(ValueError):
            export.validate_snapshot(dict(batch, events=changed), dataset=DATASET, now=NOW)
