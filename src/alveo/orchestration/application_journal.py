"""Reconcile one confirmed export in the existing private workspace transaction."""

from datetime import UTC, date, datetime
from pathlib import Path

from alveo.bootstrap.professions import Record, digest
from alveo.orchestration import application_export, business_reports

_SCOPE = ("source", "dataset", "project", "channel", "start", "funnel", "currencies")
_REVISION = (*_SCOPE, "end", "as_of")
_CHANGES = {"import", "correct"}
_STOPS = {"disable": ("active", "disabled"), "exclude": ("disabled", "withdrawn")}


def _scope(feed: Record, row: Record) -> bool:
    return bool(feed["project"] == row["project"] and feed["channel"] == row["channel"])


def overlaps(feed: Record, row: Record) -> bool:
    """A complete declaration reserves even the dates where the total was zero."""
    if (
        feed["status"] == "withdrawn"
        or not _scope(feed, row)
        or not feed["start"] <= row["date"] < feed["end"]
    ):
        return False
    if row["kind"] in ("lead", "qualified", "sale"):
        return bool(feed["funnel"])
    return row["kind"] in ("receipt", "refund") and row["currency"] in feed["currencies"]


def _conflicts(
    feed: Record, feeds: dict[str, Record], manual: dict[str, Record]
) -> tuple[int, int]:
    other = sum(
        1
        for f in feeds.values()
        if f["source"] != feed["source"]
        and f["status"] != "withdrawn"
        and _scope(feed, f)
        and f["start"] < feed["end"]
        and feed["start"] < f["end"]
        and (
            (feed["funnel"] and f["funnel"])
            or set(f["currencies"]).intersection(feed["currencies"])
        )
    )
    owners = sum(
        1
        for row in manual.values()
        if not row["voided"]
        and (not row["subject"] or not manual[row["subject"]]["voided"])
        and overlaps(feed, row)
    )
    return owners, other


def _compatible(previous: Record, candidate: Record) -> None:
    if (
        previous["status"] != "active"
        or any(previous[k] != candidate[k] for k in _SCOPE)
        or candidate["end"] < previous["end"]
        or candidate["as_of"] < previous["as_of"]
    ):
        raise ValueError("Check the original active source, mapping, dates and data cutoff.")


def _historical(previous: Record | None, changes: list[Record]) -> int:
    """A late observation changes a period previously declared complete."""
    if not previous:
        return 0
    return sum(
        row["id"] in previous["events"] or row["time"][:10] < previous["end"] for row in changes
    )


def _merge(previous: Record | None, entry: Record, workspace: str, now: datetime) -> Record:
    """Rebuild a cumulative snapshot from normalized changes. No file is reopened here."""
    if previous:
        _compatible(previous, entry)
        if entry["as_of"] <= previous["as_of"]:
            raise ValueError("A changed snapshot requires a later production time.")
    events = previous["events"].copy() if previous else {}
    recorded = previous["recorded"].copy() if previous else {}
    changed = set()
    for row in entry["events"]:
        identifier = row["id"]
        old = events.get(identifier)
        if identifier in changed or old == row or (old and old["kind"] != row["kind"]):
            raise ValueError("Check the changed event identities.")
        changed.add(identifier)
        recorded[identifier] = entry["accepted"]
        events[identifier] = row
    if (entry["action"] == "correct") != bool(_historical(previous, entry["events"])):
        raise ValueError("Review corrected observations separately.")
    batch = {
        k: entry[k]
        for k in ("source", "dataset", "start", "end", "as_of", "funnel", "currencies", "sha256")
    }
    batch["events"] = [events[k] for k in sorted(events)]
    application_export.validate_snapshot(
        batch,
        dataset=application_export.dataset_id(workspace, entry["project"], entry["channel"]),
        now=now,
    )
    if entry["as_of"][:10] > entry["accepted"]:
        raise ValueError("Check the import date.")
    return dict(
        {k: entry[k] for k in _REVISION},
        status="active",
        accepted=entry["accepted"],
        events=events,
        recorded=recorded,
        history=previous["history"].copy() if previous else [],
    )


def _apply(
    feeds: dict[str, Record], entry: Record, workspace: str, projects: dict[str, str], now: datetime
) -> None:
    op = entry["action"]
    source = entry["source"]
    previous = feeds.get(source)
    stamp = entry["accepted"]
    if (
        not isinstance(stamp, str)
        or date.fromisoformat(stamp).isoformat() != stamp
        or stamp > now.date().isoformat()
    ):
        raise ValueError("Check the accepted report date.")
    fields = {"source", "action", "accepted"}
    added = corrected = 0
    if op in _CHANGES:
        if (
            set(entry) != fields.union(_REVISION, {"events", "sha256"})
            or entry["project"] not in projects
            or entry["channel"] not in business_reports._CHANNELS
            or not isinstance(entry["events"], list)
        ):
            raise ValueError("Check the original application entry.")
        current = _merge(previous, entry, workspace, now)
        added = len(current["events"]) - (len(previous["events"]) if previous else 0)
        corrected = len(entry["events"]) - added
    elif op in _STOPS and previous and previous["status"] == _STOPS[op][0] and set(entry) == fields:
        current = dict(previous, status=_STOPS[op][1], history=previous["history"].copy())
    else:
        raise ValueError("Review the current source status first.")
    affected = set()
    backfilled = 0
    if op == "correct" and previous:
        for row in entry["events"]:
            prior = previous["events"].get(row["id"])
            if prior:
                affected.add(prior["time"][:10])
                affected.add(row["time"][:10])
            elif row["time"][:10] < previous["end"]:
                affected.add(row["time"][:10])
                backfilled += 1
    current["history"].append(
        dict(
            action=op,
            accepted=stamp,
            added=added,
            corrected=corrected,
            backfilled=backfilled,
            affected=sorted(affected),
            end=current["end"],
            as_of=current["as_of"],
        )
    )
    feeds[source] = current


def replay(
    state: Record, projects: dict[str, str], manual: dict[str, Record], now: datetime
) -> dict[str, Record]:
    """Validate all original scopes and the journal head, including before manual writes."""
    entries = state.get("business_imports", [])
    feeds: dict[str, Record] = {}
    pin = ""
    try:
        if not isinstance(entries, list):
            raise ValueError
        for sealed in entries:
            if not isinstance(sealed, dict):
                raise ValueError
            row = sealed.copy()
            revision = row.pop("revision")
            pin = digest([state["id"], pin, row])
            if pin != revision:
                raise ValueError
            _apply(feeds, row, state["id"], projects, now)
        if pin != state.get("business_import_head", ""):
            raise ValueError
        if any(
            _conflicts(f, feeds, manual) != (0, 0)
            for f in feeds.values()
            if f["status"] != "withdrawn"
        ):
            raise ValueError
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
        RecursionError,
    ):
        raise ValueError("Check the original journal and application source history.") from None
    return feeds


def _effect(
    feeds: dict[str, Record],
    manual: dict[str, Record],
    projects: dict[str, str],
    target: Record,
    day: date,
) -> Record:
    def window(period: str) -> Record:
        report = business_reports.project_reports(
            manual,
            projects,
            period,
            target["project"],
            target["channel"],
            day,
            list(feeds.values()),
        )
        return {k: report[k] for k in ("money", "funnel", "metrics")}

    result = window("all")
    result["periods"] = {p: window(p) for p in ("7", "30", "90")}
    return result


def _totals(effect: Record) -> str:
    f = effect["funnel"]
    status = effect["metrics"]["funnel"]["status"]
    parts = []
    if f["leads"] is not None and status != "unknown":
        parts.append(
            f"{f['leads']} leads, {f['qualified']} qualified, {f['sales']} converted ({status})"
        )
    for m in effect["money"]:
        if m["net"] is not None:
            code = m["currency"]
            coverage = effect["metrics"]["cash"][code]["status"]
            parts.append(
                f"{code} {m['net']} net ({coverage}) · {m['receipts']} receipts, "
                f"{m['refunds']} refunds, {m['expenses']} payments"
            )
    return " · ".join(parts) or "No reported activity"


def _periods(current: Record, proposed: Record) -> list[str]:
    comparisons = []
    for name, before in current["periods"].items():
        after = proposed["periods"][name]
        if before != after and (
            before != {k: current[k] for k in before} or after != {k: proposed[k] for k in after}
        ):
            comparisons.append(f"{name} days · {_totals(before)} → {_totals(after)}")
    return comparisons


def _review(
    target: Record,
    current: Record,
    proposed: Record,
    counts: Record,
    reason: str,
    audit: Record | None = None,
) -> Record:
    measures = (["Leads, qualifications and sales"] if target["funnel"] else []) + [
        f"{c} receipts and refunds" for c in target["currencies"]
    ]
    affected = audit["affected"] if audit else []
    backfilled = audit["backfilled"] if audit else 0
    correction = []
    if affected:
        dates = ", ".join(affected[:8])
        if len(affected) > 8:
            dates += f" and {len(affected) - 8} more through {affected[-1]}"
        correction.append(f"Affected dates (UTC) · {dates} · {backfilled} late additions")
    breakdown = " · ".join(
        f"{counts[key]} {label}{'s' if counts[key] != 1 else ''}"
        for key, label in (
            ("corrected", "change"),
            ("duplicates", "duplicate"),
            ("conflicts", "conflict"),
        )
    )
    title = "\n".join(
        [
            f"{target['project']} · {target['channel']} · {target['source']}",
            f"{target['start']} until {target['end']} (exclusive, UTC) · as of {target['as_of']}",
            " · ".join(measures),
            f"{counts['added']} new · {breakdown}",
            *correction,
            "All dates before · " + _totals(current),
            "After · " + _totals(proposed),
            *_periods(current, proposed),
            {
                "owner": "Manual entries already cover this period. Reconcile them first.",
                "source": "Another source already covers this period. Review its scope first.",
                "correction": "Past results changed. Preview a correction separately.",
                "unchanged": "Already imported. No changes.",
                "import": "Import these observations into the private journal.",
                "correct": "Correct the selected versions. Keep the earlier records in history.",
                "disable": "Stop future imports from this source. Retain the figures as stale.",
                "exclude": "Exclude all figures from this source. Preserve its history.",
            }[reason],
        ]
    )
    return dict(
        title=title,
        recipient="Private company journal",
        reason=reason,
        target={k: target[k] for k in _REVISION},
        counts=counts,
        affected=affected,
        backfilled=backfilled,
        current=current,
        projected=proposed,
    )


def reconcile(root: Path, state: Record, req: Record) -> Record:
    """Called for preview and approval under the same workspace lock."""
    now = datetime.now(UTC)
    day = now.date()
    projects = business_reports._projects(state)
    manual, _ = business_reports._replay(state, projects, day)
    feeds = replay(state, projects, manual, now)
    op = req["command"].removeprefix("business-")
    counts = dict(added=0, corrected=0, duplicates=0, conflicts=0)
    if op in _STOPS:
        source = req["source"]
        if source not in feeds:
            raise ValueError("Select an existing application source.")
        target = feeds[source]
        entry: Record = dict(source=source, action=op, accepted=day.isoformat())
    elif op in _CHANGES:
        project, channel = req["project"], req["channel"]
        if projects.get(project) != "open" or channel not in business_reports._CHANNELS:
            raise ValueError("Select one open team and channel.")
        batch = application_export.read_export(
            root,
            req["path"],
            dataset=application_export.dataset_id(state["id"], project, channel),
            channel=channel,
            now=now,
        )
        source = batch["source"]
        previous = feeds.get(source)
        target = dict(batch, project=project, channel=channel, status="active")
        old = previous["events"] if previous else {}
        if previous:
            _compatible(previous, target)
        fresh = {r["id"]: r for r in batch["events"]}
        if not old.keys() <= fresh.keys():
            raise ValueError("The complete export must retain every accepted identity.")
        changes = [r for k, r in fresh.items() if old.get(k) != r]
        if any(k in old and old[k]["kind"] != r["kind"] for k, r in fresh.items()):
            raise ValueError("Do not reuse an identifier for another kind of event.")
        edits = sum(r["id"] in old for r in changes)
        counts["duplicates"] = batch["duplicates"] + len(fresh) - len(changes)
        owners, others = _conflicts(target, feeds, manual)
        reason = ""
        if owners or others:
            counts["conflicts"] = owners + others
            reason = "owner" if owners else "source"
        elif previous and not changes and target["end"] == previous["end"]:
            reason = "unchanged"
        elif previous and target["as_of"] <= previous["as_of"]:
            raise ValueError("Use a newer, complete export.")
        elif _historical(previous, changes) and op != "correct":
            reason = "correction"
            counts["conflicts"] = _historical(previous, changes)
        if reason:
            current = _effect(feeds, manual, projects, target, day)
            return _review(target, current, current, counts, reason)
        counts["added"] = len(changes) - edits
        counts["corrected"] = edits
        entry = dict(
            {k: target[k] for k in _REVISION},
            action=op,
            accepted=day.isoformat(),
            sha256=batch["sha256"],
            events=changes,
        )
    else:
        raise ValueError("Unknown application action.")
    current = _effect(feeds, manual, projects, target, day)
    _apply(feeds, entry, state["id"], projects, now)
    projected = _effect(feeds, manual, projects, target, day)
    pin = digest([state["id"], state.get("business_import_head", ""), entry])
    state.setdefault("business_imports", []).append(dict(entry, revision=pin))
    state["business_import_head"] = pin
    return _review(target, current, projected, counts, op, feeds[source]["history"][-1])
