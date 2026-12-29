"""Small, offline-only view of the coordinator's last observed state."""

import json
import re
import time
from collections import deque
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING, Any

from alveo.bootstrap.start_team import _binding

if TYPE_CHECKING:
    from alveo.orchestration.chat_events import ChatLog
    from alveo.orchestration.chat_protocol import Board


_STATES = set(
    "running ready review stale failed cancelled not-sent proposed approve request_changes "
    "test repair integrate checking patch combined-failure blocked exhausted "
    "waiting reserved applied reconcile wave".split()
)

_ACTIONS = {
    "inspect": "Resolve the blocker and recheck the original scope.",
    "reconcile": "Check the original turn and receipt. Do not resend or cancel based on timing.",
    "application": "Check the patch receipt with the coordinator before any retry.",
    "patch": "Review the combined patch before applying it.",
    "review": "Arrange independent review of the proposal.",
    "test": "Review the test plan before running it.",
    "repair": "Check the remaining repair allowance.",
    "integrate": "Review the plan for combining and retesting the changes.",
    "scope": "Confirm the affected files and the checks before starting work.",
    "verify": "Verify the applied changes and update the canonical task after acceptance.",
    "assign": "Check current availability and review the proposed assignments.",
    "roster": "Review proposed team changes with the coordinator.",
    "connect": "Confirm the project journal and team before assigning work.",
    "select": "Review the next task and its prerequisites.",
}


def _decisions(report: dict[str, Any], feature: str | None = None) -> list[dict[str, str]]:
    """Keep only actionable role/task pairs. No instructions, patch pins or private paths."""
    from alveo.orchestration.coordinator import _STOP, _matching_patches

    eligible = None if feature is None else set(_matching_patches({**report, "feature": feature}))
    decisions = []
    for row in [*report["pending"], *report["delivery"], *report["review"]]:
        state = row["state"]
        if state == "patch" and eligible is not None and row["patch_sha256"] not in eligible:
            continue
        if state == "reconcile":
            action = "application"
        elif state == "reserved" or (
            state == "running" and report["watchdog"].get(row["role"]) in {"unknown", "overdue"}
        ):
            action = "reconcile"
        elif state in _STOP:
            action = "inspect"
        elif state == "patch" or (row.get("mode") != "balanced" and state in _ACTIONS):
            action = state
        else:
            continue
        item = _entry(row["role"], state, row["task"])
        decisions.append({"role": item["role"], "task": item["task"], "action": action})
    return decisions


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


def _history(log: "ChatLog") -> Iterator[dict[str, Any]]:
    """Merge separately verified patch receipts without changing chat replay."""
    from alveo.orchestration.chat_accept import application
    from alveo.orchestration.chat_protocol import Execution

    ordered: dict[int, dict[str, Any]] = dict(zip(log.record_sequences, log.records, strict=True))
    for record in log.records:
        if record.get("stage") != "integrate" or record.get("state") != "passed":
            continue
        integration = Execution.model_validate(record)
        prior = application(log, integration)
        position = log.integrations[integration.key][0]
        for sequence, state, created_at in (
            (prior.claim_sequence, "applying", prior.claim_time),
            (prior.receipt_sequence, "applied", prior.receipt_time),
        ):
            if sequence is None:
                continue
            if sequence <= position or sequence > log._head or sequence in ordered:
                raise ValueError("Check patch receipt order.")
            ordered[sequence] = {
                "kind": "application",
                "key": integration.key,
                "created_at": created_at,
                "state": state,
                "tokens": integration.tokens,
            }
            position = sequence
    for sequence in sorted(ordered):
        record = ordered[sequence]
        if sequence in log.record_times:
            record = {**record, "created_at": log.record_times[sequence]}
        yield record


def _elapsed_ms(start: str | None, end: str | None) -> float | None:
    if not start or not end:
        return None
    try:
        first, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
        if first.tzinfo is None or last.tzinfo is None or last < first:
            return None
        return (last - first) / timedelta(milliseconds=1)
    except (ValueError, TypeError, OverflowError):
        return None


def timeline(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Summarize chat receipts after validated replay, in journal order."""
    rows: deque[dict[str, Any]] = deque(maxlen=100)
    jobs: dict[str, tuple[str, str]] = {}
    starts: dict[tuple[str, ...], str | None] = {}
    members: dict[str, str] = {}
    total = 0

    def add(event: str, role: str = "", task: str = "") -> dict[str, Any]:
        nonlocal total
        total += 1
        rows.append({"event": event, "role": role, "task": task})
        return rows[-1]

    for record in records:
        kind = record["kind"]
        at = record.get("created_at")
        if kind == "claim":
            for role, thread in record["members"].items():
                members[thread] = _entry(role, "ready")["role"]
            if record.get("grant"):
                add("grant")
            if not record["pending"]:
                add("roster")
            for job in record["pending"]:
                who = _entry(job["role"], "reserved", job.get("task"))
                jobs[job["token"]] = who["role"], who["task"]
                starts["job", job["token"]] = at
                stage = job["code"]["stage"] if job.get("code") else "reserved"
                add("review-request" if stage == "review" else stage, who["role"], who["task"])
        elif kind in ("report", "reminder"):
            token = record["token"]
            row = add(record["state"] if kind == "report" else kind, *jobs[token])
            if kind == "report" and record["state"] != "running":
                row["elapsed_ms"] = _elapsed_ms(starts.pop(("job", token), None), at)
            if record.get("state") == "ready" and record.get("thread"):
                members[record["thread"]] = jobs[token][0]
        elif kind in ("execution", "application", "probe"):
            if kind == "probe":
                tokens = [record["token"]]
                prefix = "regression-"
                key = (
                    kind,
                    record["integration"],
                    record["token"],
                    record["path"],
                    record["packet"],
                )
            else:
                tokens = record["tokens"]
                prefix = record["stage"] + "-" if kind == "execution" else ""
                key = (kind, prefix, record["key"], *tokens)
            subject = jobs[tokens[0]] if len(tokens) == 1 else ("", "")
            row = add(prefix + record["state"], *subject)
            if record["state"] in ("checking", "applying"):
                starts[key] = at
            else:
                row["elapsed_ms"] = _elapsed_ms(starts.pop(key, None), at)
        elif kind == "activity":
            add(kind, members.get(record["thread"], ""))
        elif kind == "revoked":
            add(kind)
    return {"omitted": total - len(rows), "rows": list(rows)}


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
        decisions=[{"role": "qa", "task": "T016", "action": "patch"}],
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
    from alveo.orchestration.chat_context import CHECK_GUIDANCE

    resources = files("alveo.ui")
    page = resources.joinpath("office.html").read_text(encoding="utf-8")
    script = "\n".join(
        resources.joinpath(name).read_text(encoding="utf-8")
        for name in ("isometric.js", "pixel_room.js", "dashboard.js", "office.js")
    )
    script = script.replace("/*GUIDANCE*/", json.dumps(CHECK_GUIDANCE)).replace(
        "/*ACTIONS*/", json.dumps(_ACTIONS)
    )
    return page.replace("/*OFFICE*/", script).replace(
        "/*BOARD*/", json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    )


def board_view(
    log: "ChatLog", board: "Board", store: Path, watch: bool = False, feature: str | None = None
) -> dict[str, Any]:
    """Project one locked roster and its work together for either Office."""
    from alveo.orchestration.chat_context import Context
    from alveo.orchestration.coordinator import _decision, _next, _planning, _recorded
    from alveo.orchestration.office_requests import chat_pins

    data = board.status()
    context = Context()
    text_work: list[dict[str, object]] = []
    report = _recorded(log, store, board, context, text_work=text_work)
    data["text_work"] = text_work
    data["code"] = {i: {**row, "next": row["state"]} for i, row in enumerate(report["delivery"])}
    current = project(data, report["context_health"])
    current["timeline"] = timeline(_history(log))
    current["checks"] = {
        row["role"]: report["context_checks"][row["role"]]["reason"]
        for row in current["people"]
        if row["role"] in report["context_checks"]
    }
    current["decisions"] = _decisions(report, feature)
    if watch:
        current["chat"] = chat_pins(log, board, report, text_work)
    if feature is not None:
        report.update(_planning(log, store, board, feature, report, office=True))
        current["queue"] = report["queue"]
        if board.coordinator and not current["decisions"]:
            report["next"] = {"action": _next(report)}
            decision = _decision(report)
            action = decision["action"]
            if decision["owner_required"] and action in _ACTIONS:
                current["decisions"].append({"role": "coordinator", "task": "", "action": action})
    return current


def snapshots(
    root: Path, store: Path, watch: bool = False, *, feature: str | None = None
) -> Iterator[dict[str, Any]]:
    """Refresh state under the same journal lock as team resume."""
    from alveo.orchestration.chat_delivery import replay
    from alveo.orchestration.chat_events import chat_history

    binding = None
    while True:
        with chat_history(root, store) as log:
            if binding is not None and log.binding != binding:
                raise ValueError("Check the original journal.")
            binding = log.binding
            board = replay(log)
            current = board_view(log, board, store, watch, feature)
        yield current
        if not watch:
            return
        time.sleep(3)
