"""Owner reports in a fictional local workspace."""

import hashlib
import json
from copy import deepcopy
from datetime import date
from decimal import localcontext

import pytest

from alveo.bootstrap.professions import Record, proposal
from alveo.orchestration import business_reports
from alveo.orchestration.business_reports import report_action, reports

TODAY = "2024-03-03"
LEAD = "lead-a0123456789bcdef"
OTHER = "lead-b0123456789bcdef"


@pytest.fixture
def agency(monkeypatch: pytest.MonkeyPatch) -> Record:
    monkeypatch.setattr(business_reports, "_today", lambda: date.fromisoformat(TODAY))
    return proposal("agency", dict(domain="travel", idea="Private fictional agency"))


def event_id(name: str) -> str:
    return (
        name
        if name.startswith("lead-")
        else "entry-" + hashlib.sha256(name.encode()).hexdigest()[:16]
    )


def observation(event: str, kind: str, value: str = "", **fields: str) -> Record:
    row = dict(
        action="office-plan",
        command="business-record",
        id=event_id(event),
        kind=kind,
        project="sales",
        channel="social",
        date=TODAY,
        value=value,
        currency="",
        subject="",
    )
    row.update(fields)
    return row


def void(event: str) -> Record:
    return dict(action="office-plan", command="business-void", id=event_id(event))


def reject(state: Record, req: Record) -> None:
    before = deepcopy(state)
    with pytest.raises(ValueError):
        report_action(state, req)
    assert state == before


@pytest.mark.parametrize(
    "change",
    [
        dict(action="other"),
        dict(command="unknown"),
        dict(title="private"),
        dict(workspace="foreign"),
        dict(id="../elsewhere"),
        dict(id=" receipt"),
        dict(id="sk-abcdefghijk"),
        dict(id=""),
        dict(project="other"),
        dict(channel="personal@example.test"),
        dict(channel=""),
        dict(kind="profit"),
        dict(date="2024-03-04"),
        dict(date="20240229"),
        dict(date="2024-02-30"),
        dict(date="2024-03-02T00:00:00Z"),
        dict(currency="CAD"),
        dict(currency=""),
        dict(value="0"),
        dict(value="-1"),
        dict(value="0.0001"),
        dict(value=".1"),
        dict(value="1e3"),
        dict(value="NaN"),
        dict(value=1),
        dict(value="2" * 1000),
        dict(subject=LEAD),
    ],
)
def test_refuse_malformed_money_and_private_fields(agency: Record, change: Record) -> None:
    row = observation("payment", "receipt", "1.01", currency="USD")
    reject(agency, dict(row, **change))


@pytest.mark.parametrize(
    "row",
    [
        observation("post", "post", "1.0"),
        observation("post", "post", "0"),
        observation("metric", "clicks", "-1"),
        observation("metric", "views", "2" * 20),
        observation("metric", "views", "2", currency="EUR"),
        observation("metric", "clicks", "2", subject=LEAD),
        observation("personal-name", "lead"),
        observation(LEAD, "lead", "1"),
        observation(LEAD, "lead", subject=OTHER),
        observation("sale", "sale"),
        observation("sale", "sale", subject=LEAD),
        dict(void("missing"), project="sales"),
    ],
)
def test_refuse_bad_counts_and_identifying_or_missing_leads(agency: Record, row: Record) -> None:
    reject(agency, row)


def test_preview_void_and_replacement_preserve_original_after_reload(agency: Record) -> None:
    row = observation("payment", "receipt", "2.50", currency="USD")
    preview = report_action(agency, row)
    for field in (event_id("payment"), "receipt", "sales", "social", TODAY, "2.50", "USD"):
        assert field in preview["title"]
    assert preview["recipient"]
    reject(agency, row)
    reject(agency, dict(row, value="9"))
    reject(agency, void("missing"))
    history = deepcopy(agency["business_reports"])
    correction = report_action(agency, void("payment"))
    assert event_id("payment") in correction["title"] and "2.50" in correction["title"]
    assert agency["business_reports"][:-1] == history
    reject(agency, void("payment"))
    reject(agency, row)
    assert reports(agency)["money"] == reports(agency)["trends"] == []
    report_action(agency, dict(row, id=event_id("replacement"), value="5.10"))
    resumed = json.loads(json.dumps(agency))
    before = deepcopy(resumed)
    result = reports(resumed)
    assert resumed == before and result == reports(agency)
    assert result["money"][0]["net"] == "5.10"
    assert [(r["id"], r["voided"]) for r in result["events"]] == [
        (event_id("replacement"), False),
        (event_id("payment"), True),
    ]
    assert "Private" not in json.dumps(result)


@pytest.mark.parametrize(
    "damage", ["native", "software", "foreign", "scope", "duplicate", "change", "extra", "type"]
)
def test_never_project_or_extend_untrusted_history(agency: Record, damage: str) -> None:
    report_action(agency, observation("published", "post", "2"))
    if damage == "native":
        agency["progress"] = {}
    elif damage == "software":
        agency["domain"] = "software"
    elif damage == "foreign":
        agency["id"] = "second"
    elif damage == "scope":
        agency["projects"][0]["workspace"] = "second"
    elif damage == "duplicate":
        agency["projects"].append(agency["projects"][0])
    elif damage == "change":
        agency["business_reports"][0]["project"] = "marketing"
    elif damage == "extra":
        agency["business_reports"][0]["note"] = "Private"
    else:
        agency["business_reports"] = {"private": True}
    with pytest.raises(ValueError):
        reports(agency, project="marketing")
    reject(agency, void("published"))
    reject(agency, observation("second", "views", "3"))


def test_closed_project_remains_in_history(agency: Record) -> None:
    report_action(agency, observation("click", "clicks", "1"))
    agency["projects"][0]["status"] = "closed"
    reject(agency, observation("view", "views", "2"))
    report = reports(agency, project="sales")
    assert report["totals"]["clicks"] == 1
    assert "sales" in report["projects"] and "sales" not in report["open_projects"]


def test_reported_cash_and_recognized_amounts_never_mix(agency: Record) -> None:
    for event, kind, value, currency in (
        ("a", "receipt", "0.10", "EUR"),
        ("b", "receipt", "0.20", "EUR"),
        ("c", "expense", "0.01", "EUR"),
        ("d", "refund", "0.5", "EUR"),
        ("e", "revenue", "4", "EUR"),
        ("f", "cost", "7.10", "EUR"),
        ("g", "cost", "20", "GBP"),
        ("h", "receipt", "9", "USD"),
        ("i", "revenue", "100", "RUB"),
    ):
        report_action(agency, observation(event, kind, value, currency=currency))
    result = reports(agency)
    money = {r["currency"]: r for r in result["money"]}
    assert money["EUR"] == dict(
        currency="EUR",
        receipts="0.30",
        expenses="0.01",
        refunds="0.50",
        net="-0.21",
        revenue="4.00",
        cost="7.10",
        profit="-3.10",
    )
    assert money["USD"]["net"] == "9.00" and money["USD"]["profit"] is None
    assert money["RUB"]["cost"] is money["GBP"]["revenue"] is None
    assert money["RUB"]["profit"] is money["GBP"]["profit"] is money["GBP"]["net"] is None
    assert result["trends"][0]["money"] == result["money"]


def test_period_includes_today_and_first_day_with_independent_filters(agency: Record) -> None:
    original = deepcopy(agency)
    empty = reports(agency)
    assert agency == original
    assert empty["totals"] == dict(posts=None, views=None, clicks=None)
    assert empty["funnel"]["conversion_rate"] is empty["funnel"]["qualification_rate"] is None
    for event in (
        observation("today", "views", "10"),
        observation("published", "post", "2"),
        observation("zero", "clicks", "0"),
        observation("first", "views", "7", date="2024-02-26"),
        observation("old", "views", "3", date="2024-02-25"),
        observation("web", "views", "19", channel="website"),
        observation("other", "views", "11", project="marketing"),
    ):
        report_action(agency, event)
    result = reports(agency, "7", "sales", "social")
    assert (result["start"], result["end"]) == ("2024-02-26", TODAY)
    assert result["totals"] == dict(posts=2, views=17, clicks=0)
    assert [(r["date"], r["views"]) for r in result["trends"]] == [("2024-02-26", 7), (TODAY, 10)]
    assert len(result["events"]) == 4
    assert reports(agency, project="sales")["totals"]["views"] == 39
    assert reports(agency, channel="social")["totals"]["views"] == 31
    assert reports(agency, "90")["totals"]["views"] == 50
    assert reports(agency, "all")["start"] is None
    for change in (dict(period="1"), dict(channel="unknown"), dict(project="missing")):
        with pytest.raises(ValueError):
            reports(agency, **change)


def test_chronological_unique_conversions_use_in_period_leads(agency: Record) -> None:
    report_action(agency, observation(LEAD, "lead", date="2024-02-29"))
    sale = observation("sale", "sale", subject=LEAD)
    for change in (
        dict(channel="website"),
        dict(project="marketing"),
        dict(date="2024-02-28"),
        dict(currency="USD"),
        dict(value="1"),
        dict(subject="unknown"),
    ):
        reject(agency, dict(sale, **change))
    report_action(agency, sale)
    assert reports(agency)["funnel"]["conversion_rate"] == 1
    report_action(agency, dict(sale, id=event_id("early"), date="2024-03-01"))
    report_action(agency, observation(OTHER, "lead", date="2024-02-25"))
    report_action(agency, observation("q", "qualified", subject=OTHER))
    report_action(agency, observation("q-again", "qualified", subject=OTHER))
    result = reports(agency)
    assert result["funnel"] == dict(
        leads=2, qualified=1, sales=1, qualification_rate=0.5, conversion_rate=0.5
    )
    assert [(r["date"], r["sales"]) for r in result["trends"] if r["sales"]] == [("2024-03-01", 1)]
    week = reports(agency, "7")
    assert week["funnel"] == dict(
        leads=1, qualified=0, sales=1, qualification_rate=0, conversion_rate=1
    )
    assert {row["id"] for row in week["leads"]} == {LEAD, OTHER}
    report_action(agency, void("early"))
    assert reports(agency)["trends"][-1]["sales"] == 1
    report_action(agency, void(LEAD))
    result = reports(agency)
    assert result["funnel"]["sales"] == 0 and result["funnel"]["leads"] == 1
    assert [row["id"] for row in result["leads"]] == [OTHER]
    reject(agency, dict(sale, id=event_id("new")))


def test_audit_dates_distinguish_occurrence_recording_and_correction(
    agency: Record, monkeypatch: pytest.MonkeyPatch
) -> None:
    report_action(agency, observation("wrong", "post", "3", date="2024-02-29"))
    monkeypatch.setattr(business_reports, "_today", lambda: date(2024, 3, 5))
    report_action(agency, void("wrong"))
    (event,) = reports(agency)["events"]
    assert (event["date"], event["recorded"], event["voided_on"]) == (
        "2024-02-29",
        TODAY,
        "2024-03-05",
    )


def test_decimal_settings_cannot_round_a_ledger_balance(agency: Record) -> None:
    report_action(agency, observation("receipt", "receipt", "999999999999.99", currency="USD"))
    report_action(agency, observation("refund", "refund", "999999999999.98", currency="USD"))
    with localcontext(prec=6):
        result = reports(agency)
    assert result["money"][0]["net"] == "0.01"
    assert result["trends"][0]["money"] == result["money"]


def test_reject_malformed_workspace(agency: Record) -> None:
    agency["domain"] = ["software"]
    reject(agency, observation("wrong", "post", "1"))
    with pytest.raises(ValueError):
        reports(agency)


def test_new_report_rejects_identifying_slugs(agency):
    reject(agency, dict(observation("post", "post", "1"), id="customer-test-name-123456789"))


def test_legacy_slug_is_readable_and_voidable_but_cannot_be_reused(agency):
    from alveo.bootstrap.professions import digest

    row = dict(observation("post", "post", "1"), id="prior-entry")
    agency["business_reports"] = [
        dict(
            row,
            workspace=agency["id"],
            recorded=TODAY,
            revision=digest([agency["id"], "", TODAY, row]),
        )
    ]
    assert reports(agency)["totals"]["posts"] == 1
    report_action(agency, dict(void("prior"), id="prior-entry"))
    assert reports(agency)["totals"]["posts"] is None
    reject(agency, row)


def test_reconcile_selected_report_and_reason_for_every_row(agency):
    for row in [
        observation(LEAD, "lead", date="2024-02-26"),
        observation(OTHER, "lead", date="2024-02-25"),
        observation("first", "sale", subject=LEAD, date="2024-02-27"),
        observation("again", "sale", subject=LEAD),
        observation("older", "sale", subject=OTHER),
        observation("usd", "receipt", "4.25", currency="USD"),
        observation("euro", "refund", "2", currency="EUR"),
        observation("zero", "clicks", "0"),
        observation("remove", "views", "420"),
        observation("another", "views", "131", channel="website"),
        observation("elsewhere", "post", "1", project="marketing"),
        void("remove"),
    ]:
        report_action(agency, row)
    before = deepcopy(agency)

    def week():
        return reports(agency, "7", "sales", "social")

    r = week()
    assert agency == before
    assert r["basis"] == dict(
        source="owner-reports",
        coverage="unverified",
        selected=8,
        included=5,
        excluded={"voided": 1, "prior-lead": 1, "repeat-stage": 1},
        days=3,
        window=7,
        latest_event=TODAY,
        latest_change=TODAY,
    )
    assert r["totals"] == dict(clicks=0, views=None, posts=None)
    assert r["funnel"]["conversion_rate"] == 1
    assert [(m["currency"], m["net"]) for m in r["money"]] == [("USD", "4.25"), ("EUR", "-2.00")]
    codes = {e["id"]: e["basis"] for e in r["events"]}
    assert codes[event_id("first")] == "included"
    assert codes[event_id("again")] == "repeat-stage"
    assert codes[event_id("older")] == "prior-lead"
    assert codes[event_id("remove")] == "voided"
    assert not any(e["id"] in json.dumps(r["basis"]) for e in r["events"])
    assert "private" not in json.dumps(r["basis"]).lower()
    report_action(agency, void("first"))
    assert week()["basis"]["excluded"] == {"voided": 2, "prior-lead": 1}
    assert week()["basis"]["days"] == 2
    assert next(e for e in week()["events"] if e["id"] == event_id("again"))["basis"] == "included"
    report_action(agency, void(LEAD))
    current = week()
    assert current["basis"]["excluded"] == {"voided": 3, "prior-lead": 1, "voided-lead": 1}
    assert current["basis"]["days"] == 1 and current["funnel"]["conversion_rate"] is None
    assert reports(agency, "all")["basis"]["window"] is None
    assert "prior-lead" not in reports(agency, "all")["basis"]["excluded"]


def test_occurrence_and_change_dates_explain_empty_and_corrected_reports(agency, monkeypatch):
    empty = reports(agency)["basis"]
    assert not empty["selected"] and empty["window"] == 30
    assert empty["latest_change"] is empty["latest_event"] is None
    report_action(agency, observation("view", "views", "12", date="2024-02-28"))
    r = reports(agency)
    assert r["basis"]["latest_change"] == TODAY
    assert r["basis"]["latest_event"] == "2024-02-28"
    monkeypatch.setattr(business_reports, "_today", lambda: date(2024, 3, 7))
    report_action(agency, void("view"))
    basis = reports(agency)["basis"]
    assert basis["excluded"] == dict(voided=1) and basis["included"] == 0 and basis["days"] == 0
    assert basis["latest_event"] is None and basis["latest_change"] == "2024-03-07"
    assert not reports(agency, "7")["basis"]["selected"]


def test_independent_reconciliation_by_period_channel_and_team(agency):
    from datetime import timedelta

    for idx, age in enumerate([0, 2, 6, 7, 9, 29, 30, 31, 89, 90, 120, 182]):
        born = date.fromisoformat(TODAY) - timedelta(days=age)
        scope = dict(
            channel="website" if idx % 2 else "social", project="marketing" if idx % 3 else "sales"
        )
        lead = f"lead-{idx:016x}"
        report_action(agency, observation(lead, "lead", date=born.isoformat(), **scope))
        for j in [2, 0, 1]:
            day = born + timedelta(days=min(j, age))
            report_action(
                agency,
                observation(f"{idx}-{j}", "sale", subject=lead, date=day.isoformat(), **scope),
            )
        if idx % 4 == 0:
            report_action(agency, void(f"{idx}-0"))
        if idx % 5 == 1:
            report_action(agency, void(lead))
    before = deepcopy(agency)
    for period in ("7", "30", "90", "all"):
        for channel in ("", "social", "website"):
            for project in ("", "marketing", "sales"):
                r = reports(agency, period, project, channel)
                b = r["basis"]
                assert (
                    b["selected"] == len(r["events"]) == b["included"] + sum(b["excluded"].values())
                )
                active = [e for e in r["events"] if not e["voided"]]
                acquired = [e["id"] for e in active if e["kind"] == "lead"]
                sales = {
                    subject: min(e["date"] for e in active if e["subject"] == subject)
                    for subject in acquired
                }
                assert len(acquired) == r["funnel"]["leads"] == r["funnel"]["sales"]
                assert b["included"] == 2 * len(acquired)
                assert {
                    e["subject"]: e["date"]
                    for e in r["events"]
                    if e["basis"] == "included" and e["kind"] == "sale"
                } == sales
                assert len(r["trends"]) == b["days"]
    assert agency == before
