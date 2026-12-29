"""On-demand preview and reservation for startup with a chat host."""

from pathlib import Path
from typing import Any

from alveo.orchestration.chat_protocol import Roster, Status
from alveo.orchestration.project_chats import coordinate, roster_call, roster_waves


def plan_roster(
    root: Path, store: Path, roster: Roster, existing: bool, capacity: int
) -> dict[str, Any]:
    members = {}
    if existing:
        board = coordinate(root, store, Status(action="status"))
        if board["pending"]:
            raise ValueError("Reconcile outstanding calls with team chat before startup.")
        if board["projectId"] and (
            board["projectId"] != roster.projectId or board["coordinator"] != roster.coordinator
        ):
            raise ValueError("Resume from the original project and coordinating chat.")
        assert isinstance(board["members"], dict)
        members = board["members"]
        if board["projectId"] and not members:
            raise ValueError("Review failed openings through team chat before starting again.")
        if members and set(members) != set(roster.roles):
            raise ValueError("Resume the original roster or extend it through team chat.")
    calls = [
        roster_call(roster, role, "{correlation-token}")
        for role in roster.roles
        if role not in members
    ]
    return {
        "state": "preview",
        "members": members,
        "coordinator": roster.coordinator,
        "projectId": roster.projectId,
        "calls": calls,
        "waves": roster_waves(calls, capacity),
    }


def reserve_roster(
    root: Path, store: Path, roster: Roster, intent: dict[str, Any]
) -> dict[str, object]:
    live = coordinate(root, store, roster)
    if live["state"] == "unchanged" and intent["members"] == live.get("members"):
        return {"state": "unchanged", "members": intent["members"], "calls": []}
    calls = live["calls"]
    if (
        live.get("recovery")
        or not isinstance(calls, list)
        or not calls
        or len(calls) != len(intent["calls"])
        or live.get("waves") != intent["waves"]
    ):
        raise ValueError("Chat roster changed.")
    for call, template in zip(calls, intent["calls"], strict=True):
        token = call["token"]
        expected = {
            **template,
            "token": token,
            "args": {
                **template["args"],
                "prompt": template["args"]["prompt"].replace("{correlation-token}", token),
            },
        }
        if call != expected:
            raise ValueError("Chat greeting changed.")
    return coordinate(root, store, roster, str(live["digest"]))
