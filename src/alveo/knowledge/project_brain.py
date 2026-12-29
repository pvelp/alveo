"""Owner-reviewed facts for one local workspace."""

from collections import defaultdict
from datetime import UTC, date, datetime
from graphlib import CycleError, TopologicalSorter

from alveo.bootstrap.professions import Record, digest, key, line
from alveo.bootstrap.universal import _find
from alveo.knowledge.company_intake import comparison_info, document_info, task_source
from alveo.orchestration.employee_profile import assignment
from alveo.orchestration.office_plans import COMPANY_FIELDS, bind_task, project_available


def _today() -> date:
    return datetime.now(UTC).date()


def _date(value: object) -> date:
    parsed = date.fromisoformat(line(value))
    if parsed.isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")
    return parsed


def _history(state: Record, project: str, fid: str) -> list[Record]:
    entries = state.get("facts", {}).get(project, {})
    versions: list[Record] = entries.get(fid, [])
    if key(fid) != fid or not isinstance(versions, list) or (fid in entries and not versions):
        raise ValueError("Check the fact identity and version history.")
    previous = None
    for version, row in enumerate(versions, 1):
        if (
            not isinstance(row, dict)
            or row.get("workspace") != state["id"]
            or row.get("project") != project
            or row.get("id") != fid
            or type(row.get("version")) is not int
            or row["version"] != version
            or row.get("previous") != previous
            or _date(row.get("recorded")) >= _date(row.get("expires"))
            or line(row.get("title")) != row["title"]
            or line(row.get("source")) != row["source"]
        ):
            raise ValueError("Check the original project and fact history.")
        if "documents" in row or "document_receipt" in row:
            document_info(row)
        if "comparison" in row:
            comparison_info(row)
        previous = digest(row)
    return versions


def _staff(state: Record, project: str, role: str, *, history: bool = False) -> tuple[Record, str]:
    scope = _find(state["projects"], project)
    person = _find(state["employees"], role, "role")
    _find(state["employees"], person["id"])
    guide = state["skills"].get(role)
    if (
        "progress" in state
        or state.get("domain") == "software"
        or not project_available(state, scope, history=history)
        or person["department"] != scope["department"]
        or person.get("assignable", True) is not True
        or role == "coordinator"
        or role not in state.get("roles", [])
        or not guide
    ):
        raise ValueError("Choose a staffed project role with a current procedure.")
    return person, digest([assignment(state, person, project), scope["department"], guide])


def _evidence(state: Record, task: Record) -> Record | None:
    """Pin only scoped Office receipts. Never promote a fact's own downstream work."""
    from alveo.orchestration.office_activity import visible_draft

    project = task["project"]
    pending = [task["id"]]
    checked: dict[str, Record] = {}
    scopes: dict[str, str] = {}
    while pending:
        tid = pending.pop()
        if tid in checked:
            continue
        prior = _find(state["tasks"], tid)
        if (
            prior["project"] != project
            or prior["status"] != "done"
            or not prior.get("office_owner")
            or not prior.get("draft_accepted")
            or state.get("drafts", {}).get(tid, {}).get("text") != prior["title"]
            or "fact" in prior
            or "reference" in prior
        ):
            return None
        role = prior["role"]
        if role not in scopes:
            try:
                _, scopes[role] = _staff(state, project, role)
            except ValueError:
                return None
        checked[tid] = prior
        pending.extend(prior.get("needs", []))
    try:
        TopologicalSorter({k: t.get("needs", []) for k, t in checked.items()}).prepare()
    except CycleError:
        return None
    # Check ancestry before visible_draft calls blocked, which also checks fact links.
    row = visible_draft(state, task)
    if row.get("status") != "completed" or not row.get("answer"):
        return None
    from alveo.orchestration.missions import reference_label

    try:
        label = reference_label(state, task)
    except ValueError:
        return None
    pin = digest([state["id"], checked, scopes])[:30]
    return dict(
        project=project, task=task["id"], title=line(task["title"]), source=f"task:{label}@{pin}"
    )


def _suggestions(state: Record, project: str) -> list[Record]:
    return [
        suggestion
        for task in state["tasks"]
        if task["project"] == project
        and task["status"] == "done"
        and task.get("draft_accepted")
        and (suggestion := _evidence(state, task))
    ]


def _status(row: Record, suggestions: list[Record]) -> str:
    if _date(row["expires"]) <= _today():
        return "expired"
    if task_source(row["source"]) and not any(s["source"] == row["source"] for s in suggestions):
        return "stale"
    return "current"


def _impacts(state: Record, project: str, fid: str) -> list[str]:
    """Follow explicit task references and dependency edges within this project."""
    tasks = [t for t in state["tasks"] if t["project"] == project]
    pending = [
        t["id"]
        for t in tasks
        if t.get("fact", {}).get("id") == fid or f"[fact:{fid}]" in t["title"]
    ]
    return _affected(tasks, pending)


def _affected(tasks: list[Record], pending: list[str]) -> list[str]:
    dependents: dict[str, list[str]] = defaultdict(list)
    for task in tasks:
        for prior in task.get("needs", []):
            dependents[prior].append(task["id"])
    affected: set[str] = set()
    while pending:
        tid = pending.pop()
        if tid not in affected:
            affected.add(tid)
            pending.extend(dependents[tid])
    return [t["id"] for t in tasks if t["status"] != "done" and t["id"] in affected]


def library_item(state: Record, project: str, fid: str, evidence: list[Record]) -> Record:
    """Read one validated record. Its identity comes from the current workspace."""
    row = _history(state, project, fid)[-1]
    return dict(
        project=project,
        id=fid,
        version=row["version"],
        title=row["title"],
        source=row["source"],
        recorded=row["recorded"],
        expires=row["expires"],
        status=_status(row, evidence),
        impacts=_impacts(state, project, fid),
        **({"documents": document_info(row)} if "documents" in row else {}),
        **({"comparison": comparison_info(row)} if "comparison" in row else {}),
    )


def brain_view(state: Record) -> Record:
    """Project the latest revision and screened evidence metadata without writing state."""
    if "progress" in state or state.get("domain") == "software":
        return dict(facts=[], suggestions=[])
    facts = []
    suggestions = []
    for item in state["projects"]:
        if item["status"] != "open":
            continue
        project = item["id"]
        evidence = _suggestions(state, project)
        suggestions.extend(evidence)
        for fid in state.get("facts", {}).get(project, {}):
            facts.append(library_item(state, project, fid, evidence))
    return dict(facts=facts, suggestions=suggestions)


def current_fact(state: Record, task: Record) -> bool:
    """Recheck the original fact before starting, sending or accepting a linked draft."""
    if "fact" not in task:
        return True
    try:
        project = task["project"]
        link = task["fact"]
        versions = _history(state, project, link["id"])
        if not versions:
            return False
        person, scope = _staff(state, project, task["role"], history=task.get("status") == "done")
        row = versions[-1]
        return (
            link.get("scope") == scope
            and task.get("office_owner") == person["id"]
            and task.get("office_binding") == assignment(state, person, project)
            and row["version"] == link["version"]
            and digest(row) == link["revision"]
            and _status(row, _suggestions(state, project)) == "current"
        )
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        # A damaged history must block this assignment, not disable the entire Office.
        return False


def _follow_up(state: Record, row: Record, role: str) -> Record:
    person, scope = _staff(state, row["project"], role)
    link = dict(id=row["id"], version=row["version"], revision=digest(row), scope=scope)
    tid = "fact-" + digest([link, role])[:24]
    if any(t["id"] == tid for t in state["tasks"]) or tid in state.get("drafts", {}):
        raise ValueError("Choose a staffed project role without an existing follow-up.")
    title = line(f"Review affected work for [fact:{row['id']}] v{row['version']}.")
    task = dict(id=tid, project=row["project"], title=title, role=role, status="open", fact=link)
    bind_task(state, task)
    state["tasks"].append(task)
    return dict(title=title, recipient=person["name"], task=tid)


def brain_action(state: Record, req: Record) -> Record:
    """Prepare a local candidate. The workspace transaction owns confirmation."""
    command = req.get("command")
    if (
        command not in ("fact", "fact-work")
        or set(req) - {"action"} != {"command", *COMPANY_FIELDS[command].split()}
        or req.get("action", "office-plan") != "office-plan"
        or not all(isinstance(value, str) for value in req.values())
        or "progress" in state
        or state.get("domain") == "software"
    ):
        raise ValueError("Check the local fact request.")
    project, fid = req["project"], req["id"]
    scope = _find(state["projects"], project)
    versions = _history(state, project, fid)
    if scope["status"] != "open" or req["version"] != str(len(versions)):
        raise ValueError("Choose an open project and the latest fact version.")
    evidence = _suggestions(state, project)
    if command == "fact-work":
        if not versions or _status(versions[-1], evidence) != "current":
            raise ValueError("Review the latest unexpired fact first.")
        return _follow_up(state, versions[-1], req["role"])

    version = len(versions) + 1
    row = dict(
        workspace=state["id"],
        project=project,
        id=fid,
        version=version,
        previous=digest(versions[-1]) if versions else None,
        recorded=_today().isoformat(),
        expires=req["expires"],
        title=line(req["title"]),
        source=line(req["source"]),
    )
    if _status(row, evidence) != "current":
        raise ValueError("Select current evidence in this project and a future expiry.")
    impacts = _impacts(state, project, fid)
    previous = f"Previous: {versions[-1]['title']}\n" if versions else ""
    preview = (
        f"{project} · {fid} v{version}\n{previous}{row['title']}\n"
        f"Source: {row['source']} · Expires {row['expires']} UTC\n"
        f"Affected work: {', '.join(impacts) or 'none'}"
    )
    state.setdefault("facts", {}).setdefault(project, {}).setdefault(fid, []).append(row)
    return dict(title=preview, recipient="Project Brain", impacts=impacts)
