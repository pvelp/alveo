"""Reconcile imported application measures against the existing report model."""

from copy import deepcopy
from datetime import date

import pytest

from alveo.orchestration import business_reports as br

TODAY = date(2026, 12, 27)


def feed(origin="src-0000000000000001", **changes):
    return dict(
        {
            "source": origin,
            "dataset": "data-" + "a" * 24,
            "project": "sales",
            "channel": "website",
            "start": "2026-11-01",
            "end": TODAY.isoformat(),
            "status": "active",
            "accepted": TODAY.isoformat(),
            "as_of": "2026-12-27T00:01:00Z",
            "funnel": True,
            "currencies": [],
            "events": {},
            "history": [],
        },
        **changes,
    )


def add(app, kind, day, *, lead="", value="", currency=""):
    key = f"{len(app['events']):064x}"
    app["events"][key] = dict(
        id=key,
        time=f"2026-12-{day:02d}T00:00:00Z",
        kind=kind,
        subject=lead,
        value=value,
        currency=currency,
    )
    return key


def snapshot(*apps, period="7", team="", channel="", manual=None):
    before = deepcopy(apps)
    result = br.project_reports(
        manual or {}, {"sales": "open", "video": "open"}, period, team, channel, TODAY, list(apps)
    )
    assert before == apps
    return result


def test_conversion_cohort_excludes_prior_leads_other_teams_and_repeated_sales():
    app = feed()
    old = add(app, "lead", 20)
    first, second, third = [add(app, "lead", 21) for _ in range(3)]
    add(app, "sale", 23, lead=old)
    add(app, "sale", 26, lead=second)
    add(app, "sale", 24, lead=first)
    add(app, "sale", 22, lead=first)
    add(app, "qualified", 23, lead=third)
    another = feed("src-0000000000000002", project="video")
    add(another, "lead", 21)
    report = snapshot(app, another, team="sales")
    assert report["funnel"] == dict(
        leads=3, qualified=1, sales=2, qualification_rate=1 / 3, conversion_rate=2 / 3
    )
    assert report["basis"]["excluded"] == {"repeat-stage": 1, "prior-lead": 1}
    assert [r["date"] for r in report["trends"] if r["sales"]] == ["2026-12-22", "2026-12-26"]
    assert report["leads"] == []
    assert first not in str(report)
    assert len(report["sources"]) == 1
    assert report["metrics"]["funnel"]["status"] == "complete"
    assert report["metrics"]["funnel"]["through"] == "2026-12-26"
    assert snapshot(app, another)["funnel"]["conversion_rate"] == 0.5
    assert not snapshot(app, channel="social")["sources"]


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"start": "2026-12-22"}, "incomplete"),
        ({"end": "2026-12-26"}, "stale"),
        ({"status": "disabled"}, "stale"),
        ({"status": "withdrawn"}, "unknown"),
    ],
)
def test_gaps_old_cutoffs_and_disabled_sources_do_not_publish_a_rate(changes, status):
    app = feed(**changes)
    lead = add(app, "lead", 22)
    add(app, "sale", 23, lead=lead)
    r = snapshot(app)
    assert r["funnel"]["conversion_rate"] is None
    assert r["funnel"]["qualification_rate"] is None
    assert r["metrics"]["funnel"]["status"] == status
    assert r["sources"][0]["status"] == app["status"]
    assert r["basis"]["included"] == (0 if status == "unknown" else 2)


def test_empty_coverage_unknown_metrics_and_exact_money():
    app = feed(funnel=False, currencies=["EUR", "GBP", "USD"])
    empty = snapshot(app)
    assert empty["metrics"]["funnel"]["status"] == "unknown"
    assert empty["funnel"]["conversion_rate"] is None
    assert all(m["net"] == "0.00" for m in empty["money"]) and len(empty["money"]) == 3
    assert not empty["trends"]
    add(app, "receipt", 21, value="100.00", currency="EUR")
    add(app, "refund", 22, value="20.00", currency="EUR")
    for _ in range(2):
        add(app, "receipt", 23, value="999999999999.99", currency="GBP")
    r = snapshot(app)
    money = {m["currency"]: m for m in r["money"]}
    assert money["EUR"]["net"] == "80.00" and money["EUR"]["profit"] is None
    assert money["GBP"]["net"] == "1999999999999.98"
    assert money["USD"]["net"] == "0.00"
    assert "RUB" not in money and r["totals"]["views"] is None
    assert r["metrics"]["cash"]["EUR"]["status"] == "complete"
    assert snapshot(feed(currencies=["EUR"], end="2026-12-01"))["money"] == []


def test_combined_unverified_leads_and_coverage_gaps_block_final_ratios(monkeypatch):
    monkeypatch.setattr(br, "_today", lambda: TODAY)
    app = feed()
    ref = add(app, "lead", 24)
    add(app, "sale", 25, lead=ref)
    other = feed("src-0000000000000002", project="video", start="2026-12-25")
    assert snapshot(app, other)["metrics"]["funnel"]["status"] == "incomplete"
    from alveo.bootstrap.professions import proposal

    workspace = proposal("agency", {"domain": "travel", "idea": "Fictional travel agency"})
    key = "lead-0000000000000123"
    br.report_action(
        workspace,
        dict(
            action="office-plan",
            command="business-record",
            id=key,
            project="sales",
            channel="social",
            kind="lead",
            date="2026-12-24",
            value="",
            currency="",
            subject="",
        ),
    )
    manual, _ = br._replay(workspace, br._projects(workspace), TODAY)
    combined = snapshot(app, manual=manual)
    assert combined["metrics"]["funnel"]["status"] == "unverified"
    assert combined["funnel"]["leads"] == 2
    assert combined["funnel"]["conversion_rate"] is None
    assert snapshot(app, manual=manual, channel="website")["funnel"]["conversion_rate"] == 1
    assert snapshot(app, manual=manual, channel="social")["funnel"]["conversion_rate"] == 0


def test_withdrawn_activity_does_not_establish_a_measured_zero():
    app = feed(funnel=False, currencies=["EUR"], status="withdrawn")
    report = snapshot(app)
    assert report["metrics"]["funnel"]["status"] == "unknown"
    assert all(v is None for v in report["funnel"].values())
    assert report["money"] == []
