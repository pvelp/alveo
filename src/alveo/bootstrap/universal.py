"""Owner-local workspaces. Recompute the exact proposal under lock before commit."""

import fcntl
import json
import math
import os
import stat
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from alveo.bootstrap.discovery import _root_path
from alveo.bootstrap.professions import Record, digest, key, line, practice, proposal
from alveo.bootstrap.project import registration_status
from alveo.config.loader import _json_mapping, _reject_json_constant, _validate_text
from alveo.providers.runtimes.codex_client import CodexClient

_STORE_BYTES = 16_777_216


def _journal_stat(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _check_journal(expected: os.stat_result | None, current: os.stat_result | None) -> None:
    if expected is None and current is None:
        return
    if (
        expected is None
        or current is None
        or not os.path.samestat(expected, current)
        or expected.st_size != current.st_size
        or expected.st_mtime_ns != current.st_mtime_ns
        or expected.st_ctime_ns != current.st_ctime_ns
        or expected.st_uid != current.st_uid
        or expected.st_mode != current.st_mode
        or expected.st_nlink != current.st_nlink
    ):
        raise ValueError("Workspace journal changed. Reopen the project and review it again.")


def _journal_number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Non-finite number.")
    # A finite parse can still round a previous writer's decimal to a
    # different number (including zero) when the store is serialized.
    rendered = repr(value)
    if rendered != text and Decimal(text) != Decimal(rendered):
        raise ValueError("Inexact journal number.")
    return value


def _read_journal(path: Path, meta: os.stat_result) -> Record:
    """Validate all projects because a single write serializes the whole store."""
    if (
        not stat.S_ISREG(meta.st_mode)
        or meta.st_uid != os.getuid()
        or meta.st_mode & 0o077
        or meta.st_nlink != 1
        or meta.st_size > _STORE_BYTES
    ):
        raise ValueError("Unsafe workspace store.")
    with os.fdopen(os.open(path, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK), "rb") as stream:
        _check_journal(meta, os.fstat(stream.fileno()))
        raw = stream.read(_STORE_BYTES + 1)
        _check_journal(meta, os.fstat(stream.fileno()))
    _check_journal(meta, _journal_stat(path))
    if len(raw) != meta.st_size:
        raise ValueError("Workspace journal changed.")
    try:
        data = json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=_json_mapping,
            parse_constant=_reject_json_constant,
            parse_float=_journal_number,
        )
        _validate_text(data)
        if isinstance(data, dict):
            return data
    except (ValueError, RecursionError, OverflowError, InvalidOperation):
        pass
    raise ValueError("Invalid workspace journal. Check the original file before continuing.")


def _find(rows: list[Record], value: Any, field: str = "id") -> Record:
    matches = [row for row in rows if row[field] == value]
    if len(matches) != 1:
        raise ValueError("Select exactly one known record.")
    return matches[0]


def busy_native(workspace: Record) -> set[str]:
    return {
        t["role"]
        for t in workspace.get("progress", {}).get("work", [])
        if t["state"] in {"reserved", "running", "reconcile", "unknown"}
    }


def _busy(all_states: Record) -> set[str]:
    """Only share availability across workspaces, never assignment details."""
    busy: set[str] = set()
    for workspace in all_states.values():
        active = {t["role"] for t in workspace["tasks"] if t["status"] == "active"}
        active.update(busy_native(workspace))
        busy.update(e["id"] for e in workspace["employees"] if e["role"] in active)
    return busy


def _decision(state: Record, req: Record) -> None:
    task = _find(state["tasks"], req["task"])
    if task["status"] == "done":
        raise ValueError("Select an open task.")
    if "outcome" in req:
        decision = _find(state["decisions"], req["id"])
        if (
            decision["status"] != "pending"
            or decision["task"] != task["id"]
            or req["outcome"] not in ("approve", "decline")
        ):
            raise ValueError("Check pending decision.")
        decision.update(status=req["outcome"])
        if req["outcome"] == "decline":
            task["status"] = "paused"
    else:
        name = key(req["id"])
        if any(row["id"] == name for row in state["decisions"]):
            raise ValueError("Decision already exists.")
        for old in state["decisions"]:
            if old["task"] == task["id"] and old["status"] == "decline":
                old["status"] = "superseded"
        state["decisions"].append(
            {
                "id": name,
                "task": task["id"],
                "question": line(req["question"]),
                "status": "pending",
            }
        )


def _work(root: Path, state: Record, req: Record, all_states: Record) -> Record:
    action = req["action"]
    projects = state["projects"]
    employees = state["employees"]
    tasks = state["tasks"]
    if action == "brief":
        for field, value in req["answers"].items():
            if field not in state["brief"]:
                raise ValueError("Unknown brief field.")
            state["brief"][field] = line(value)
        if "outcome" in req["answers"] and "company_starters" not in state:
            first = _find(tasks, "first")
            if first["status"] != "open":
                raise ValueError("Revise the brief before starting the first task.")
            first["title"] = state["brief"]["outcome"]
    elif action == "project":
        parent = _find(projects, req["parent"])
        pid = key(req["id"])
        if any(p["id"] == pid for p in projects) or parent["status"] != "open":
            raise ValueError("Choose a new project ID and open parent.")
        projects.append(
            {
                "id": pid,
                "name": line(req["name"]),
                "department": parent["department"],
                "parent": parent["id"],
                "status": "open",
            }
        )
    elif action == "close":
        project = _find(projects, req["id"])
        if any(t["project"] == project["id"] and t["status"] != "done" for t in tasks) or any(
            p["parent"] == project["id"] and p["status"] != "closed" for p in projects
        ):
            raise ValueError("Resolve open work first.")
        project["status"] = "closed"
    elif action == "department":
        name = key(req["id"])
        if name in state["departments"] or any(p["id"] == name for p in projects):
            raise ValueError("Choose a distinct department.")
        state["departments"].append(name)
        projects.append(
            {
                "id": name,
                "name": line(req["name"]),
                "department": name,
                "parent": None,
                "status": "open",
            }
        )
    elif action == "profession":
        role = key(req["role"])
        dept = req["department"]
        if role in state["roles"] or dept not in state["departments"]:
            raise ValueError("Choose a new role and a known department.")
        method = {k: line(req[k]) for k in ("duties", "limits", "criteria")}
        state["roles"].append(role)
        if role in state["unfilled"]:
            state["unfilled"].remove(role)
        employees.append(
            {
                "role": role,
                "name": line(req.get("name", role)),
                "department": dept,
                "id": "person-" + digest([state["id"], role])[:16],
            }
        )
        state["skills"][role] = {
            **method,
            "origin": "owner",
            "version": "1.0.0",
            "sha256": digest(method),
            "grants": [],
        }
    elif action in ("reuse", "detach"):
        emp = _find(employees, req["role"], "role")
        if any(t["status"] == "active" and t["role"] == emp["role"] for t in tasks):
            raise ValueError("Pause active assignments before changing employees.")
        state.get("chat_bindings", {}).pop(emp["role"], None)
        original = "person-" + digest([state["id"], emp["role"]])[:16]
        if action == "detach":
            emp.update(id=original, name=emp["role"])
        else:
            other = all_states[req["from"]]
            source = _find(other["employees"], req["employee"])
            if other["id"] == state["id"] or source["role"] != emp["role"]:
                raise ValueError("Choose a matching employee from a different project.")
            emp.update(id=source["id"], name=source["name"])
    elif action == "lead":
        member = _find(employees, req["role"], "role")
        if member["department"] != req["department"]:
            raise ValueError("Choose a member of the department.")
        state.setdefault("leads", {})[member["department"]] = member["role"]
    elif action == "assign":
        project = _find(projects, req["project"])
        role = _find(employees, req["role"], "role")["role"]
        tid = key(req["id"])
        if project["status"] != "open" or any(t["id"] == tid for t in tasks):
            raise ValueError("Choose an open project and a unique task ID.")
        tasks.append(
            {
                "id": tid,
                "project": project["id"],
                "title": line(req["title"]),
                "role": role,
                "status": "open",
            }
        )
    elif action in ("office", "task"):
        if action == "office" and req["workspace"] != state["id"]:
            raise ValueError("Wrong Office project.")
        t = _find(tasks, req["task"])
        if t["role"] != req["role"]:
            raise ValueError("Assignment changed.")
        person = _find(employees, t["role"], "role")
        if action == "office" and (
            type(req.get("revision")) is not int
            or req.get("employee") != person["id"]
            or req.get("revision") != state["revision"]
        ):
            raise ValueError("Refresh the Office snapshot before continuing.")
        cmd = req["command"]
        if cmd == "chat":
            return {
                "recipient": person,
                "task": t["id"],
                "state": "verify-client-binding",
                "sent": False,
            }
        if t["status"] == "done" or (action == "office" and cmd not in ("pause", "correct")):
            raise ValueError("Unsupported transition.")
        if cmd in ("start", "finish") and any(
            d["task"] == t["id"] and d["status"] in ("pending", "decline")
            for d in state["decisions"]
        ):
            raise ValueError("Resolve the pending decision.")
        if cmd == "start":
            from alveo.orchestration.office_plans import blocked

            if blocked(state, t):
                raise ValueError("Review prerequisites and employee binding.")
            if t["role"] not in state["skills"]:
                raise ValueError("Restore a reviewed procedure before starting.")
            busy = _busy(all_states)
            if person["id"] in busy:
                free = [e["role"] for e in employees if e["id"] not in busy]
                raise ValueError("Employee busy. Available roles: " + ", ".join(free))
        if cmd == "finish":
            from alveo.domain.deliverables import operate

            if "office_owner" in t:
                raise ValueError("Review and accept this draft in Office.")
            latest = operate(root, state, {"action": "inspect", "id": req["deliverable"]})
            if (
                t["status"] != "active"
                or latest.get("task") != t["id"]
                or latest["status"] != "accepted"
                or latest["author"] != t["role"]
            ):
                raise ValueError("Require the employee's reviewed result.")
            t["delivery"] = [req["deliverable"], latest["version"]]
        t["status"] = {
            "start": "active",
            "finish": "done",
            "pause": "paused",
            "correct": "correction",
            "delay": "delayed",
            "wait": "waiting",
        }[cmd]
    elif action == "note":
        employee = _find(employees, req["role"], "role")
        project = _find(projects, req["project"])
        state.setdefault("memory", {}).setdefault(project["id"], {}).setdefault(
            employee["id"], []
        ).append(line(req["text"]))
    elif action == "capabilities":
        if "id" in req:
            from alveo.domain.deliverables import operate

            member = _find(employees, req["role"], "role")
            item = operate(root, state, {"action": "inspect", "id": req["id"]})
            if (
                type(req.get("version")) is not int
                or item["version"] != req["version"]
                or item["status"] not in ("pending", "accepted")
                or item["assignments"].get(member["role"]) != member["id"]
                or member["role"] not in state["skills"]
            ):
                raise ValueError("Select an assigned professional and current delivery.")
            return {
                "verified": sorted(item["components"]),
                "tool": "local-file-inspection",
                "execution_authorized": False,
            }
        return {
            "tools": {
                role: practice(role) for role, skill in state["skills"].items() if skill.get("tool")
            },
            "execution_authorized": False,
        }
    elif action == "handoff":
        task = _find(tasks, req["task"])
        emp = _find(employees, task["role"], "role")
        guide = state["skills"].get(task["role"])
        if any(
            d["task"] == task["id"] and d["status"] in ("pending", "decline")
            for d in state["decisions"]
        ):
            raise ValueError("Resolve the pending decision.")
        from alveo.orchestration.office_plans import blocked

        if not guide or task["status"] != "active" or blocked(state, task):
            raise ValueError("Confirm an active assignment and available guidance.")
        if guide.get("origin") == "alveo/professions":
            current = practice(emp["role"])
            if any(current[k] != guide.get(k) for k in ("sha256", "version", "procedure", "tool")):
                raise ValueError("Review updated professional guidance before handoff.")
            guide = current
        return {
            "employee": emp,
            "task": task,
            "procedure": guide,
            "brief": state["brief"],
            "notes": state.get("memory", {}).get(task["project"], {}).get(emp["id"], []),
            "sent": False,
            "grants": [],
        }
    elif action == "decision":
        _decision(state, req)
    elif action == "withdraw":
        skill = state["skills"][req["role"]]
        if skill["sha256"] != req["sha256"]:
            raise ValueError("Skill revision changed.")
        del state["skills"][req["role"]]
    else:
        raise ValueError("Unsupported work action.")
    return {"action": action}


def _reopen(state: Record) -> None:
    for task in state["tasks"]:
        if task.get("delivery"):
            delivery, version = task["delivery"]
            current = state["deliverables"][delivery][-1]
            if current["version"] != version or current["status"] != "accepted":
                task["status"] = "correction"
                task.pop("delivery")
                parent = task["project"]
                while parent:
                    project = _find(state["projects"], parent)
                    project["status"] = "open"
                    parent = project["parent"]


def _refresh(root: Path, state: Record, *, deliveries: set[str] | None = None) -> None:
    from alveo.domain.deliverables import operate

    for name, history in state["deliverables"].items():
        if deliveries is not None and name not in deliveries:
            continue
        if history[-1]["status"] in ("accepted", "pending"):
            current = operate(root, state, {"action": "inspect", "id": name})
            if current["status"] == "stale":
                history[-1].update(status="stale", recheck=current["recheck"])
    _reopen(state)


def _operate(
    root: Path, state: Record, req: Record, all_states: Record, client: CodexClient | None
) -> Record:
    if req["action"] == "company-work":
        from alveo.knowledge.company_intake import selected_documents

        return selected_documents(root, state, req)
    if req["action"] in ("source", "submit", "review", "inspect"):
        from alveo.domain.deliverables import operate

        if req["action"] == "submit":
            previous = state["deliverables"].get(req["id"])
            if previous and previous[-1].get("task") != req.get("task"):
                raise ValueError("Preserve the original assignment.")
            if "task" in req:
                assignment = _find(state["tasks"], req["task"])
                if "office_owner" in assignment:
                    raise ValueError("Keep Office drafts separate from deliverables.")
                if assignment["role"] != req["author"] or assignment["status"] != "active":
                    raise ValueError("Start this author's assigned work before submitting.")
        output = operate(root, state, req)
        if req["action"] == "submit" and "task" in req:
            state["deliverables"][req["id"]][-1]["task"] = req["task"]
            output["task"] = req["task"]
        if req["action"] != "inspect":
            _reopen(state)
        return output
    if req["action"] == "operations":
        from alveo.orchestration.business import operate as operation

        return operation(root, state, req)
    if req["action"] == "office-codex":
        from alveo.orchestration.office_codex import claim as codex_claim

        return codex_claim(state, req, client)
    if req["action"] in ("office-claim-chat", "office-report-chat"):
        from alveo.orchestration.office_codex import coordinate

        return coordinate(root, state, req)
    if req["action"] == "office-queue":
        from alveo.orchestration.office_desktop import _check

        queued = []
        for t in state["tasks"]:
            row = state.get("drafts", {}).get(t["id"], {})
            if row.get("provider") != "chat" or row.get("status") != "queued":
                continue
            if (
                row["task"] != t["id"]
                or row["role"] != t["role"]
                or state.get("chat_bindings", {}).get(t["role"])
                != {"thread": row["target"], "employee": row["employee"]}
            ):
                continue
            try:
                _check(state, row)
            except ValueError:
                continue
            queued.append(dict(task=t["id"], role=t["role"], target=row["target"]))
        return {"queued": queued}
    if req["action"] == "office-openbot":
        from alveo.orchestration.office_desktop import claim

        return claim(state, req)
    if req["action"] == "bind-chat":
        from alveo.orchestration.office_navigation import bind

        return bind(root, state, req)
    if req["action"] == "office-target":
        from alveo.orchestration.office_navigation import target

        return target(root, state, req)
    if req["action"] == "dashboard":
        from copy import deepcopy

        from alveo.ui.universal_office import dashboard

        snapshot = deepcopy(state)
        _refresh(root, snapshot)
        return dashboard(snapshot)
    if req["action"] == "office-view":
        from copy import deepcopy

        from alveo.bootstrap.work_review import office
        from alveo.orchestration.office_plans import blocked

        snapshot = deepcopy(state)
        _refresh(root, snapshot)
        if any(blocked(snapshot, _find(snapshot["tasks"], tid)) for tid in req.get("drafts", [])):
            raise ValueError("Check the original draft assignment before export.")
        return office(root, snapshot, req, all_states)
    if req["action"] == "evaluate":
        from alveo.bootstrap.work_review import evaluate

        return evaluate(state, req)
    return _work(root, state, req, all_states)


def workspace(
    root: Path,
    req: Record,
    approval: str | None = None,
    *,
    optional: bool = False,
    client: CodexClient | None = None,
) -> Record | None:
    if req.get("action") == "office-reply":
        from alveo.orchestration.office_desktop import poll

        if approval or set(req) != {"action", "task"} or not isinstance(req["task"], str):
            raise ValueError("Select just the task to check.")
        return poll(root, req["task"])
    if req.get("action") == "company-work" and req.get("command") == "fact-documents":
        result = _transaction(root, req, approval)
        if not result:
            raise ValueError("Select an existing business workspace.")
        return {k: v for k, v in result.items() if k in ("state", "changed", "digest", "result")}
    if req.get("action") in ("company", "company-view", "company-work"):
        from alveo.bootstrap.company import route

        return route(root, req, approval)
    host = req.get("action") in ("office-queue", "office-claim-chat", "office-report-chat")
    result = _transaction(
        root, req, approval, optional=optional, client=client, office_session=host
    )
    if (
        result
        and result["state"] == "saved"
        and req.get("action") == "office-codex"
        and req["mode"] == "codex"
        and client
    ):
        from alveo.orchestration.office_codex import send as send_cli

        return send_cli(root, result["result"], client)
    if result and result["state"] == "saved" and req.get("action") == "office-openbot":
        from alveo.orchestration.office_desktop import send

        return send(root, result["result"])
    if result and "workspace" in result:
        result["workspace"] = {
            k: v
            for k, v in result["workspace"].items()
            if k not in ("business_reports", "business_imports", "business_import_head")
        }
    return result


def _transaction(
    root: Path,
    req: Record,
    approval: str | None = None,
    *,
    optional: bool = False,
    client: CodexClient | None = None,
    office_session: bool = False,
    update: tuple[Record, Record] | None = None,
    include_capacity: bool = False,
    import_scope: bool = False,
) -> Record | None:
    root = _root_path(root)
    if root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError("Use the original directory.")
    home = Path.home()
    native = office_session and registration_status(root)["status"] == "registered"
    path = home / (".alveo-office-v1.json" if native else ".alveo-workspaces-v1.json")
    uid = "work-" + digest([str(root), root.stat().st_dev, root.stat().st_ino])[:20]
    if optional and not native and not os.path.lexists(path):
        return None
    lock = os.open(home, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        meta = _journal_stat(path)
        states: Record = _read_journal(path, meta) if meta is not None else {}
        if any(
            not isinstance(row, dict) or (not native and row.get("id") != slot)
            for slot, row in states.items()
        ):
            raise ValueError("Check workspace identities before opening the journal.")
        action = req.get("action", "create")
        registration = registration_status(root)
        state = states.get(uid)
        if import_scope:
            if (
                not office_session
                or action != "status"
                or native
                or registration["status"] == "registered"
                or not state
                or approval is not None
                or update is not None
            ):
                raise ValueError("Check the original local business workspace.")
            # The Office import dialog only needs identity and team membership.
            # A normal status refresh can read unrelated deliverables.
            identity = {k: state[k] for k in ("id", "revision", "domain", "projects")}
            return dict(workspace=identity)
        if action == "company-work" and registration["status"] == "registered":
            raise ValueError("Keep registered projects under their coordinator.")
        if native:
            from alveo.orchestration.project_office import project_state

            if registration["status"] != "registered" or action not in (
                "status",
                "assign",
                "task",
                "office-openbot",
                "office-codex",
                "office-reply",
                "office-queue",
                "office-plan",
                "office-claim-chat",
                "office-report-chat",
            ):
                raise ValueError("Check the registered Office project.")
            state = project_state(
                root,
                registration,
                states,
                progress=(
                    action
                    in ("office-codex", "office-openbot", "office-claim-chat", "office-queue")
                    or optional
                    and action == "status"
                    or action == "office-plan"
                    and req.get("command")
                    in ("goal", "stage", "stage-pause", "stage-resume", "advance")
                    or action == "task"
                    and req.get("command") == "start"
                ),
            )
            uid = state["id"]
            if action == "assign" and req.get("role") not in state["skills"]:
                raise ValueError("Select a bound employee.")
        elif state is None and optional:
            return None
        elif registration["status"] == "registered":
            raise ValueError("Resume the registered software project.")
        result: Record = {}
        if state is None:
            if action == "company":
                from alveo.bootstrap.company import company_plan, summary

                state = company_plan(root, uid, req)
                result = summary(state)
            elif action == "create":
                state = proposal(uid, req)
            else:
                raise ValueError("Start this workspace first.")
            states[uid] = state
        elif update is not None:
            row, response = update
            stored = state["drafts"][req["task"]]
            if stored != row or (
                row.get("provider") != "codex"
                and stored.get("delivery_id", response["delivery_id"]) != response["delivery_id"]
            ):
                raise ValueError("Delivery changed. Refresh the original receipt.")
            stored.update(response, observed="delivery_id" in row or row.get("provider") == "codex")
            if stored == row:
                return {"state": "observed", "changed": False, "result": stored}
            state["revision"] += 1
            result = stored
        elif action == "company":
            from alveo.bootstrap.company import summary

            if approval is not None:
                raise ValueError("This workspace already exists.")
            return dict(state="resume", changed=False, result=summary(state))
        elif action in ("status", "create"):
            _refresh(root, state)
            if approval is not None:
                raise ValueError("Resume without replaying approval.")
            result = {"state": "resume", "changed": False, "workspace": state}
            if include_capacity and office_session and not native:
                # Match the start check using this same locked journal. Only expose
                # an availability bit for members, never another workspace's data.
                active = _busy(states)
                result["busy_roles"] = frozenset(
                    p["role"] for p in state["employees"] if p["id"] in active
                )
            return result
        else:
            from alveo.orchestration.office_plans import APPLICATION_FIELDS

            app_change = action == "office-plan" and req.get("command") in APPLICATION_FIELDS
            if action in (
                "office-openbot",
                "office-codex",
                "office-claim-chat",
                "office-report-chat",
                "office-queue",
                "task",
                "office",
                "assign",
                "close",
                "decision",
                "handoff",
                "operations",
                "office-plan",
            ):
                selected = None
                if action in ("office-queue", "office-claim-chat", "office-report-chat"):
                    from alveo.orchestration.office_handoff import referenced_deliveries

                    selected = referenced_deliveries(state, req)
                # A file preview must never inspect or refresh unrelated deliverables.
                if not app_change:
                    _refresh(root, state, deliveries=selected)
            before = digest(state)
            workspaces = {uid: state} if native else states
            if action == "office-plan" and office_session:
                from alveo.orchestration.office_plans import operate as office_operation

                busy = (
                    _busy(workspaces)
                    if req["command"] in ("goal", "meeting", "company-plan")
                    else None
                )
                result = office_operation(state, req, busy=busy, root=root, workspaces=workspaces)
            else:
                if (
                    action in ("task", "office")
                    and req.get("command") != "chat"
                    and _find(state["tasks"], req["task"]).get("stage")
                ):
                    raise ValueError("Pause or resume the entire stage.")
                if action in ("office-codex", "office-openbot") and _find(
                    state["tasks"], req["request"]["task"]
                ).get("stage"):
                    raise ValueError("Use the approved stage route.")
                result = _operate(root, state, req, workspaces, client)
                if action == "assign" and office_session:
                    from alveo.orchestration.office_plans import bind_task

                    bind_task(state, _find(state["tasks"], req["id"]))
                if action in ("office-codex", "office-openbot"):
                    from alveo.orchestration.office_plans import check_retry

                    check_retry(_find(state["tasks"], result["task"]), result)
            if before == digest(state):
                if approval is not None and app_change:
                    raise ValueError("The source changed. Review the current observations.")
                return {"state": "observed", "changed": False, "result": result}
            state["revision"] += 1
        token = digest([req, state, result])
        if update is None and approval is None:
            return {
                "state": "preview",
                "workspace": state,
                "digest": token,
                "result": result,
                "changed": False,
            }
        if update is None and token != approval:
            raise ValueError("Workspace preview changed. Review it again.")
        if native:
            states[uid] = {
                k: state[k]
                for k in ("tasks", "drafts", "revision", "cycles", "office_notes", "returned")
                if k in state
            }
        data = json.dumps(states, ensure_ascii=False, allow_nan=False).encode()
        if len(data) > _STORE_BYTES:
            raise ValueError("Workspace storage limit reached.")
        with tempfile.NamedTemporaryFile(dir=home, delete=False) as f:
            try:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
                _check_journal(meta, _journal_stat(path))
                os.replace(f.name, path)
                os.fsync(lock)
            finally:
                Path(f.name).unlink(missing_ok=True)
        if req.get("action") == "operations" and req.get("op") == "handoff":
            from alveo.providers.work_receipts import envelope

            result["envelope"] = envelope(result)
        return {"state": "saved", "changed": True, "workspace": state, "result": result}
    except (KeyError, IndexError, TypeError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError("Invalid workspace action or missing field.") from exc
    finally:
        os.close(lock)
