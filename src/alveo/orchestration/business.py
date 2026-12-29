"""Owner-confirmed local project operations. Caller commits state and receipt atomically."""

import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from alveo.bootstrap.professions import digest, line
from alveo.orchestration.schedules import DailySchedule, preview_occurrences
from alveo.providers.work_receipts import LOCAL_ADAPTERS

type Record = dict[str, Any]

_EVENTS = {"marketplace": "product-update", "video": "new-cut", "travel": "enquiry"}
_LEADS = {
    "catalogue": "store-manager",
    "production": "producer",
    "audio": "sound-designer",
    "sales": "sales-manager",
    "marketing": "marketer",
    "website": "developer",
}
_GOALS = {
    "marketplace": ("listed", "accepted", "accepted fraction"),
    "video": ("submitted", "approved", "mean turnaround seconds"),
    "travel": ("enquiry", "booked", "conversion fraction"),
}
_EFFECTS = {
    "marketplace": {"price-change", "listing-submit"},
    "video": {"upload"},
    "travel": {"booking", "payment", "channel-send"},
}


def _now() -> datetime:
    return datetime.now(UTC)


def _text(request: Record, key: str) -> str:
    return line(request.get(key))


def _instant(value: str) -> datetime:
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("Provide a timestamp with UTC offset.")
    try:
        return instant.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError("Timestamp outside supported range.") from exc


def _enqueue(state: Record, key: str, title: str, role: str) -> None:
    if role not in state["roles"] or any(task["id"] == key for task in state["tasks"]):
        raise ValueError("Check role assignment and task identity.")
    department = next(e["department"] for e in state["employees"] if e["role"] == role)
    if not any(p["id"] == department and p["status"] == "open" for p in state["projects"]):
        raise ValueError("Select an open department.")
    state["tasks"].append(dict(id=key, title=title, role=role, status="open", project=department))


def _schedule(state: Record, req: Record, op: str, key: str) -> Record:
    schedules = state.get("schedules", {})
    if op == "schedule":
        start = datetime.fromisoformat(_text(req, "start"))
        if start.isoformat(timespec="minutes") != req["start"] or start.tzinfo:
            raise ValueError("Use local YYYY-MM-DDTHH:MM and an IANA timezone.")
        rule = DailySchedule(
            id=key,
            start_date=start.date(),
            local_time=start.strftime("%H:%M"),
            time_zone=_text(req, "timezone"),
        )
        role = _text(req, "role")
        cadence = _text(req, "cadence")
        if key in schedules or role not in state["roles"] or cadence not in ("daily", "weekly"):
            raise ValueError("Check schedule identity, authorized role and cadence.")
        item = dict(
            rule=rule.model_dump(mode="json"),
            cadence=cadence,
            role=role,
            title=_text(req, "title"),
            cursor=None,
        )
        state.setdefault("schedules", {})[key] = item
        return item
    if key not in schedules:
        raise ValueError("Unknown schedule.")
    item = schedules[key]
    if op != "tick":
        item["rule"]["paused"] = op == "pause"
    rule = DailySchedule.model_validate(
        dict(item["rule"], start_date=date.fromisoformat(item["rule"]["start_date"]))
    )
    report: Record = dict(paused=rule.paused, created=[], missed=0)
    if op != "tick" or rule.paused:
        return report
    cursor = date.fromisoformat(item["cursor"]) if item["cursor"] else None
    preview = preview_occurrences(rule, cursor, _now())
    step = 7 if item["cadence"] == "weekly" else 1
    offset = (cursor - rule.start_date).days + 1 if cursor else 0
    report["missed"] = len(range((-offset) % step, preview.prior_missed_days, step))
    for slot in preview.occurrences:
        if (slot.local_date - rule.start_date).days % step:
            continue
        if slot.disposition == "due":
            task_id = f"run-{slot.id[:48]}"
            _enqueue(state, task_id, item["title"], item["role"])
            report["created"].append(task_id)
        else:
            report["missed"] += 1
    item["cursor"] = preview.cursor.isoformat() if preview.cursor else None
    item["last_tick"] = report
    return report


def metrics(state: Record) -> Record:
    """Pair distinct subjects, preserving observation ids and incomplete pairs."""
    observations = state.get("observations", {})
    goal = _GOALS.get(state["domain"])
    if not goal:
        return dict(indicator=None, value=None, missing=[], observations=[])
    first, last, indicator = goal
    times: dict[str, dict[str, datetime]] = {first: {}, last: {}}
    for observation in observations.values():
        group = times[observation["kind"]]
        subject = observation["subject"]
        at = _instant(observation["at"])
        group[subject] = min(group.get(subject, at), at)
    starts, ends = times[first], times[last]
    pairs = {
        key: (ends[key] - starts[key]).total_seconds()
        for key in starts.keys() & ends.keys()
        if starts[key] <= ends[key]
    }
    value = None
    if state["domain"] == "video":
        if pairs:
            value = sum(pairs.values()) / len(pairs)
    elif starts:
        value = len(pairs) / len(starts)
    return dict(
        indicator=indicator,
        value=value,
        observations=sorted(observations),
        missing=sorted((starts.keys() | ends.keys()) - pairs.keys()),
        total=len(starts),
        matched=len(pairs),
    )


def _fresh(root: Path, state: Record, deliverable: str) -> bool:
    from alveo.domain.deliverables import operate as inspect

    return bool(
        inspect(root, state, {"action": "inspect", "id": deliverable})["status"] == "accepted"
    )


def _service(root: Path, state: Record, req: Record, op: str, key: str) -> Record:
    """Consume owner decisions without performing any external action."""
    adapter = req.get("adapter", "fixture")
    if (adapter not in LOCAL_ADAPTERS and adapter != "exchange") or "owner" in req:
        raise ValueError("Choose an available adapter and the local owner.")
    grants = state.get("grants", {})
    grant = grants.get(key)
    if grant and grant["adapter"] != adapter:
        raise ValueError("Use the adapter approved for this decision.")
    if op in ("revoke", "reconcile"):
        expected = "granted" if op == "revoke" else "uncertain"
        if not grant or grant["status"] != expected or grant["owner"] != os.getuid():
            raise ValueError(f"Expected a {expected} decision.")
        if adapter == "exchange" and op == "reconcile":
            from alveo.providers.work_receipts import reconcile_file

            return reconcile_file(root, grant, req)
        grant["status"] = (
            "revoked"
            if op == "revoke"
            else LOCAL_ADAPTERS[adapter].outcome(req, grant.get("reference", ""), reconcile=True)
        )
        return dict(grant)
    if op != "grant" and op != ("handoff" if adapter == "exchange" else "simulate"):
        raise ValueError("Unknown local operation.")
    effect = _text(req, "effect")
    deliverable = _text(req, "deliverable")
    versions = state.get("deliverables", {}).get(deliverable, [])
    if effect not in _EFFECTS.get(state["domain"], set()) or not versions:
        raise ValueError("Unsupported service capability or unknown deliverable.")
    if adapter == "exchange" and effect not in ("listing-submit", "upload", "channel-send"):
        raise ValueError("This adapter does not support that operation.")
    current = versions[-1]
    if (
        type(req.get("version")) is not int
        or current["version"] != req["version"]
        or current["status"] != "accepted"
        or not _fresh(root, state, deliverable)
    ):
        raise ValueError("Require the current reviewed revision.")
    scope = dict(
        owner=os.getuid(),
        project=state["id"],
        action=effect,
        recipient=_text(req, "recipient"),
        deliverable=deliverable,
        version=current["version"],
        revision=current["revision"],
    )
    if adapter == "exchange":
        scope["files"] = [
            {"name": name, "size": row["size"], "sha256": row["sha256"]}
            for name, row in sorted(current["components"].items())
        ]
        if not scope["files"]:
            raise ValueError("Select a delivery with verified files.")
    for other in grants.values():
        if (
            other["status"] == "uncertain"
            and other["action"] == effect
            and other["recipient"] == scope["recipient"]
            and (
                other["deliverable"] == deliverable
                or (
                    adapter == other["adapter"] == "exchange"
                    and sorted(f["sha256"] for f in scope["files"])
                    == sorted(f["sha256"] for f in other["files"])
                )
            )
        ):
            raise ValueError("Reconcile the uncertain outcome first.")
    if op == "grant":
        expires = _instant(_text(req, "expires"))
        if grant or expires <= _now():
            raise ValueError("Provide a unique decision and future expiry.")
        grant = dict(scope, status="granted", expires=expires.isoformat(), adapter=adapter)
        grant["reference"] = digest([key, grant])
        state.setdefault("grants", {})[key] = grant
    else:
        if (
            not grant
            or grant["status"] != "granted"
            or _instant(grant["expires"]) <= _now()
            or any(grant.get(k) != v for k, v in scope.items())
        ):
            raise ValueError("Require an exact, unused owner decision.")
        if adapter == "exchange":
            grant["status"] = "uncertain"
            return dict(grant)
        grant["status"] = LOCAL_ADAPTERS[adapter].outcome(
            req, grant.get("reference", ""), reconcile=False
        )
    return dict(grant)


def operate(root: Path, state: Record, request: Record) -> Record:
    """Apply one approved request to the selected project's private snapshot."""
    op = _text(request, "op")
    if op != request["op"]:
        raise ValueError("Use an exact operation name.")
    domain = state["domain"]
    if op == "metrics":
        return metrics(state)
    if op == "delegate":
        department = _text(request, "department")
        lead = _text(request, "lead")
        team = {e["role"] for e in state["employees"] if e["department"] == department}
        task = next((t for t in state["tasks"] if t["id"] == request.get("task")), None)
        if (
            not team
            or state.get("leads", {}).get(department, _LEADS.get(department)) != lead
            or lead not in team
            or lead not in state["roles"]
            or not task
            or not any(
                p["id"] == task["project"]
                and p["department"] == department
                and p["status"] == "open"
                for p in state["projects"]
            )
            or task["status"] == "done"
            or task["role"] not in team
            or task["role"] not in state["roles"]
        ):
            raise ValueError("Escalate outside-department work to the owner.")
        task.update(department=department, lead=lead)
        return dict(task)
    key = _text(request, "id")
    if op in ("schedule", "pause", "resume", "tick"):
        return _schedule(state, request, op, key)
    if op == "event":
        kind = _text(request, "kind")
        role = _text(request, "role")
        if kind != _EVENTS.get(domain) or role not in state["roles"]:
            raise ValueError("Check event scope and assignment.")
        events = state.get("triggers", {})
        event = dict(kind=kind, role=role, task=f"event-{digest(key)[:48]}")
        if key in events:
            if event != events[key]:
                raise ValueError("Conflicting event identity.")
            return dict(event, duplicate=True)
        _enqueue(state, event["task"], kind, role)
        state.setdefault("triggers", {})[key] = event
        return dict(event, duplicate=False)
    if op == "observe":
        kind = _text(request, "kind")
        at = _instant(_text(request, "at"))
        if domain not in _GOALS or kind not in _GOALS[domain][:2] or at > _now():
            raise ValueError("Check observation type and timestamp.")
        observation = dict(kind=kind, subject=_text(request, "subject"), at=at.isoformat())
        if state.get("observations", {}).get(key, observation) != observation:
            raise ValueError("Conflicting observation identity.")
        state.setdefault("observations", {})[key] = observation
        return metrics(state)
    return _service(root, state, request, op, key)
