"""Assignment-local identity and explicitly selected private preferences."""

from alveo.bootstrap.professions import Record, digest, line
from alveo.bootstrap.role_library import playbook
from alveo.bootstrap.universal import _find


def assignment(state: Record, person: Record, project: str) -> str:
    """Keep unbound work distinct from every bound chat without exporting thread IDs."""
    role = person["role"]
    chat = state.get("chat_bindings", {}).get(role)
    return digest([state["id"], project, person["id"], role, chat])


def profile(state: Record, employee: str, project: str) -> Record:
    person = _find(state["employees"], employee)
    _find(state["projects"], project)
    scope = assignment(state, person, project)
    history = [
        {k: t[k] for k in ("id", "title", "status")}
        for t in reversed(state["tasks"])
        if t.get("office_owner") == employee
        and t.get("office_binding") == scope
        and t["role"] == person["role"]
        and t["project"] == project
    ]
    try:
        book = playbook(person["role"])
    except ValueError:
        book = {}
    guide = state["skills"].get(person["role"], {})
    return dict(
        playbook=book,
        guidance={k: guide[k] for k in ("origin", "version", "sha256") if k in guide},
        id=employee,
        role=person["role"],
        name=person["name"],
        project=project,
        avatar=digest(["avatar", employee])[:8],
        history=history[:30],
        assigned=len(history),
        completed=sum(t["status"] == "done" for t in history),
        notes=state.get("office_notes", {}).get(project, {}).get(scope, []),
    )


def remember(state: Record, req: Record) -> Record:
    employee, project = req["employee"], req["project"]
    person = _find(state["employees"], employee)
    if _find(state["projects"], project)["status"] != "open" or req["kind"] not in (
        "decision",
        "preference",
    ):
        raise ValueError("Select an open project and a note type.")
    text = line(req["text"])
    scope = assignment(state, person, project)
    notes = state.setdefault("office_notes", {}).setdefault(project, {}).setdefault(scope, [])
    if len(notes) >= 100:
        raise ValueError("Employee notes at capacity.")
    notes.append(dict(kind=req["kind"], text=text))
    return dict(title=f"{project} · {req['kind']}\n{text}", recipient=person["name"])
