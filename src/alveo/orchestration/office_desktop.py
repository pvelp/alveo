"""One owner-reviewed title per task. The browser never contacts Desktop."""

from pathlib import Path

from alveo.bootstrap.professions import Record, digest
from alveo.bootstrap.universal import busy_native
from alveo.orchestration.office_plans import blocked
from alveo.providers.runtimes.desktop import Desktop, validate_prompt


def _check(state: Record, row: Record, *, dispatch: bool = True, reconcile: bool = False) -> None:
    from alveo.orchestration.office_handoff import outgoing
    from alveo.orchestration.office_stage import dispatchable

    employees = [e["id"] for e in state["employees"] if e["role"] == row["role"]]
    tasks = [t for t in state["tasks"] if t["id"] == row["task"]]
    if (
        len(tasks) != 1
        or (
            dispatch
            and (
                row["role"] in busy_native(state)
                or ("text" in row and not dispatchable(state, tasks[0]))
            )
        )
        or (
            "text" in row and tasks[0].get("reference") and row["text"] != outgoing(state, tasks[0])
        )
        or (
            tasks[0]["status"] != "active"
            and not (
                reconcile
                and not dispatch
                and tasks[0]["status"] == "paused"
                and tasks[0].get("stage")
                and row.get("status") == "uncertain"
                and row.get("provider") == "chat"
            )
        )
        or tasks[0]["role"] != row["role"]
        or employees != [row["employee"]]
        or blocked(state, tasks[0])
        or state["id"] != row["workspace"]
        or row["role"] not in state["skills"]
        or any(
            d["task"] == row["task"] and d["status"] in ("pending", "decline")
            for d in state["decisions"]
        )
    ):
        raise ValueError("Confirm the active assignment and resolve owner decisions.")


def claim(state: Record, request: Record) -> Record:
    from alveo.orchestration.office_handoff import outgoing

    button = request["request"]
    if (
        set(request) != {"action", "request", "agent"}
        or set(button) != {"action", "command", "task", "workspace", "revision", "employee", "role"}
        or button["action"] != "office"
        or button["command"] != "draft"
        or type(button["revision"]) is not int
        or button["revision"] != state["revision"]
        or button["task"] in state.get("drafts", {})
    ):
        raise ValueError("Refresh Office. Check any previous dispatch before continuing.")
    _check(state, button)
    task = next(t for t in state["tasks"] if t["id"] == button["task"])
    text = outgoing(state, task)
    validate_prompt(text.encode(), "0" * 32)
    identity = Desktop().identity(request["agent"])
    row = dict(
        button,
        agent=identity["agent_id"],
        name=identity["agent_name"],
        version=identity["version"],
        pin=digest(identity),
        text=text,
        status="uncertain",
    )
    state.setdefault("drafts", {})[task["id"]] = row
    return dict(row)


def _identity(row: Record) -> dict[str, str]:
    identity = Desktop().identity(row["agent"])
    if digest(identity) != row["pin"]:
        raise ValueError("Desktop session or recipient changed. Check the original delivery.")
    return identity


def send(root: Path, row: Record) -> Record:
    from alveo.bootstrap.universal import _transaction

    def current() -> None:
        snapshot = _transaction(root, {"action": "status"}, office_session=True, optional=True)
        if (
            not snapshot
            or snapshot["workspace"]["revision"] != row["revision"] + 1
            or (snapshot["workspace"]["drafts"].get(row["task"]) != row)
        ):
            raise ValueError("The approved task changed.")
        _check(snapshot["workspace"], row)

    try:
        receipt = Desktop().send(
            row["agent"], row["text"].encode(), digest(row)[:32], _identity(row), current=current
        )
        return record(root, row, receipt)
    except (ValueError, OSError) as exc:
        raise ValueError("Uncertain delivery. Check OpenBot directly. Do not send again.") from exc


def record(root: Path, row: Record, response: Record) -> Record:
    from alveo.bootstrap.universal import _transaction

    result = _transaction(
        root,
        {"action": "office-reply", "task": row["task"]},
        office_session=True,
        update=(row, response),
    )
    if not result:
        raise ValueError("Missing office.")
    return result


def poll(root: Path, task: str, *, expected: Record | None = None) -> Record:
    from alveo.bootstrap.universal import _find, _transaction

    snapshot = _transaction(root, {"action": "status"}, office_session=True)
    if not snapshot:
        raise ValueError("Missing office.")
    row = snapshot["workspace"].get("drafts", {}).get(task)
    if expected is not None and (
        expected != row or snapshot["workspace"]["id"] != expected["workspace"]
    ):
        raise ValueError("Check the original workspace and receipt.")
    if not row or "delivery_id" not in row or row.get("provider", "openbot") != "openbot":
        raise ValueError("No verified receipt. Do not resend.")
    state = snapshot["workspace"]
    if blocked(state, _find(state["tasks"], task)):
        raise ValueError("Check the original draft assignment before polling.")
    if row.get("observed") and row["status"] not in ("queued", "running", "needs-person"):
        return {"state": "observed", "changed": False, "result": row}
    response = Desktop().status(row["agent"], row["delivery_id"], _identity(row))
    return record(root, row, response)
