"""One project export enters the real workspace transaction and nowhere else."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from alveo.bootstrap.universal import workspace

SOURCE = "src-0123456789abcdef"
CHANNEL = "website"
PROJECT = "sales"
IMPORT = dict(
    action="company-work",
    command="business-import",
    project=PROJECT,
    channel=CHANNEL,
    path="orders.json",
)
CORRECT = dict(IMPORT, command="business-correct")
DISABLE = dict(action="company-work", command="business-disable", source=SOURCE)
EXCLUDE = dict(DISABLE, command="business-exclude")
VIEW = dict(action="company-view", room="business", project=PROJECT, channel=CHANNEL, period="7")
MANUAL = dict(
    action="company-work",
    command="business-record",
    project=PROJECT,
    channel=CHANNEL,
    id="entry-0000000000000001",
    kind="receipt",
    currency="EUR",
    value="99.00",
    subject="",
)
DAY = datetime.now(UTC).date()


def day(i):
    return (DAY - timedelta(days=i)).isoformat()


def save(root, request):
    preview = workspace(root, request)
    assert preview["state"] == "preview", preview
    actual = workspace(root, request, preview["digest"])
    assert actual["state"] == "saved" and actual["changed"]
    return actual


def report(root, **filters):
    return workspace(root, dict(VIEW, **filters))["reports"]


def initialize(root):
    root.mkdir()
    save(root, dict(action="company", idea="Wedding Hub", teams=["sales", "video", "website"]))
    return root


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return initialize(tmp_path / "demo")


def event(number, kind, age, **more):
    return dict(
        id=f"ev-{number:016x}", kind=kind, time=day(age) + "T08:00:00Z", channel=CHANNEL, **more
    )


def sample(root):
    lead = event(1, "lead", 5)
    return dict(
        version=1,
        source=SOURCE,
        dataset=report(root)["dataset"],
        start=day(30),
        end=day(1),
        as_of=day(1) + "T00:01:00Z",
        completeness={"funnel": "complete", "cash": {"EUR": "complete"}},
        events=[
            lead,
            event(2, "sale", 3, lead=lead["id"]),
            event(3, "receipt", 2, minor=10000, currency="EUR"),
            event(4, "refund", 2, minor=2000, currency="EUR"),
        ],
    )


def put(root, snap):
    (root / "orders.json").write_text(json.dumps(snap))


def journal(root):
    return root.parent / ".alveo-workspaces-v1.json"


def test_preview_reload_replay_and_identical_transfers(project):
    batch = sample(project)
    batch["events"].extend(
        [event(5, "receipt", 2, minor=10000, currency="EUR"), batch["events"][0]]
    )
    put(project, batch)
    before = journal(project).read_bytes()
    proposal = workspace(project, IMPORT)
    assert proposal["result"]["counts"] == dict(added=5, corrected=0, duplicates=1, conflicts=0)
    assert proposal["result"]["projected"]["money"][0]["net"] == "180.00"
    assert journal(project).read_bytes() == before
    saved = save(project, IMPORT)
    result = report(project)
    assert result["money"][0]["net"] == "180.00"
    assert result["funnel"]["conversion_rate"] is None
    assert result["metrics"]["funnel"]["status"] == "stale"
    assert result["sources"][0]["as_of"] == batch["as_of"]
    assert result["sources"][0]["accepted"] == day(0)
    assert result["sources"][0]["history"][0]["added"] == 5
    after = journal(project).read_bytes()
    assert after != before
    public = json.dumps([proposal, saved, result, workspace(project, {"action": "status"})])
    assert "business_imports" not in public
    for secret in (b"ev-0000000000000001", b"orders.json", b'"minor":', b'"completeness":'):
        assert secret not in after and secret not in public.encode()
    batch["events"].reverse()
    put(project, batch)
    replay = workspace(project, IMPORT)
    assert replay["state"] == "observed" and not replay["changed"] and "digest" not in replay
    assert replay["result"]["counts"]["duplicates"] == 6
    assert journal(project).read_bytes() == after


def test_full_snapshot_extension_correction_with_history(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    updated = dict(batch, end=day(0), as_of=day(0) + "T00:00:00Z")
    updated["events"].append(event(5, "lead", 1))
    put(project, updated)
    preview = workspace(project, IMPORT)
    assert preview["result"]["counts"] == dict(added=1, corrected=0, duplicates=4, conflicts=0)
    save(project, IMPORT)
    assert report(project)["funnel"]["conversion_rate"] == 0.5
    assert report(project)["metrics"]["funnel"]["status"] == "complete"
    assert report(project)["money"][0]["net"] == "80.00"
    assert len(report(project)["sources"][0]["history"]) == 2


def test_changed_event_requires_explicit_correction_and_retains_prior_amount(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    before = journal(project).read_bytes()
    batch["events"][-1]["minor"] = 3000
    batch.update(as_of=day(0) + "T00:00:00Z")
    put(project, batch)
    conflict = workspace(project, IMPORT)
    assert conflict["state"] == "observed" and "digest" not in conflict
    assert conflict["result"]["counts"]["conflicts"] == 1
    assert conflict["result"]["reason"] == "correction"
    assert journal(project).read_bytes() == before
    preview = workspace(project, CORRECT)
    assert preview["result"]["current"]["money"][0]["net"] == "80.00"
    assert preview["result"]["projected"]["money"][0]["net"] == "70.00"
    with pytest.raises(ValueError):
        workspace(project, IMPORT, preview["digest"])
    save(project, CORRECT)
    result = report(project)
    assert result["money"][0]["net"] == "70.00"
    assert '"20.00"' in journal(project).read_text()
    assert result["sources"][0]["history"][-1]["corrected"] == 1
    assert result["sources"][0]["history"][-1]["action"] == "correct"
    assert workspace(project, CORRECT)["state"] == "observed"


@pytest.mark.parametrize(
    "change", ["foreign", "changed", "deleted", "invalid", "stale", "family", "gap", "oldtime"]
)
def test_failed_updates_preserve_the_entire_previous_journal(project, change):
    batch = sample(project)
    put(project, batch)
    token = workspace(project, IMPORT)["digest"]
    if change != "changed":
        save(project, IMPORT)
    if change == "foreign":
        batch["dataset"] = report(project, project="video")["dataset"]
    elif change == "deleted":
        batch["events"].pop()
    elif change == "invalid":
        batch["events"].append(event(5, "lead", 3, email="DO-NOT-DISPLAY"))
    elif change == "family":
        batch["events"][-1]["kind"] = "receipt"
        batch["as_of"] = day(0) + "T00:00:00Z"
    elif change == "gap":
        batch["start"] = day(29)
    elif change == "oldtime":
        batch["as_of"] = day(1) + "T00:00:00Z"
    elif change == "stale":
        batch["events"][2]["minor"] = 123
    put(project, batch)
    before = journal(project).read_bytes()
    if change == "changed":
        (project / "orders.json").write_text(json.dumps(batch, indent=2))
    with pytest.raises(ValueError) as exc:
        workspace(
            project,
            IMPORT if change == "changed" else CORRECT,
            token if change == "changed" else None,
        )
    assert "DO-NOT-DISPLAY" not in str(exc.value)
    assert journal(project).read_bytes() == before


def test_conflicting_manual_first_then_import_first_and_different_scopes(project):
    record = dict(MANUAL, date=day(2))
    save(project, record)
    put(project, sample(project))
    before = journal(project).read_bytes()
    conflict = workspace(project, IMPORT)
    assert conflict["state"] == "observed" and conflict["result"]["reason"] == "owner"
    assert conflict["result"]["counts"]["conflicts"] == 1
    assert "digest" not in conflict and journal(project).read_bytes() == before
    save(project, dict(action="company-work", command="business-void", id=record["id"]))
    save(project, IMPORT)
    with pytest.raises(ValueError):
        workspace(project, dict(record, id="entry-0000000000000002"))
    for i, change in enumerate(
        [
            {"channel": "direct"},
            {"project": "video"},
            {"currency": "GBP"},
            {"date": day(0)},
            {"kind": "expense"},
            {"kind": "cost"},
        ]
    ):
        save(project, dict(record, id=f"entry-{10 + i:016x}", **change))
    assert report(project)["money"][0]["currency"] == "EUR"
    assert report(project)["money"][0]["net"] == "80.00"


def test_overlapping_authorities_disabling_and_explicit_withdrawal(project):
    data = sample(project)
    put(project, data)
    save(project, IMPORT)
    competitor = dict(data, source="src-1000000000000001")
    put(project, competitor)
    assert workspace(project, IMPORT)["result"]["reason"] == "source"
    with pytest.raises(ValueError):
        workspace(project, EXCLUDE)
    keep = report(project)["money"]
    save(project, DISABLE)
    assert report(project)["money"] == keep
    assert report(project)["sources"][0]["status"] == "disabled"
    assert workspace(project, IMPORT)["result"]["reason"] == "source"
    put(project, data)
    with pytest.raises(ValueError):
        workspace(project, IMPORT)
    save(project, EXCLUDE)
    assert not report(project)["money"] and not report(project)["events"]
    assert report(project)["sources"][0]["status"] == "withdrawn"
    with pytest.raises(ValueError):
        workspace(project, IMPORT)
    assert len(report(project)["sources"][0]["history"]) == 3
    put(project, competitor)
    save(project, IMPORT)
    assert report(project)["money"] == keep


def test_import_interrupted_and_stale_approval_no_partial_commit(project, monkeypatch):
    import os

    put(project, sample(project))
    before = journal(project).read_bytes()
    token = workspace(project, IMPORT)["digest"]
    with monkeypatch.context() as m:

        def fail(*args):
            raise OSError("synthetic interrupt")

        m.setattr(os, "replace", fail)
        with pytest.raises(OSError):
            workspace(project, IMPORT, token)
    assert journal(project).read_bytes() == before
    save(project, dict(MANUAL, date=day(0)))
    prior = journal(project).read_bytes()
    with pytest.raises(ValueError):
        workspace(project, IMPORT, token)
    assert journal(project).read_bytes() == prior
    assert report(project)["money"][0]["net"] == "99.00"


def test_two_writers_one_batch_and_one_source_history(project):
    put(project, sample(project))
    token = workspace(project, IMPORT)["digest"]

    def submit(_):
        try:
            return workspace(project, IMPORT, token)["changed"]
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(submit, range(4))) == 1
    assert len(report(project)["sources"][0]["history"]) == 1


def test_tampered_audit_blocked_without_project_file_access(project):
    put(project, sample(project))
    save(project, IMPORT)
    (project / "orders.json").unlink()
    assert report(project)["money"][0]["net"] == "80.00"
    rows = json.loads(journal(project).read_text())
    state = next(iter(rows.values()))
    state["business_imports"][0]["as_of"] = day(0) + "T00:00:00Z"
    journal(project).write_text(json.dumps(rows))
    before = journal(project).read_bytes()
    for request in [VIEW, DISABLE, dict(MANUAL, date=day(2))]:
        with pytest.raises(ValueError):
            workspace(project, request)
    assert journal(project).read_bytes() == before


def test_adjacent_feed_cannot_extend_another_sources_selling_window(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    put(
        project,
        dict(
            batch,
            source="src-1111111111111111",
            events=[],
            start=day(1),
            end=day(0),
            as_of=day(0) + "T00:00:00Z",
        ),
    )
    save(project, IMPORT)
    result = report(project)
    assert result["metrics"]["funnel"]["status"] == "stale"
    assert result["funnel"]["conversion_rate"] is None
    assert result["metrics"]["funnel"]["through"] == day(2)


def test_date_correction_shows_affected_period_and_audit(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    batch["events"][0]["time"] = day(9) + "T08:00:00Z"
    put(project, dict(batch, end=day(0), as_of=day(0) + "T00:00:00Z"))
    info = workspace(project, CORRECT)["result"]
    assert info["current"]["periods"]["7"]["funnel"]["sales"] == 1
    assert info["projected"]["periods"]["7"]["funnel"]["sales"] == 0
    assert "7 days" in info["title"]
    save(project, CORRECT)
    log = report(project)["sources"][0]["history"][-1]
    assert log["affected"] == [day(9), day(5)]
    assert "ev-000" not in json.dumps(log)


def test_cash_only_preview_never_invents_zero_leads(project):
    put(
        project,
        dict(
            sample(project),
            events=[],
            completeness={"cash": {"EUR": "complete"}},
            end=day(0),
            as_of=day(0) + "T00:00:00Z",
        ),
    )
    preview = workspace(project, IMPORT)["result"]
    assert "0 leads" not in preview["title"]
    assert all(v is None for v in preview["projected"]["funnel"].values())
    assert "EUR 0.00" in preview["title"]
    save(project, IMPORT)
    amount = report(project)["money"][0]
    assert amount["profit"] is amount["cost"] is amount["revenue"] is None


def test_reconfirmation_of_coverage_does_not_change_event_dates(project, monkeypatch):
    from alveo.orchestration import application_journal, business_reports

    class Yesterday(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromisoformat(day(1) + "T23:59:59+00:00")

    batch = sample(project)
    put(project, batch)
    with monkeypatch.context() as m:
        m.setattr(application_journal, "datetime", Yesterday)
        m.setattr(business_reports, "datetime", Yesterday)
        save(project, IMPORT)
    put(project, dict(batch, end=day(0), as_of=day(0) + "T00:00:00Z"))
    save(project, IMPORT)
    data = report(project)
    assert data["sources"][0]["accepted"] == day(0)
    assert data["basis"]["latest_change"] == day(1)
    assert all(r["recorded"] == day(1) for r in data["events"])


def test_late_event_in_previously_complete_scope_needs_correction_review(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    batch["events"].append(event(5, "refund", 4, minor=1000, currency="EUR"))
    put(project, dict(batch, end=day(0), as_of=day(0) + "T00:00:00Z"))
    assert workspace(project, IMPORT)["result"]["reason"] == "correction"
    proposal = workspace(project, CORRECT)["result"]
    assert proposal["backfilled"] == 1 and day(4) in proposal["title"]
    save(project, CORRECT)
    data = report(project)
    assert data["money"][0]["net"] == "70.00"
    assert data["sources"][0]["history"][-1]["backfilled"] == 1


def test_management_activity_makes_the_department_visible(project):
    put(project, dict(sample(project), dataset=report(project, project="management")["dataset"]))
    save(project, dict(IMPORT, project="management"))
    director = workspace(project, dict(VIEW, project=""))["director"]
    assert "management" in {r["project"] for r in director["teams"]}


def test_uncovered_team_cannot_disappear_in_a_combined_report(project):
    batch = sample(project)
    put(project, dict(batch, end=day(0), as_of=day(0) + "T00:00:00Z"))
    save(project, IMPORT)
    other = "src-2222222222222222"
    put(
        project,
        dict(
            batch,
            dataset=report(project, project="video")["dataset"],
            source=other,
            events=[event(8, "lead", 10)],
            end=day(7),
        ),
    )
    save(project, dict(IMPORT, project="video"))
    assert report(project)["funnel"]["conversion_rate"] == 1
    combined = report(project, project="")
    assert combined["funnel"]["conversion_rate"] is None
    for metric in (combined["metrics"]["funnel"], combined["metrics"]["cash"]["EUR"]):
        assert metric["status"] == "stale"
        assert set(metric["sources"]) == {SOURCE, other}
        assert metric["through"] == day(8)


def test_same_period_transfer_move_identifies_both_dates_before_confirmation(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    before = journal(project).read_bytes()
    batch["events"][2]["time"] = day(4) + "T08:00:00Z"
    put(project, dict(batch, as_of=day(0) + "T00:00:00Z"))
    info = workspace(project, CORRECT)["result"]
    assert info["current"] == info["projected"]
    assert info["affected"] == [day(4), day(2)]
    assert day(4) in info["title"] and day(2) in info["title"] and "receipt" in info["title"]
    assert journal(project).read_bytes() == before


def test_cash_correction_shows_gross_changes_even_when_net_cash_is_identical(project):
    batch = sample(project)
    put(project, batch)
    save(project, IMPORT)
    for row in batch["events"][-2:]:
        row["minor"] += 10000
    put(project, dict(batch, as_of=day(0) + "T00:00:00Z"))
    title = workspace(project, CORRECT)["result"]["title"]
    for value in ("100.00", "200.00", "20.00", "120.00"):
        assert value in title


def test_marketplace_never_adds_a_reported_receipt_twice(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "store"
    root.mkdir()
    save(root, dict(domain="marketplace", idea="Marketplace store"))
    scope = dict(project="catalogue", channel="marketplace")
    record = dict(MANUAL, date=day(2), **scope)
    save(root, record)
    dataset = report(root, **scope)["dataset"]
    invoice = event(1, "receipt", 2, minor=9900, currency="EUR")
    put(
        root,
        dict(
            version=1,
            source=SOURCE,
            dataset=dataset,
            start=day(30),
            end=day(0),
            as_of=day(0) + "T00:00:00Z",
            completeness={"cash": {"EUR": "complete"}},
            events=[dict(invoice, channel="marketplace")],
        ),
    )
    operation = dict(IMPORT, **scope)
    before = journal(root).read_bytes()
    blocked = workspace(root, operation)
    assert blocked["state"] == "observed" and blocked["result"]["reason"] == "owner"
    assert "digest" not in blocked and journal(root).read_bytes() == before
    assert report(root, **scope)["money"][0]["net"] == "99.00"
    save(root, dict(action="company-work", command="business-void", id=record["id"]))
    save(root, operation)
    final = report(root, **scope)
    assert final["money"][0]["net"] == "99.00"
    assert final["metrics"]["cash"]["EUR"]["status"] == "complete"
    assert final["basis"]["excluded"] == {"voided": 1}


def test_full_capacity_cumulative_snapshot_reordered_retry_and_bad_last_row(project):
    batch = sample(project)
    leads = [event(i, "lead", 6) for i in range(1, 301)]
    stages = [event(300 + i, "qualified", 5, lead=row["id"]) for i, row in enumerate(leads, 1)]
    sales = [event(600 + i, "sale", 4, lead=row["id"]) for i, row in enumerate(leads[:200], 1)]
    cash = [
        event(800 + i, "receipt" if i % 2 else "refund", 3, minor=1001 + i % 2, currency="EUR")
        for i in range(1, 201)
    ]
    batch.update(
        end=day(0),
        as_of=day(0) + "T00:00:00Z",
        events=cash + sales + stages + leads,
    )
    put(project, batch)
    assert save(project, IMPORT)["result"]["counts"]["added"] == 1000
    data = report(project)
    assert len(data["events"]) == data["basis"]["included"] == 1000
    assert data["funnel"]["qualification_rate"] == 1
    assert data["funnel"]["conversion_rate"] == 2 / 3
    assert data["money"][0]["net"] == "1.00"
    before = journal(project).read_bytes()
    batch["events"].reverse()
    put(project, batch)
    retry = workspace(project, IMPORT)
    assert retry["state"] == "observed" and retry["result"]["counts"]["duplicates"] == 1000
    batch["events"][-1]["minor"] = -1
    put(project, batch)
    with pytest.raises(ValueError):
        workspace(project, IMPORT)
    assert journal(project).read_bytes() == before and report(project) == data
