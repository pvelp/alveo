"""Compare 90 days of fictional activity across five teams against expected totals."""

import json
from datetime import UTC, datetime, timedelta

from alveo.bootstrap.portfolio import build_portfolio
from alveo.orchestration.business_reports import report_action, reports


def run():
    company = build_portfolio(
        "simulation", "Wedding Hub", ["product", "marketing", "sales", "social", "video"]
    )
    today = datetime.now(UTC).date()
    serial = 0

    def record(team, channel, kind, value="", currency="", subject=""):
        nonlocal serial
        serial += 1
        prefix = "lead" if kind == "lead" else "entry"
        key = f"{prefix}-{serial:016x}"
        report_action(
            company,
            dict(
                action="office-plan",
                command="business-record",
                id=key,
                date=day.isoformat(),
                kind=kind,
                project=team,
                channel=channel,
                value=value,
                currency=currency,
                subject=subject,
            ),
        )
        return key

    for n in range(90):
        day = today - timedelta(days=89 - n)
        record("marketing", "ads", "expense", "10.25", "EUR")
        record("product", "website", "cost", "15", "EUR")
        record("social", "social", "post", "2")
        record("video", "social", "views", "150")
        record("video", "social", "clicks", "20")
        lead = record("sales", "direct", "lead")
        record("sales", "direct", "lead")
        record("sales", "direct", "qualified", subject=lead)
        if n % 2 == 1:
            record("sales", "direct", "sale", subject=lead)
            record("sales", "direct", "receipt", "51.50", "EUR")
            record("sales", "direct", "revenue", "41", "EUR")
    last = record("sales", "direct", "receipt", "900", "EUR")
    report_action(company, dict(action="office-plan", command="business-void", id=last))
    data = json.dumps(company)
    state = json.loads(data)
    assert len(state["business_reports"]) == 857
    for length in [7, 30, 90]:
        sales = (length + 1) // 2
        report = reports(state, period=str(length))
        assert len(report["trends"]) == length
        assert report["totals"] == dict(posts=length * 2, views=150 * length, clicks=20 * length)
        assert report["funnel"] == dict(
            leads=2 * length,
            sales=sales,
            qualified=length,
            conversion_rate=sales / (2 * length),
            qualification_rate=0.5,
        )
        assert report["money"][0]["net"] == f"{sales * 51.5 - length * 10.25:.2f}"
        assert report["money"][0]["profit"] == f"{sales * 41 - length * 15:.2f}"
        assert reports(state, period=str(length), project="video", channel="social")["money"] == []
        print(
            length,
            len(state["business_reports"]),
            report["funnel"],
            report["money"],
            flush=True,
        )
    assert json.dumps(state) == data
    state["business_reports"][0]["value"] = "12.00"
    try:
        reports(state)
    except ValueError:
        print("Tampered history rejected")
    else:
        raise AssertionError


if __name__ == "__main__":
    run()
