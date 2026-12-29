"""Conditional local drafts. Only the Office transaction can commit a candidate."""

from pathlib import Path

from alveo.bootstrap.professions import Record, digest, line
from alveo.orchestration import business
from alveo.orchestration.employee_profile import assignment
from alveo.orchestration.office_plans import bind_task

_FIELDS = ("role", "title", "condition")


def _scope(state: Record, role: str) -> str | None:
    people = [person for person in state["employees"] if person["role"] == role]
    guide = state["skills"].get(role)
    if len(people) != 1 or role not in state["roles"] or not guide:
        return None
    person = people[0]
    department = person["department"]
    projects = [p for p in state["projects"] if p["id"] == department]
    if (
        len(projects) != 1
        or projects[0]["status"] != "open"
        or projects[0]["department"] != department
    ):
        return None
    return digest([assignment(state, person, department), guide])


def _identity(kind: str, scope: str, fields: Record) -> str:
    series = [kind, scope, fields["role"], fields["title"], fields["condition"].casefold()]
    return "rule-" + digest(series)[:24]


def _blocked(state: Record, kind: str, identity: str, row: Record) -> bool:
    scope = _scope(state, row["role"])
    return (
        row["workspace"] != state["id"]
        or type(row["paused"]) is not bool
        or scope is None
        or identity != _identity(kind, scope, row)
    )


def rule_view(state: Record) -> Record:
    """Expose available roles and rule status without event or employee identifiers."""
    kind = business._EVENTS.get(state.get("domain", ""), "")
    if not kind or "roles" not in state:
        return dict(kind="", roles=[], rules=[])
    roles = [role for role in state["roles"] if _scope(state, role)]
    rules = [
        dict(
            id=identity,
            blocked=_blocked(state, kind, identity, row),
            paused=row["paused"] is True,
            **{field: row[field] for field in _FIELDS},
        )
        for identity, row in state.get("workflow_rules", {}).items()
    ]
    return dict(kind=kind, roles=roles, rules=rules)


def _event(root: Path, state: Record, view: Record, req: Record) -> Record:
    event, text = line(req["event"]), line(req["text"])
    matches = [
        row
        for row in view["rules"]
        if not row["paused"] and row["condition"].casefold() in text.casefold()
    ]
    if not matches or any(row["blocked"] for row in matches):
        raise ValueError("Check matching conditions, active rules and current assignments.")
    # Stage only the two collections touched by the event engine. A late collision
    # must leave all tasks and event receipts unchanged, including manual ones.
    candidate = dict(state, tasks=list(state["tasks"]), triggers=dict(state.get("triggers", {})))
    summary = [f"{view['kind']} · {event}\n{text}"]
    for index, row in enumerate(matches):
        # Reserve the original ID against manual replay. Additional matches have
        # stable child IDs and are committed in the same workspace transaction.
        identity = event if index == 0 else "rule-event-" + digest([event, row["id"]])[:24]
        request = dict(op="event", id=identity, kind=view["kind"], role=row["role"])
        if business.operate(root, candidate, request)["duplicate"]:
            raise ValueError("This event has already been processed.")
        task = candidate["tasks"][-1]
        task.update(title=row["title"], rule=row["id"])
        bind_task(candidate, task)
        summary.append(f"{task['project']} · {task['role']} · {task['title']}")
    state.update(tasks=candidate["tasks"], triggers=candidate["triggers"])
    return dict(title="\n".join(summary), recipient="Local task queue")


def rules_action(root: Path, state: Record, req: Record) -> Record:
    """Prepare a preview on an in-memory candidate. Never start, grant or dispatch."""
    action = req.get("action")
    view = rule_view(state)
    kind = view["kind"]
    if not kind:
        raise ValueError("Choose a workspace with a supported event.")
    rules = state.get("workflow_rules", {})
    if action == "rule-event" and set(req) == {"action", "event", "text"}:
        return _event(root, state, view, req)
    if action == "rule-create" and set(req) == {"action", *_FIELDS}:
        fields = {k: line(req[k]) for k in _FIELDS}
        scope = _scope(state, fields["role"])
        if not scope or fields["role"] != req["role"]:
            raise ValueError("Choose one assigned employee in an open department.")
        identity = _identity(kind, scope, fields)
        if identity in rules or len(rules) >= 32:
            raise ValueError("Choose a distinct rule within the workspace limit.")
        row = dict(**fields, workspace=state["id"], paused=False)
        state.setdefault("workflow_rules", {})[identity] = row
    elif action in ("rule-pause", "rule-resume") and set(req) == {"action", "id"}:
        identity = req["id"]
        if not isinstance(identity, str) or identity not in rules:
            raise ValueError("Select an existing rule.")
        row = rules[identity]
        pause = action == "rule-pause"
        if (
            row["paused"] == pause
            or row["workspace"] != state["id"]
            or (not pause and _blocked(state, kind, identity, row))
        ):
            raise ValueError("Check rule status and employee assignment.")
        row["paused"] = pause
    else:
        raise ValueError("Invalid rule request.")
    return dict(
        title=f"{kind} · contains “{row['condition']}”\n{row['title']}", recipient=row["role"]
    )
