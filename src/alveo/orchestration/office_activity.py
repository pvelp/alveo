"""Read-only, selected Office history and version-pinned evidence."""

import base64
import hashlib
from pathlib import Path

from alveo.bootstrap.discovery import _discovery_root, _read, _safe_relative
from alveo.bootstrap.professions import Record, digest
from alveo.bootstrap.universal import _find
from alveo.orchestration.office_plans import blocked, route
from alveo.ui.universal_office import _image

_LIMIT = 8 * 1024 * 1024
_FORMATS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}


def visible_draft(state: Record, task: Record, attempt: str = "current") -> Record:
    if attempt not in ("current", "returned"):
        raise ValueError("Select an Office attempt.")
    collection = "drafts" if attempt == "current" else "returned"
    row: Record = state.get(collection, {}).get(task["id"], {})
    if (
        not row
        or row.get("workspace") != state["id"]
        or row.get("task") != task["id"]
        or blocked(state, task)
        or task["role"] != row["role"]
        or _find(state["employees"], task["role"], "role")["id"] != row["employee"]
        or (attempt == "returned" and task.get("retry") != route(row))
    ):
        return {}
    if attempt == "returned":
        if task.get("draft_returned") != digest(row):
            return {}
    elif task.get("office_owner") and (task["status"] == "done" or "draft_accepted" in task):
        if task["status"] != "done" or task.get("draft_accepted") != digest(row):
            return {}
    if row.get("provider") == "chat" and state.get("chat_bindings", {}).get(row["role"]) != {
        "thread": row["target"],
        "employee": row["employee"],
    }:
        return {}
    return row


def _messages(state: Record, project: str, employee: str) -> list[Record]:
    rows: list[Record] = []
    for task in reversed(state["tasks"]):
        if (
            not task.get("office_owner")
            or task["project"] != project
            or employee
            and employee != task["office_owner"]
            or blocked(state, task)
        ):
            continue
        for attempt in ("current", "returned"):
            row = visible_draft(state, task, attempt)
            if not row and (attempt == "returned" or task["id"] in state.get("drafts", {})):
                continue
            rows.append(
                dict(
                    task=task["id"],
                    role=task["role"],
                    attempt=attempt,
                    text=(
                        "Returned request with a reference"
                        if attempt == "returned"
                        else task["title"]
                    )
                    if task.get("reference")
                    else row.get("text", task["title"]),
                    status="returned"
                    if attempt == "returned"
                    else row.get("status", task["status"]),
                    reply=bool(row.get("status") == "completed" and row.get("answer")),
                )
            )
    return rows


def _files(state: Record, project: str, employee: str) -> list[Record]:
    files: list[Record] = []
    # LiveOffice loads a fresh status under lock, including source, component and
    # assignment checks. Keep unlinked deliveries out of every project selection.
    for key, versions in state["deliverables"].items():
        item = versions[-1]
        if item["status"] not in ("accepted", "pending"):
            continue
        scope = _find(state["tasks"], item["task"])["project"] if "task" in item else ""
        if scope != project:
            continue
        for name, part in item["components"].items():
            role = part["author"]
            if employee and item["assignments"][role] != employee:
                continue
            ext = Path(part["path"]).suffix.lower()
            files.append(
                dict(
                    delivery=key,
                    version=str(item["version"]),
                    component=name,
                    role=role,
                    status=item["status"],
                    size=part["size"],
                    image=ext in _FORMATS and part["size"] <= _LIMIT,
                )
            )
    return files


def activity(root: Path, state: Record, req: Record) -> Record:
    if type(req["revision"]) is not int or req["revision"] != state["revision"]:
        raise ValueError("Reopen the current activity.")
    project, employee = req["project"], req["employee"]
    if project:
        _find(state["projects"], project)
    if employee:
        _find(state["employees"], employee)
    if req["op"] == "activity":
        return dict(
            messages=_messages(state, project, employee), files=_files(state, project, employee)
        )
    if req["op"] == "activity-reply":
        task = _find(state["tasks"], req["task"])
        if (
            not task.get("office_owner")
            or task["project"] != project
            or employee
            and task["office_owner"] != employee
        ):
            raise ValueError("Select a current assignment.")
        row = visible_draft(state, task, req["attempt"])
        if row.get("status") != "completed" or not row.get("answer"):
            raise ValueError("No matching completed reply.")
        return dict(answer=row["answer"])
    if req["op"] != "activity-image" or not any(
        f["image"] and all(f[k] == req[k] for k in ("delivery", "version", "component"))
        for f in _files(state, project, employee)
    ):
        raise ValueError("Select a current image.")
    part = state["deliverables"][req["delivery"]][-1]["components"][req["component"]]
    path = _safe_relative(part["path"])
    with _discovery_root(root) as folder:
        data = _read(folder, path, _LIMIT)
    if hashlib.sha256(data).hexdigest() != part["sha256"]:
        raise ValueError("The selected file changed.")
    mime = _FORMATS[path.suffix.lower()]
    preview = _image(
        {"preview": f"data:image/{mime};base64," + base64.b64encode(data).decode("ascii")}
    )
    if not preview:
        raise ValueError("Unknown image.")
    return preview
