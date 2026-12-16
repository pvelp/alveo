"""Small, offline-only view of the coordinator's last observed state."""

import json
import re
import time
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from typing import Any

from alveo.bootstrap.start_team import _binding

_STATES = set(
    "running ready review stale failed cancelled not-sent proposed approve request_changes "
    "test repair integrate checking patch combined-failure blocked exhausted "
    "waiting reserved applied reconcile".split()
)


def _entry(role: str, state: str, task: str | None = None) -> dict[str, str]:
    return {
        "role": role if re.fullmatch(r"[a-z][a-z0-9-]{0,62}", role) else "specialist",
        "state": state if state in _STATES else "unknown",
        "task": task if task and re.fullmatch(r"T[0-9]{3,8}", task) else "",
    }


def _profiles(people: list[dict[str, str]], health: dict[str, str]) -> list[dict[str, Any]]:
    profiles = []
    for row in people:
        role = row["role"]
        signal = health.get(role, "unknown")
        try:
            names, _ = _binding("general", "lead" if role == "coordinator" else role)
        except ValueError:
            names = ()
        profiles.append(
            {
                **row,
                "health": signal if signal in ("clear", "attention") else "unknown",
                "skills": list(names[:8]),
            }
        )
    return profiles


def project(board: dict[str, Any], health: dict[str, str] | None = None) -> dict[str, Any]:
    """Project allowlisted fields only. Keep parallel work separate from the avatar focus."""
    people = {"coordinator": _entry("coordinator", "ready")} if board.get("coordinator") else {}
    people.update({role: _entry(role, "ready") for role in board.get("members", {})})
    history = []
    work = []
    for row in board.get("results", []):
        item = _entry(row["role"], row["state"], row.get("task"))
        history.append(item)
        if row["role"] in people and not (
            "text_work" in board and row["state"] in ("review", "stale")
        ):
            people[row["role"]] = item
    for row in board.get("text_work", []):
        item = _entry(row["role"], row["state"], row.get("task"))
        work.append(item)
        if row["role"] in people:
            people[row["role"]] = item
    for row in board.get("code", {}).values():
        item = _entry(row["role"], row["next"], row.get("task"))
        work.append(item)
        if row["role"] in people:
            people[row["role"]] = item
    for row in board.get("pending", []):
        item = _entry(row["role"], row["state"], row.get("task"))
        work.append(item)
        people[row["role"]] = item
    return {
        "people": _profiles(list(people.values()), health or {}),
        "history": history,
        "work": work,
        "demo": False,
    }


def example() -> dict[str, Any]:
    people = [
        _entry("coordinator", "ready"),
        _entry("frontend", "running", "T018"),
        _entry("quality-reviewer", "running", "T017"),
        _entry("designer", "proposed", "T019"),
        _entry("backend", "checking", "T020"),
        _entry("qa", "patch", "T016"),
    ]
    return dict(
        people=_profiles(people, {"qa": "clear", "backend": "attention", "designer": "clear"}),
        work=people[1:],
        history=[
            _entry("qa", "proposed", "T016"),
            _entry("quality-reviewer", "approve", "T016"),
            _entry("frontend", "proposed", "T017"),
            _entry("backend", "proposed", "T020"),
            people[3],
        ],
        demo=True,
    )


def render(data: dict[str, Any]) -> str:
    resources = files("alveo.ui")
    page = resources.joinpath("office.html").read_text(encoding="utf-8")
    script = "\n".join(
        resources.joinpath(name).read_text(encoding="utf-8")
        for name in ("isometric.js", "office.js")
    )
    return page.replace("/*OFFICE*/", script).replace(
        "/*BOARD*/", json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    )


def snapshots(
    root: Path, store: Path, watch: bool = False, *, feature: str | None = None
) -> Iterator[dict[str, Any]]:
    """Refresh state under the same journal lock as team resume."""
    from alveo.orchestration.chat_context import Context
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history
    from alveo.orchestration.coordinator import _planning, _recorded
    from alveo.orchestration.office_requests import chat_pins

    binding = None
    while True:
        with chat_history(root, store) as log:
            if binding is not None and log.binding != binding:
                raise ValueError("Check the original journal.")
            binding = log.binding
            board = replay(log)
            data = board.status()
            context = Context()
            text_work: list[dict[str, object]] = []
            report = _recorded(log, store, board, context, text_work=text_work)
            data["text_work"] = text_work
            data["code"] = {
                i: {**row, "next": row["state"]} for i, row in enumerate(report["delivery"])
            }
            current = project(data, report["context_health"])
            if watch:
                current["chat"] = chat_pins(log, board, report, text_work)
            if feature is not None:
                current["queue"] = _planning(log, store, board, feature, report, office=True)[
                    "queue"
                ]
        yield current
        if not watch:
            return
        time.sleep(3)
