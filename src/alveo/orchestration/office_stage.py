"""Bounded goal waves. Authorization covers only the exact bound chat drafts."""

import re
from pathlib import Path

from alveo.bootstrap.professions import Record, digest
from alveo.bootstrap.universal import _busy, _find, _work, busy_native
from alveo.orchestration.office_activity import visible_draft
from alveo.orchestration.office_codex import claim
from alveo.orchestration.office_handoff import outgoing
from alveo.orchestration.office_plans import _current, blocked, check_retry


def _goal(state: Record, task: str) -> list[Record]:
    if not re.fullmatch(r"goal-[a-f0-9]{24}-[1-9][0-9]*", task):
        raise ValueError("Choose a planned goal.")
    prefix = task.rsplit("-", 1)[0] + "-"
    tasks = [t for t in state["tasks"] if t["id"].startswith(prefix)]
    _find(tasks, task)
    waves: dict[int, list[str]] = {0: []}
    for i, t in enumerate(tasks, 1):
        wave = t["wave"]
        if (
            t["id"] != prefix + str(i)
            or wave < max(waves)
            or wave - 1 not in waves
            or t["needs"] != waves[wave - 1]
        ):
            raise ValueError("Check the original waves.")
        waves.setdefault(wave, []).append(t["id"])
    return tasks


def _scope(state: Record, tasks: list[Record]) -> tuple[str, str]:
    lines = []
    pins = []
    threads = set()
    roles = set()
    for t in tasks:
        role = t["role"]
        binding = state.get("chat_bindings", {}).get(role, {})
        thread = binding.get("thread")
        if (
            role == "coordinator"
            or role in roles
            or not thread
            or thread in threads
            or role not in state["skills"]
            or binding.get("employee") != t.get("office_owner")
            or not _current(state, t)
            or _find(state["projects"], t["project"])["status"] != "open"
        ):
            raise ValueError("Verify distinct bound chats, skills and assignments.")
        threads.add(thread)
        roles.add(role)
        message = outgoing(state, t)
        pins.append(
            [
                t["id"],
                role,
                t["office_binding"],
                state["skills"][role],
                message,
                t["needs"],
                t["wave"],
                t["criterion"],
                t["due"],
                t.get("reference"),
                t.get("retry"),
            ]
        )
        lines.append(
            f"Wave {t['wave']} · {role} · {t['project']} "
            f"· chat {digest(binding)[:12]} · {t['status']}\n{message}"
        )
    return digest([state["id"], pins]), "\n\n".join(lines)


def stage_plan(state: Record, task: str, *, command: str = "stage", apply: bool = False) -> Record:
    tasks = _goal(state, task)
    if command == "stage-pause":
        if (
            all(t["status"] == "done" for t in tasks)
            or not any(t.get("stage") for t in tasks)
            or all(t.get("stage_paused") for t in tasks)
        ):
            raise ValueError("No running stage.")
        if apply:
            for t in tasks:
                t["stage_paused"] = True
        title = "Pause all waves. Already claimed messages cannot be recalled."
    else:
        stage, summary = _scope(state, tasks)
        if command == "stage":
            if any(
                t["status"] != "open" or t.get("stage") or t["id"] in state.get("drafts", {})
                for t in tasks
            ):
                raise ValueError("Choose a fresh goal.")
        elif command != "stage-resume" or not all(t.get("stage") for t in tasks):
            raise ValueError("Choose a paused or amended stage.")
        if all(t["status"] == "done" for t in tasks):
            raise ValueError("Goal complete.")
        title = (
            summary + "\n\nQueue these messages once. Wait for acceptance between waves. "
            "Stop on changed text, missing permissions, decisions or uncertain delivery."
        )
        if apply:
            for t in tasks:
                if t["status"] == "paused" and command == "stage-resume":
                    t["status"] = "active" if t.get("stage_attempt") else "open"
                t.update(stage=stage, stage_paused=False)
    return dict(title=title, recipient="Bound Codex chats", task=tasks[0]["id"])


def _status(state: Record, tasks: list[Record]) -> str:
    if any(t.get("stage_paused") and t["status"] != "done" for t in tasks):
        return "paused"
    try:
        stamp, _ = _scope(state, tasks)
    except (ValueError, KeyError):
        return "blocked"
    if any(t.get("stage") != stamp for t in tasks):
        return "changed"
    for t in tasks:
        tid = t["id"]
        row = state.get("drafts", {}).get(tid)
        if t["role"] in busy_native(state) or any(
            d["task"] == tid and d["status"] in ("pending", "decline") for d in state["decisions"]
        ):
            return "blocked"
        attempt = t.get("stage_attempt", 0)
        if t.get("retry") and not visible_draft(state, t, "returned"):
            return "blocked"
        if t["status"] == "open" and not row and attempt == 0 and not t.get("retry"):
            continue
        if t["status"] == "active" and not row and t.get("retry") and attempt == 1:
            continue
        if (
            attempt != (2 if t.get("retry") else 1)
            or not row
            or row.get("provider") != "chat"
            or row.get("task") != tid
            or row.get("workspace") != state["id"]
            or row.get("employee") != t["office_owner"]
            or row.get("target") != state["chat_bindings"][t["role"]]["thread"]
            or row.get("role") != t["role"]
            or row.get("text") != outgoing(state, t)
            or blocked(state, t)
        ):
            return "blocked"
        if row["status"] == "uncertain":
            return "uncertain"
        if t["status"] == "done":
            if (
                row["status"] != "completed"
                or not row.get("answer")
                or t.get("draft_accepted") != digest(row)
            ):
                return "blocked"
        elif t["status"] != "active" or row["status"] not in ("queued", "completed"):
            return "blocked"
    pending = [t for t in tasks if t["status"] != "done"]
    if not pending:
        return "complete"
    if any(
        t["wave"] == pending[0]["wave"] and t["id"] not in state.get("drafts", {}) for t in pending
    ):
        return "ready"
    return "waiting"


def stages(state: Record) -> list[Record]:
    seen = set()
    results = []
    for t in state["tasks"]:
        if t.get("stage") and t["stage"] not in seen:
            seen.add(t["stage"])
            tasks = _goal(state, t["id"])
            results.append(
                dict(
                    task=tasks[0]["id"],
                    members=[m["id"] for m in tasks],
                    completed=sum(m["status"] == "done" for m in tasks),
                    status=_status(state, tasks),
                )
            )
    return results


def dispatchable(state: Record, task: Record) -> bool:
    if not task.get("stage"):
        return True
    return _status(state, _goal(state, task["id"])) in ("ready", "waiting")


def run_stage(root: Path, state: Record, req: Record, workspaces: Record) -> Record:
    task = req["task"]
    tasks = _goal(state, task)
    cmd = req["command"]
    if cmd == "advance":
        if _status(state, tasks) != "ready":
            raise ValueError("Check stage progress.")
        result: Record = dict(created=0)
    else:
        if cmd == "stage-resume" and any(
            t["status"] == "paused"
            and t.get("stage_attempt")
            and t["office_owner"] in _busy(workspaces)
            for t in tasks
        ):
            raise ValueError("Check paused assignments.")
        result = stage_plan(state, task, command=cmd, apply=True)
        if cmd == "stage-pause":
            return result
        status = _status(state, tasks)
        if status == "waiting" and cmd == "stage-resume":
            return result
        if status != "ready":
            raise ValueError("Review outstanding blockers.")
    wave = next(t["wave"] for t in tasks if t["status"] != "done")
    for t in tasks:
        tid = t["id"]
        if t["wave"] != wave or t["status"] == "done" or tid in state.get("drafts", {}):
            continue
        role = t["role"]
        if t["status"] == "open":
            _work(
                root, state, dict(action="task", command="start", role=role, task=tid), workspaces
            )
        button = dict(
            action="office",
            command="draft",
            role=role,
            task=tid,
            workspace=state["id"],
            revision=state["revision"],
            employee=t["office_owner"],
        )
        row = claim(state, dict(action="office-codex", mode="chat", request=button), None)
        check_retry(t, row)
        t["stage_attempt"] = 2 if t.get("retry") else 1
        if cmd == "advance":
            result["created"] += 1
    return result
