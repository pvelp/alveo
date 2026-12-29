"""Daily Office drafts. Only the workspace transaction can commit a candidate."""

from datetime import UTC, date, datetime

from alveo.bootstrap.professions import Record, digest, line
from alveo.orchestration.employee_profile import assignment
from alveo.orchestration.schedules import DailySchedule, OccurrencePreview, preview_occurrences

_MAX_CYCLES = 32
_FIELDS = ("title", "role", "time", "timezone", "start")


def _now() -> datetime:
    return datetime.now(UTC)


def travel_sequence() -> list[Record]:
    """Offer editable daily steps for the existing travel team."""
    return [
        dict(time="08:00", role="travel-agent", title="Verify supplier offers and expiry"),
        dict(time="09:00", role="sales-manager", title="Plan the day's offers and channels"),
        dict(time="10:00", role="marketer", title="Draft copy from approved offers"),
        dict(time="12:00", role="designer", title="Prepare designs from approved assets"),
        dict(time="18:00", role="coordinator", title="Prepare a daily summary and flag blockers"),
    ]


def _assignment(state: Record, role: str) -> tuple[str, str] | None:
    people = [person for person in state["employees"] if person["role"] == role]
    if len(people) != 1 or role not in state["skills"]:
        return None
    department = people[0]["department"]
    projects = [p for p in state["projects"] if p["id"] == department]
    if len(projects) != 1 or projects[0]["status"] != "open":
        return None
    return people[0]["id"], department


def _schedule(row: Record) -> DailySchedule:
    start = date.fromisoformat(row["start"])
    if start.isoformat() != row["start"]:
        raise ValueError("Use a local YYYY-MM-DD start date.")
    return DailySchedule(
        id=row["id"],
        time_zone=row["timezone"],
        local_time=row["time"],
        start_date=start,
        paused=row["paused"],
    )


def _public(row: Record) -> Record:
    return {key: row[key] for key in ("id", *_FIELDS, "paused")}


def _scope(state: Record, role: str, project: str) -> str:
    person = next(p for p in state["employees"] if p["role"] == role)
    return assignment(state, person, project)


def _blocked(state: Record, row: Record) -> bool:
    return (
        row["workspace"] != state["id"]
        or _assignment(state, row["role"])
        != (
            row["employee"],
            row["project"],
        )
        or row.get("scope") != _scope(state, row["role"], row["project"])
    )


def _pending(state: Record, row: Record, now: datetime) -> tuple[Record, OccurrencePreview]:
    blocked = _blocked(state, row)
    cursor = date.fromisoformat(row["cursor"]) if row["cursor"] else None
    if row["paused"] or blocked:
        preview = OccurrencePreview((), cursor, 0)
    else:
        preview = preview_occurrences(_schedule(row), cursor, now)
    slots = preview.occurrences
    public = dict(
        **_public(row),
        automatic=row.get("automatic") is True,
        blocked=blocked,
        due=sum(s.disposition == "due" for s in slots),
        missed=sum(s.disposition == "missed" for s in slots),
        skipped=preview.prior_missed_days + sum(s.scheduled_at is None for s in slots),
    )
    return public, preview


def cycle_preview(state: Record) -> list[Record]:
    """Count recoverable and skipped dates without moving the committed cursors."""
    now = _now()
    rows = [_pending(state, row, now)[0] for row in state.get("cycles", {}).values()]
    return sorted(rows, key=lambda row: (row["time"], row["id"]))


def _tick(state: Record, *, automatic: bool = False) -> Record:
    """Stage an ordered catch-up. Check all identities before advancing any cursor."""
    now = _now()
    cycles = state.get("cycles", {})
    reserved = {task["id"] for task in state["tasks"]}
    cursors: dict[str, str] = {}
    occurrences: list[Record] = []
    missed = skipped = 0
    for identity, row in cycles.items():
        counts, preview = _pending(state, row, now)
        if automatic and (
            not counts["automatic"] or counts["due"] != 1 or counts["missed"] or counts["skipped"]
        ):
            continue
        missed += counts["missed"]
        skipped += counts["skipped"]
        if preview.cursor is not None:
            cursors[identity] = preview.cursor.isoformat()
        for slot in preview.occurrences:
            if slot.scheduled_at is None:
                continue
            task = "cycle-task-" + slot.id[:24]
            if task in reserved:
                raise ValueError("A task already owns this occurrence.")
            reserved.add(task)
            occurrences.append(
                dict(
                    id=identity,
                    date=slot.local_date.isoformat(),
                    scheduled_at=slot.scheduled_at.isoformat(),
                    disposition=slot.disposition,
                    title=row["title"],
                    role=row["role"],
                    task=task,
                )
            )
    occurrences.sort(key=lambda slot: (slot["scheduled_at"], slot["id"]))
    for item in occurrences:
        row = cycles[item["id"]]
        state["tasks"].append(
            dict(
                id=item["task"],
                title=item["title"],
                role=item["role"],
                project=row["project"],
                status="open",
                cycle=item["id"],
                scheduled_at=item["scheduled_at"],
            )
        )
    for identity, cursor in cursors.items():
        cycles[identity]["cursor"] = cursor
    return dict(
        action="cycle-tick",
        created=[item["task"] for item in occurrences],
        missed=missed,
        skipped=skipped,
        occurrences=occurrences,
    )


def cycle_action(state: Record, req: Record) -> Record:
    """Apply one exact Office request to a candidate. Never start or send a draft."""
    action = req.get("action")
    cycles = state.get("cycles", {})
    if req == {"action": "cycle-tick"}:
        return _tick(state)
    if action == "cycle-create" and set(req) == {"action", *_FIELDS}:
        fields = {k: line(req[k]) for k in _FIELDS}
        if any(req[k] != fields[k] for k in _FIELDS if k != "title"):
            raise ValueError("Use the exact role, date, time and time zone.")
        binding = _assignment(state, fields["role"])
        if not binding:
            raise ValueError("Choose one assigned employee in an open department.")
        employee, project = binding
        # A different start date must not duplicate an existing daily series.
        series = {k: v for k, v in fields.items() if k != "start"}
        scope = _scope(state, fields["role"], project)
        identity = "cycle-" + digest([scope, series])[:24]
        if identity in cycles or len(cycles) >= _MAX_CYCLES:
            raise ValueError("Choose a distinct cycle within the workspace limit.")
        row = dict(
            **fields,
            id=identity,
            employee=employee,
            project=project,
            workspace=state["id"],
            scope=scope,
            cursor=None,
            paused=False,
        )
        _schedule(row)
        state.setdefault("cycles", {})[identity] = row
    elif action in ("cycle-pause", "cycle-resume") and set(req) == {"action", "id"}:
        identity = req["id"]
        if not isinstance(identity, str) or identity not in cycles:
            raise ValueError("Select an existing cycle.")
        row = cycles[identity]
        pause = action == "cycle-pause"
        if (
            row["paused"] == pause
            or row["workspace"] != state["id"]
            or (not pause and _blocked(state, row))
        ):
            raise ValueError("Check cycle status and employee assignment.")
        row["paused"] = pause
    else:
        raise ValueError("Invalid cycle request.")
    return dict(action=action, **_public(row))
