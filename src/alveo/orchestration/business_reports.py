"""Private, dated owner reports inside the existing workspace transaction."""

import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from itertools import groupby
from operator import itemgetter

from alveo.bootstrap.professions import Record, digest, key

_CHANNELS = (
    "direct",
    "website",
    "email",
    "social",
    "search",
    "ads",
    "referral",
    "marketplace",
    "other",
)
_CURRENCIES = ("USD", "EUR", "RUB", "GBP")
_MONEY = ("receipt", "expense", "refund", "revenue", "cost")
_COUNTS = {"post": "posts", "views": "views", "clicks": "clicks"}
_STAGES = {"lead": "leads", "qualified": "qualified", "sale": "sales"}
_FIELDS = ("id", "project", "channel", "date", "kind", "value", "currency", "subject")


class CoveredByApplication(ValueError):
    """Public explanation shared by chat and Office. No source or customer data."""

    def __init__(self) -> None:
        super().__init__("This period is covered by an application source. Check its history.")


def _today() -> date:
    return datetime.now(UTC).date()


def _projects(state: Record) -> dict[str, str]:
    if (
        "progress" in state
        or key(state.get("domain")) != state["domain"]
        or state["domain"] == "software"
        or key(state.get("id")) != state["id"]
        or not isinstance(state.get("projects"), list)
    ):
        raise ValueError("Select a local business workspace.")
    projects = {}
    for row in state["projects"]:
        if (
            not isinstance(row, dict)
            or row.get("workspace", state["id"]) != state["id"]
            or key(row.get("id")) != row["id"]
            or row["id"] in projects
            or row.get("status") not in ("open", "closed")
        ):
            raise ValueError("Check project identities and workspace.")
        projects[row["id"]] = row["status"]
    return projects


def _date(value: str, latest: date) -> date:
    try:
        day = date.fromisoformat(value)
        if day <= latest and day.isoformat() == value:
            return day
    except ValueError:
        pass
    raise ValueError("Use YYYY-MM-DD up to today in UTC.")


def _minor_units(value: str) -> int:
    """All supported currencies have two decimal places."""
    whole, _, fraction = value.partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def _validate(req: Record, events: dict[str, Record]) -> None:
    kind, value, subject = req["kind"], req["value"], req["subject"]
    if kind in _MONEY:
        if (
            subject
            or req["currency"] not in _CURRENCIES
            or not re.fullmatch(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?", value)
            or _minor_units(value) == 0
        ):
            raise ValueError(
                "Use a supported currency and a positive amount with up to two decimals."
            )
        return
    if req["currency"]:
        raise ValueError("Use currency only for monetary reports.")
    if kind in _COUNTS:
        if (
            subject
            or not re.fullmatch(r"0|[1-9][0-9]{0,8}", value)
            or (kind == "post" and value == "0")
        ):
            raise ValueError("Enter a whole count up to nine digits, positive for published posts.")
        return
    if kind not in _STAGES or value:
        raise ValueError("Choose a supported report and supply only its required fields.")
    if kind == "lead":
        if subject or not re.fullmatch(r"lead-[a-f0-9]{16}", req["id"]):
            raise ValueError("Use lead- followed by 16 anonymous lowercase hexadecimal digits.")
        return
    lead = events.get(subject)
    if (
        not lead
        or lead["kind"] != "lead"
        or lead["voided"]
        or lead["date"] > req["date"]
        or lead["project"] != req["project"]
        or lead["channel"] != req["channel"]
    ):
        raise ValueError(
            "Choose an existing lead on or before this date in this project and channel."
        )


def _apply(
    req: Record, projects: dict[str, str], events: dict[str, Record], recorded: date
) -> Record:
    """Apply one command only to the in-memory replay, including for a new preview."""
    if not isinstance(req, dict) or not all(isinstance(v, str) for v in req.values()):
        raise ValueError("Provide exact report fields.")
    command = req.get("command")
    void = command == "business-void"
    fields = ("id",) if void else _FIELDS
    if (
        req.get("action") != "office-plan"
        or command not in ("business-record", "business-void")
        or set(req) != {"action", "command", *fields}
        or key(req["id"]) != req["id"]
    ):
        raise ValueError("Check report command, fields and identifier.")
    eid = req["id"]
    if void:
        if eid not in events or events[eid]["voided"]:
            raise ValueError("Choose an existing report that has not been voided.")
        events[eid].update(voided=True, voided_on=recorded.isoformat())
        return events[eid]
    if eid in events:
        raise ValueError("Use a new report identifier, including after a correction.")
    if req["project"] not in projects or req["channel"] not in _CHANNELS:
        raise ValueError("Choose an existing project and supported channel.")
    _date(req["date"], recorded)
    _validate(req, events)
    events[eid] = dict(
        {k: req[k] for k in _FIELDS}, recorded=recorded.isoformat(), voided=False, voided_on=None
    )
    return events[eid]


def _replay(state: Record, projects: dict[str, str], today: date) -> tuple[dict[str, Record], str]:
    journal = state.get("business_reports", [])
    if not isinstance(journal, list):
        raise ValueError("Check the original business journal.")
    events: dict[str, Record] = {}
    previous = ""
    for entry in journal:
        if not isinstance(entry, dict) or not all(isinstance(v, str) for v in entry.values()):
            raise ValueError("Check the original business report.")
        req = entry.copy()
        stamp = req.pop("revision", None)
        if req.pop("workspace", None) != state["id"]:
            raise ValueError("Check the original report workspace.")
        recorded = _date(req.pop("recorded", ""), today)
        _apply(req, projects, events, recorded)
        previous = digest([state["id"], previous, recorded.isoformat(), req])
        if stamp != previous:
            raise ValueError("Check the original report and journal order.")
    return events, previous


def report_action(state: Record, req: Record) -> Record:
    """Append one scoped record or correction to a validated transaction candidate."""
    today, projects = _today(), _projects(state)
    events, previous = _replay(state, projects, today)
    from alveo.orchestration.application_journal import overlaps, replay

    feeds = replay(state, projects, events, datetime.now(UTC))
    row = _apply(req, projects, events, today)
    if not row["voided"] and any(overlaps(feed, row) for feed in feeds.values()):
        raise CoveredByApplication
    # Apply only on new input so earlier journals remain readable and correctable.
    if (
        not row["voided"]
        and row["kind"] != "lead"
        and not re.fullmatch("entry-[0-9a-f]{16}", row["id"])
    ):
        raise ValueError("Use entry- followed by 16 anonymous lowercase hexadecimal digits.")
    if not row["voided"] and projects[row["project"]] != "open":
        raise ValueError("Choose an open project.")
    recorded = today.isoformat()
    revision = digest([state["id"], previous, recorded, req])
    entry = dict(req, recorded=recorded, workspace=state["id"], revision=revision)
    state.setdefault("business_reports", []).append(entry)
    action = "Void" if row["voided"] else "Record"
    detail = row["subject"] or f"{row['value']} {row['currency']}".strip()
    title = (
        f"{action} {row['kind']} {detail} · {row['id']} · {row['date']} UTC · "
        f"{row['project']} · {row['channel']}"
    )
    if row["voided"] and row["kind"] == "lead":
        title += " · Exclude linked conversions."
    return dict(title=title, recipient="Private owner report only")


def _amount(units: int | None) -> str | None:
    if units is None:
        return None
    whole, fraction = divmod(abs(units), 100)
    return f"{'-' if units < 0 else ''}{whole}.{fraction:02d}"


def _money(currency: str, amounts: dict[str, int]) -> Record:
    cash = ("receipt", "expense", "refund")
    reported = any(k in amounts for k in cash)
    received, spent, returned = (amounts.get(k, 0) for k in cash)
    revenue, cost = amounts.get("revenue"), amounts.get("cost")
    return dict(
        currency=currency,
        receipts=_amount(received) if reported else None,
        expenses=_amount(spent) if reported else None,
        refunds=_amount(returned) if reported else None,
        net=_amount(received - spent - returned) if reported else None,
        revenue=_amount(revenue),
        cost=_amount(cost),
        profit=_amount(revenue - cost) if revenue is not None and cost is not None else None,
    )


def _summary(rows: list[Record]) -> Record:
    counts: Counter[str] = Counter()
    money: dict[str, Counter[str]] = {}
    for row in rows:
        kind = row["kind"]
        if kind in _MONEY:
            amounts = money.setdefault(row["currency"], Counter())
            amounts[kind] += _minor_units(row["value"])
        elif kind in _COUNTS:
            counts[kind] += int(row["value"])
        else:
            counts[kind] += 1
    return {
        **{label: counts.get(k) for k, label in _COUNTS.items()},
        **{label: counts[k] for k, label in _STAGES.items()},
        "money": [_money(c, money[c]) for c in _CURRENCIES if c in money],
    }


def _cohort(selected: list[Record], period: str) -> tuple[list[Record], Record]:
    """Explain every selected event in the same pass that selects the counted cohort.

    Rows are transient validated replay copies in chronological order. No reason
    is stored in the workspace because it depends on filters and later corrections.
    """

    # The same anonymous key may occur in multiple feeds. Keep the scope on each join.
    def scoped(row: Record, key: str) -> tuple[str, str, str, str]:
        return row.get("origin", ""), row["project"], row["channel"], row[key]

    leads = {scoped(r, "id"): r for r in selected if r["kind"] == "lead"}
    seen: set[tuple[tuple[str, str, str, str], str]] = set()
    excluded: Counter[str] = Counter()
    counted = []
    latest_change = None
    for row in selected:
        change = row["voided_on"] or row["recorded"]
        if latest_change is None or latest_change < change:
            latest_change = change
        reason = "included"
        if row["voided"]:
            reason = "voided"
        elif row["subject"]:
            subject = scoped(row, "subject")
            # Replay has already checked lead date, workspace, team and channel.
            stage = (subject, row["kind"])
            if subject not in leads:
                reason = "prior-lead"
            elif leads[subject]["voided"]:
                reason = "voided-lead"
            elif stage in seen:
                reason = "repeat-stage"
            else:
                seen.add(stage)
        row["basis"] = reason
        if reason == "included":
            counted.append(row)
        else:
            excluded[reason] += 1
    return counted, dict(
        source="owner-reports",
        coverage="unverified",
        selected=len(selected),
        included=len(counted),
        excluded=dict(excluded),
        window=None if period == "all" else int(period),
        days=len({row["date"] for row in counted}),
        latest_event=counted[-1]["date"] if counted else None,
        latest_change=latest_change,
    )


def reports(state: Record, period: str = "30", project: str = "", channel: str = "") -> Record:
    """Rebuild the selected UTC period and unfiltered choices from the private journal."""
    today, projects = _today(), _projects(state)
    if (
        period not in ("7", "30", "90", "all")
        or not isinstance(project, str)
        or (project and project not in projects)
        or channel not in ("", *_CHANNELS)
    ):
        raise ValueError("Check the report period, project and channel.")
    events, _ = _replay(state, projects, today)
    from alveo.orchestration.application_export import dataset_id
    from alveo.orchestration.application_journal import replay

    feeds = replay(state, projects, events, datetime.now(UTC))
    report = project_reports(
        events, projects, period, project, channel, today, list(feeds.values())
    )
    report["dataset"] = (
        dataset_id(state["id"], project, channel)
        if projects.get(project) == "open" and channel
        else None
    )
    return report


def project_reports(
    events: dict[str, Record],
    projects: dict[str, str],
    period: str,
    project: str,
    channel: str,
    today: date,
    feeds: list[Record],
) -> Record:
    """The same calendar, cohort and money rules apply to both kinds of input."""
    from alveo.orchestration.application_metrics import explain, observations

    start = None if period == "all" else (today - timedelta(days=int(period) - 1)).isoformat()
    sources = [
        feed
        for feed in feeds
        if (not project or project == feed["project"])
        and (not channel or channel == feed["channel"])
    ]
    ordered = sorted(
        [
            *(dict(row) for row in events.values()),
            *(row for feed in sources for row in observations(feed)),
        ],
        key=itemgetter("date"),
    )
    selected = [
        r
        for r in ordered
        if (not project or r["project"] == project)
        and (not channel or r["channel"] == channel)
        and (not start or r["date"] >= start)
    ]
    rows, basis = _cohort(selected, period)
    summary = _summary(rows)
    leads = summary["leads"]
    report = dict(
        period=period,
        basis=basis,
        project=project,
        channel=channel,
        start=start,
        end=today.isoformat(),
        projects=list(projects),
        open_projects=[p for p in projects if projects[p] == "open"],
        channels=list(_CHANNELS),
        currencies=list(_CURRENCIES),
        totals={k: summary[k] for k in _COUNTS.values()},
        funnel=dict(
            leads=leads,
            qualified=summary["qualified"],
            sales=summary["sales"],
            qualification_rate=summary["qualified"] / leads if leads else None,
            conversion_rate=summary["sales"] / leads if leads else None,
        ),
        money=summary["money"],
        trends=[
            dict(date=day, **_summary(list(group)))
            for day, group in groupby(rows, itemgetter("date"))
        ],
        events=selected[::-1],
        leads=[
            {k: row[k] for k in ("id", "project", "channel", "date")}
            for row in reversed(ordered)
            if row["kind"] == "lead"
            and not row["voided"]
            and "origin" not in row
            and projects[row["project"]] == "open"
        ],
    )
    explain(report, sources)
    return report
