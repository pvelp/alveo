"""Owner mappings to observed Codex threads. No client calls or transcript access."""

from pathlib import Path
from uuid import UUID

from alveo.bootstrap.professions import Record, line


def _identity(root: Path, thread: Record) -> str:
    if set(thread) != {"id", "cwd", "title"} or thread["cwd"] != str(root):
        raise ValueError("Select chat metadata from this exact project.")
    key = line(thread["id"])
    if str(UUID(key)) != key or not UUID(key).int:
        raise ValueError("Select an exact thread identifier.")
    line(thread["title"])
    return key


def bind(root: Path, state: Record, req: Record) -> Record:
    role, person = req["role"], req["employee"]
    assigned = [e for e in state["employees"] if e["role"] == role]
    if len(assigned) != 1 or assigned[0]["id"] != person:
        raise ValueError("Refresh the employee assignment.")
    thread = req["thread"]
    key = _identity(root, thread)
    bindings = state.setdefault("chat_bindings", {})
    if any(r != role and b["thread"] == key for r, b in bindings.items()):
        raise ValueError("That thread is already assigned.")
    bindings[role] = {"employee": person, "thread": key}
    return {"role": role, "employee": person, "thread": key, "title": thread["title"]}


def target(root: Path, state: Record, req: Record) -> Record:
    """Only trusted host metadata goes in threads. Browser requests carry no target."""
    button = req["request"]
    if (
        set(button) != {"action", "workspace", "revision", "task", "role", "employee", "command"}
        or button["action"] != "office"
        or button["command"] != "chat"
        or button["workspace"] != state["id"]
        or type(button["revision"]) is not int
        or button["revision"] != state["revision"]
    ):
        raise ValueError("Refresh the Office chat request.")
    role = button["role"]
    record = state.get("chat_bindings", {}).get(role)
    tasks = [t for t in state["tasks"] if t["id"] == button["task"]]
    people = [e["id"] for e in state["employees"] if e["role"] == role]
    if (
        not record
        or record["employee"] != button["employee"]
        or people != [record["employee"]]
        or len(tasks) != 1
        or tasks[0]["role"] != role
    ):
        raise ValueError("Check the employee, task and approved chat mapping.")
    matches = [t for t in req["threads"] if t["id"] == record["thread"]]
    if len(matches) != 1:
        raise ValueError("Require one current host observation of the assigned chat.")
    return {
        "target": _identity(root, matches[0]),
        "tool": "navigate_to_codex_page",
        "title": matches[0]["title"],
        "sent": False,
        "opened": False,
    }
