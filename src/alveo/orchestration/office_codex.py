"""One reviewed Office title through an isolated CLI or a trusted chat coordinator."""

from pathlib import Path

from alveo.bootstrap.professions import Record, digest
from alveo.orchestration.office_desktop import _check, record
from alveo.orchestration.office_navigation import target
from alveo.providers.runtimes.codex_client import CodexClient
from alveo.security.secrets import validate_task_text


def _answer(value: str) -> str:
    if not isinstance(value, str) or len(value.encode()) > 8192:
        raise ValueError("Provide a bounded text reply.")
    validate_task_text(value)
    return value


def claim(state: Record, request: Record, client: CodexClient | None) -> Record:
    from alveo.orchestration.office_handoff import outgoing

    button = request["request"]
    if (
        set(request) != {"action", "request", "mode"}
        or request["action"] != "office-codex"
        or set(button) != {"action", "command", "task", "workspace", "revision", "employee", "role"}
        or button["action"] != "office"
        or button["command"] != "draft"
        or type(button["revision"]) is not int
        or button["revision"] != state["revision"]
        or button["task"] in state.get("drafts", {})
    ):
        raise ValueError("Refresh Office and check the original delivery.")
    _check(state, button)
    task = next(t for t in state["tasks"] if t["id"] == button["task"])
    row = dict(button, text=outgoing(state, task), provider=request["mode"])
    if request["mode"] == "codex" and client is not None:
        identity = client.identity()
        pin = digest(identity)
        row.update(
            status="uncertain", name=f"Codex CLI · {pin[:12]}", version=identity["version"], pin=pin
        )
    elif request["mode"] == "chat":
        binding = state.get("chat_bindings", {}).get(button["role"])
        if not binding or binding["employee"] != button["employee"]:
            raise ValueError("Verify the employee's bound Codex chat first.")
        pin = digest(binding)
        row.update(
            status="queued",
            name=f"Bound chat · {pin[:12]}",
            version="bound",
            pin=pin,
            target=binding["thread"],
        )
    else:
        raise ValueError("Select an available Codex client.")
    state.setdefault("drafts", {})[task["id"]] = row
    return dict(row)


def send(root: Path, row: Record, client: CodexClient) -> Record:
    """Only the transaction that committed this CLI claim may dispatch."""
    from alveo.bootstrap.universal import _transaction

    def current() -> None:
        snapshot = _transaction(root, {"action": "status"}, office_session=True, optional=True)
        if (
            not snapshot
            or snapshot["workspace"]["revision"] != row["revision"] + 1
            or snapshot["workspace"]["drafts"].get(row["task"]) != row
        ):
            raise ValueError("The approved task changed.")
        _check(snapshot["workspace"], row)

    try:
        identity = client.identity()
        if (
            row["provider"] != "codex"
            or row["status"] != "uncertain"
            or digest(identity) != row["pin"]
        ):
            raise ValueError("Codex client or claim changed.")
        reply = client.send(row["text"].encode(), identity, current=current)
        status = "completed" if reply["status"] == "proposed" else "failed"
        return record(root, row, {"status": status, "answer": _answer(reply["answer"])})
    except (ValueError, OSError) as exc:
        raise ValueError("Uncertain Codex delivery. Do not send again.") from exc


def coordinate(root: Path, state: Record, request: Record) -> Record:
    """Require a fresh trusted host observation at both ends of a chat transfer."""
    row: Record = state["drafts"][request["task"]]
    action = request["action"]
    fields = {"action", "task", "thread"}
    if action == "office-report-chat":
        fields.update(("correlation", "answer"))
    if set(request) != fields or row.get("provider") != "chat":
        raise ValueError("Select one approved chat request.")
    _check(
        state, row, dispatch=action == "office-claim-chat", reconcile=action == "office-report-chat"
    )
    button = {key: row[key] for key in ("action", "workspace", "task", "role", "employee")}
    button.update(command="chat", revision=state["revision"])
    observed = target(root, state, {"request": button, "threads": [request["thread"]]})
    if observed["target"] != row["target"]:
        raise ValueError("Bound chat changed.")
    if action == "office-claim-chat" and row["status"] == "queued":
        row.update(status="uncertain", correlation=digest([row, state["revision"]]))
    elif (
        action == "office-report-chat"
        and row["status"] == "uncertain"
        and request["correlation"] == row["correlation"]
    ):
        row.update(status="completed", answer=_answer(request["answer"]))
    else:
        raise ValueError("Check the original claim. Do not send again.")
    return dict(row)
