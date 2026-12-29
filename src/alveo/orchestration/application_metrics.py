"""Translate reviewed application events into the existing company report model."""

from datetime import date, timedelta

from alveo.bootstrap.professions import Record


def observations(feed: Record) -> list[Record]:
    """Use private join keys until cohort selection, never as editable owner IDs."""
    if feed["status"] == "withdrawn":
        return []
    return [
        dict(
            id=row["id"],
            subject=row["subject"],
            project=feed["project"],
            channel=feed["channel"],
            date=row["time"][:10],
            kind=row["kind"],
            value=row["value"],
            currency=row["currency"],
            origin=feed["source"],
            recorded=feed.get("recorded", {}).get(row["id"], feed["accepted"]),
            voided=False,
            voided_on=None,
        )
        for row in feed["events"].values()
    ]


def _coverage(feeds: list[Record], manual: bool, start: str | None, today: str) -> Record:
    """Check continuous UTC coverage for each selected reporting scope."""
    if not feeds:
        return dict(status="unverified" if manual else "unknown", through=None, sources=[])
    first = start or min(row["start"] for row in feeds)
    # A later feed has its own subject identities. It cannot certify the
    # remainder of a previous feed's conversion window, even on adjacent dates.
    scopes: dict[tuple[str, str], list[Record]] = {}
    for feed in feeds:
        scopes.setdefault((feed["project"], feed["channel"]), []).append(feed)
    participants = []
    for group in scopes.values():
        # A team with no recent data is still part of the selected company.
        recent = [f for f in group if f["end"] > first]
        participants.extend(recent or [max(group, key=lambda f: f["end"])])
    cutoff = min(f["end"] for f in participants)
    result: Record = dict(
        status="complete",
        through=(date.fromisoformat(cutoff) - timedelta(days=1)).isoformat(),
        sources=sorted(f["source"] for f in participants),
    )
    if cutoff < today or any(f["status"] != "active" for f in participants):
        result["status"] = "stale"
    elif any(f["start"] > first for f in participants):
        result["status"] = "incomplete"
    elif manual:
        result["status"] = "unverified"
    return result


def explain(report: Record, feeds: list[Record]) -> None:
    """Return one attribution and coverage decision per measure and currency."""
    from alveo.orchestration.business_reports import _money

    start, today = report["start"], report["end"]
    report["sources"] = [
        {
            **{
                k: v
                for k, v in f.items()
                if k
                in (
                    "source",
                    "project",
                    "channel",
                    "dataset",
                    "start",
                    "end",
                    "as_of",
                    "accepted",
                    "funnel",
                    "currencies",
                    "status",
                    "history",
                )
            },
            "fresh": f["status"] == "active" and f["end"] == today,
        }
        for f in feeds
    ]
    active = [f for f in feeds if f["status"] != "withdrawn"]
    owners = []
    for row in report["events"]:
        if "origin" in row:
            row["id"] = row["subject"] = ""
        elif row["basis"] == "included":
            owners.append(row)
    funnel_sources = [f for f in active if f["funnel"]]
    conversion = _coverage(
        funnel_sources,
        any(row["kind"] in ("lead", "sale", "qualified") for row in owners),
        start,
        today,
    )
    conversion.update(
        unit="fraction",
        formula="Unique leads sold by the cutoff / unique leads acquired in the selected period",
    )
    if funnel_sources and conversion["status"] != "complete":
        report["funnel"].update(qualification_rate=None, conversion_rate=None)
    if feeds and not report["funnel"]["leads"] and conversion["status"] != "complete":
        report["funnel"].update(leads=None, qualified=None, sales=None)
        for day in report["trends"]:
            day.update(leads=None, qualified=None, sales=None)
    cash = {}
    by_currency = {m["currency"]: m for m in report["money"]}
    for code in report["currencies"]:
        inputs = [f for f in active if code in f["currencies"]]
        owner = any(
            row["currency"] == code and row["kind"] in ("receipt", "refund", "expense")
            for row in owners
        )
        if not inputs and not owner:
            continue
        metric = _coverage(inputs, owner, start, today)
        metric.update(unit=code, formula="Recorded receipts minus payments and refunds")
        cash[code] = metric
        if metric["status"] == "complete":
            # A complete, empty transfer set is zero. Keep revenue and cost independent.
            existing = by_currency.setdefault(code, _money(code, {}))
            if existing.get("net") is None:
                existing.update(
                    {k: v for k, v in _money(code, {"receipt": 0}).items() if v is not None}
                )
    report["money"] = [by_currency[c] for c in report["currencies"] if c in by_currency]
    report["metrics"] = dict(funnel=conversion, cash=cash)
    if active:
        report["basis"].update(
            source="combined" if owners else "application", coverage="by-measure"
        )
