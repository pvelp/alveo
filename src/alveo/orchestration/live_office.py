"""One private Office session. The browser never supplies a workspace or runtime path."""

import secrets
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from time import monotonic

from alveo.bootstrap.professions import Record, digest
from alveo.bootstrap.universal import _find, _transaction
from alveo.orchestration import office_codex, office_desktop
from alveo.orchestration.business_reports import CoveredByApplication
from alveo.orchestration.employee_profile import profile
from alveo.orchestration.office_activity import activity
from alveo.orchestration.office_activity import visible_draft as _visible
from alveo.orchestration.office_plans import APPLICATION_FIELDS, FIELDS, blocked
from alveo.providers.runtimes.codex_client import CodexClient
from alveo.providers.runtimes.desktop import Desktop, RejectedTextReply
from alveo.ui.universal_office import _snapshot, dashboard


def _exact(req: Record, fields: str) -> None:
    if set(req) != set(fields.split()) or any(
        not isinstance(v, str) for k, v in req.items() if k != "revision"
    ):
        raise ValueError


class UnregisteredOffice(ValueError):
    """The project has no registration or universal journal."""


class LiveOffice:
    def __init__(self, root: Path, client: CodexClient | None = None):
        self.root = root.absolute()
        self.client = client
        self.uid = self._state()["id"]
        self.lock = Lock()
        self.seen: dict[str, str] = {}
        self.closed = False
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.jobs: dict[str, Future[Record]] = {}
        self.poll_errors: dict[str, str] = {}
        self.next_poll: dict[str, float] = {}
        self.plans: dict[str, tuple[float, Record]] = {}

    def _state(self) -> Record:
        state: Record = self._snapshot()["workspace"]
        return state

    def _snapshot(self, *, capacity: bool = False, import_scope: bool = False) -> Record:
        result = _transaction(
            self.root,
            {"action": "status"},
            optional=True,
            office_session=True,
            include_capacity=capacity,
            import_scope=import_scope,
        )
        if not result:
            raise UnregisteredOffice("Start this project first.")
        if result["workspace"]["id"] != getattr(self, "uid", result["workspace"]["id"]):
            raise ValueError("Reopen Office after a project or team change.")
        return result

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self.plans.clear()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def __call__(self, req: Record) -> Record:
        with self.lock:
            if self.closed:
                return {"error": "Session closed."}
            try:
                now = monotonic()
                self.plans = {k: v for k, v in self.plans.items() if v[0] > now}
                for tid, job in list(self.jobs.items()):
                    if job.done():
                        del self.jobs[tid]
                        if tid in self.next_poll and (error := job.exception()):
                            self.poll_errors[tid] = (
                                "Reply withheld · check OpenBot"
                                if isinstance(error, RejectedTextReply)
                                else "Check OpenBot · restart Office to resume polling"
                            )
                op = req["op"]
                if op == "room":
                    from alveo.ui.company_office import library_check, room

                    snapshot = self._snapshot(capacity=req["room"] == "business")
                    filters = {k: v for k, v in req.items() if k not in ("op", "room")}
                    if req["room"] == "library" and filters:
                        return library_check(snapshot["workspace"], filters)
                    return room(
                        snapshot["workspace"],
                        req["room"],
                        filters,
                        occupied=snapshot.get("busy_roles", frozenset()),
                    )
                if op == "dataset":
                    from alveo.orchestration import application_export, business_reports

                    _exact(req, "op project channel revision")
                    scope = self._snapshot(import_scope=True)["workspace"]
                    if (
                        type(req["revision"]) is not int
                        or req["revision"] != scope["revision"]
                        or req["channel"] not in business_reports._CHANNELS
                        or business_reports._projects(scope).get(req["project"]) != "open"
                    ):
                        raise ValueError
                    return dict(
                        dataset=application_export.dataset_id(
                            self.uid, req["project"], req["channel"]
                        )
                    )
                selection = op == "preview" and req.get("action") in APPLICATION_FIELDS
                if op == "confirm":
                    _exact(req, "op digest")
                    selection = self.plans[req["digest"]][1].get("command") in APPLICATION_FIELDS
                state = (
                    self._snapshot(import_scope=True)["workspace"] if selection else self._state()
                )
                if op == "state":
                    _exact(req, "op")
                    return self._view(state)
                if op == "advance":
                    _exact(req, "op task")
                    action = dict(action="office-plan", command="advance", task=req["task"])
                    plan = _transaction(self.root, action, office_session=True)
                    if (
                        not plan
                        or plan["state"] != "preview"
                        or plan["workspace"]["id"] != self.uid
                    ):
                        raise ValueError
                    saved = _transaction(self.root, action, plan["digest"], office_session=True)
                    if not saved or saved["state"] != "saved":
                        raise ValueError
                    return {"created": saved["result"]["created"]}
                if op == "pulse":
                    _exact(req, "op")
                    if self.jobs:
                        return {"created": 0}
                    # Recompute under lock. Only specifically opted-in due slots are eligible.
                    action = dict(action="office-plan", command="due", workspace=self.uid)
                    plan = _transaction(self.root, action, office_session=True)
                    if not plan:
                        raise ValueError
                    if plan["state"] == "preview":
                        plan = _transaction(self.root, action, plan["digest"], office_session=True)
                        if not plan or plan["state"] != "saved":
                            raise ValueError
                    return {"created": plan["result"]["created"]}
                if op == "agents":
                    _exact(req, "op")
                    return {"agents": Desktop().agents()}
                if op in ("activity", "activity-reply", "activity-image"):
                    fields = {
                        "activity": "",
                        "activity-reply": "task attempt",
                        "activity-image": "delivery version component",
                    }
                    _exact(req, "op revision project employee " + fields[op])
                    return activity(self.root, state, req)
                if op == "profile":
                    _exact(req, "op employee project")
                    return profile(state, req["employee"], req["project"])
                if op == "components":
                    from alveo.orchestration.office_handoff import components

                    _exact(req, "op task")
                    return dict(items=components(state, req["task"]))
                if op == "advice":
                    from alveo.bootstrap.team_advice import advice

                    _exact(req, "op brief")
                    return advice(state, req["brief"])
                if op == "playbook":
                    from alveo.bootstrap.role_library import playbook

                    _exact(req, "op role")
                    return playbook(req["role"])
                if op == "answer":
                    _exact(req, "op task")
                    row = _visible(state, _find(state["tasks"], req["task"]))
                    if row.get("answer"):
                        self.seen[req["task"]] = digest(row)
                        return {"answer": row["answer"]}
                if (
                    op == "preview"
                    and type(req.get("revision")) is int
                    and req["revision"] == state["revision"]
                ):
                    return self._preview(state, req)
                if op == "confirm":
                    return self._commit(req["digest"])
            except CoveredByApplication as error:
                return {"error": str(error)}
            except (ValueError, TypeError, KeyError, OSError, RuntimeError):
                if req.get("op") == "agents":
                    return {
                        "error": "Check OpenBot Desktop and enable Local scripts for a test agent."
                    }
                if req.get("action") in ("business-record", "business-void"):
                    return {"error": "Refresh and check the date, amount, channel and entry."}
                if req.get("action") in tuple(APPLICATION_FIELDS):
                    return {
                        "error": (
                            "Check the selected team, channel and active source. "
                            "Choose a complete, current local JSON export for this dataset."
                        )
                    }
                if req.get("action") in ("stage", "stage-resume"):
                    return {"error": "Check bound chats, pending decisions and original receipts."}
                if req.get("action") in ("handoff", "component"):
                    return {
                        "error": (
                            "Choose a current, accepted single line. "
                            "The full request must fit in 600 characters."
                        )
                    }
                if req.get("action") == "rule-event":
                    return {"error": "Check the event ID, matching rules and active assignments."}
                if req.get("action") == "rule-create":
                    return {"error": "Check the condition, role and existing rules (up to 32)."}
                if req.get("action") == "goal":
                    return {"error": "Check the goal, date and availability of the team."}
                if req.get("action") == "return":
                    return {
                        "error": "Review the latest reply. One correction per draft is allowed."
                    }
                if req.get("action") in ("cycle-auto", "cycle-create"):
                    return {"error": "Check the employee, time zone and existing routines."}
                if req.get("action") == "start":
                    return {"error": "Check employee availability, skills and pending decisions."}
            return {"error": "Request unavailable. Refresh and check your assignment and client."}

    def _view(self, state: Record) -> Record:
        view = _snapshot(state)
        del view["drafts"], view["results"]
        view["codex"] = self.client is not None
        totals = dashboard(state)
        view["totals"] = {
            k: totals[k]
            for k in (
                "open",
                "total",
                "pending",
                "decisions",
                "risks",
                "uncertain",
                "indicator",
                "value",
                "missing",
            )
        }
        from alveo.bootstrap.role_library import teams
        from alveo.orchestration.office_stage import stages
        from alveo.orchestration.operation_cycle import cycle_preview, travel_sequence
        from alveo.orchestration.workflow_rules import rule_view
        from alveo.ui.company_office import map_office

        view["stages"] = stages(state)
        view["documents"] = any(
            h[-1]["status"] == "accepted" for h in state["deliverables"].values()
        )
        overview = map_office(state)
        view["inbox"] = overview["issues"]
        view["rooms"] = overview["rooms"]
        view["company_actions"] = "progress" not in state
        view["locations"] = overview["people"]
        reviews = {item["id"] for item in view["inbox"] if item["kind"] == "review"}
        view["workflows"] = rule_view(state)
        view["teams"] = teams()
        view["cycles"] = cycle_preview(state)
        view["sequence"] = travel_sequence() if state["domain"] == "travel" else []
        for p in view["projects"]:
            p["status"] = _find(state["projects"], p["id"])["status"]
        for e in view["employees"]:
            e["chat"] = state.get("chat_bindings", {}).get(e["role"], {}).get("employee") == e["id"]
        assignments = {t["id"]: t for t in state["tasks"]}
        if len(assignments) != len(state["tasks"]):
            raise ValueError("Check duplicate assignments.")
        for task in sorted(view["tasks"], key=lambda t: self.next_poll.get(t["id"], 0)):
            tid = task["id"]
            raw = assignments[tid]
            task.update(
                {
                    k: raw[k]
                    for k in ("wave", "due", "criterion", "needs", "scheduled_at", "meeting")
                    if k in raw
                }
            )
            task["blocked"] = blocked(state, raw)
            task["retry"] = "retry" in raw
            if "reference" in raw:
                task["reference"] = "document" if "delivery" in raw["reference"] else "reply"
            row = _visible(state, raw)
            if not row:
                if tid in state.get("drafts", {}):
                    task["draft"] = dict(
                        provider=state["drafts"][tid].get("provider", "openbot"),
                        name="",
                        status="Binding changed · check original delivery",
                        answer=False,
                    )
                continue
            task["reviewable"] = f"draft:{tid}" in reviews
            status = row["status"]
            if tid in self.jobs and status == "uncertain":
                status = "running"
            if tid in self.poll_errors and not row.get("answer"):
                status = self.poll_errors[tid]
            if (
                tid not in self.poll_errors
                and "delivery_id" in row
                and (not row.get("observed") or status in ("queued", "running", "needs-person"))
                and tid not in self.jobs
                and len(self.jobs) < 3
                and monotonic() >= self.next_poll.get(tid, 0)
            ):
                self.next_poll[tid] = monotonic() + 3
                self.jobs[tid] = self.pool.submit(office_desktop.poll, self.root, tid, expected=row)
            task["draft"] = dict(
                provider=row.get("provider", "openbot"),
                name=row["name"],
                status=status,
                answer=bool(row.get("answer")),
            )
        if "progress" in state:
            from alveo.orchestration.project_office import add_progress

            add_progress(state["progress"], view)
        return view

    def _preview(self, state: Record, q: Record) -> Record:
        action = q["action"]
        common = "op action revision "
        employee: Record = {}
        mode = ""
        if action in FIELDS:
            fields = FIELDS[action].split()
            _exact(q, common + " ".join(k for k in fields if k != "seen"))
            req: Record = dict(action="office-plan", command=action)
            for k in fields:
                req[k] = self.seen[q["task"]] if k == "seen" else q[k]
        elif action == "create":
            _exact(q, common + "project role title")
            req = dict(
                action="assign",
                project=q["project"],
                role=q["role"],
                title=q["title"],
                id="task-" + secrets.token_hex(6),
            )
            employee = _find(state["employees"], q["role"], "role")
        else:
            task = _find(state["tasks"], q["task"])
            employee = _find(state["employees"], task["role"], "role")
            if action == "send":
                mode = q["provider"]
                button = dict(
                    action="office",
                    command="draft",
                    role=task["role"],
                    employee=employee["id"],
                    workspace=self.uid,
                    revision=q["revision"],
                    task=q["task"],
                )
                if mode == "openbot":
                    _exact(q, common + "task provider agent")
                    req = dict(action="office-openbot", request=button, agent=q["agent"])
                else:
                    _exact(q, common + "task provider")
                    req = dict(action="office-codex", request=button, mode=mode)
            else:
                _exact(q, common + "task")
                if (action, task["status"]) not in {
                    ("start", "open"),
                    ("start", "paused"),
                    ("pause", "active"),
                }:
                    raise ValueError
                req = dict(action="task", role=task["role"], command=action, task=q["task"])
        plan = _transaction(self.root, req, client=self.client, office_session=True)
        if plan and action in APPLICATION_FIELDS and plan["state"] == "observed":
            return dict(action=action, **plan["result"])
        if (
            not plan
            or plan["state"] != "preview"
            or plan["workspace"]["revision"] != q["revision"] + 1
            or plan["workspace"]["id"] != self.uid
        ):
            raise ValueError
        token = plan["digest"]
        if len(self.plans) >= 32:
            self.plans.pop(next(iter(self.plans)))
        self.plans[token] = (monotonic() + 120, req)
        if action in FIELDS:
            return dict(digest=token, action=action, **plan["result"])
        if action == "send":
            row = plan["result"]
            return dict(
                digest=token,
                title=row["text"],
                recipient=row["name"],
                provider=mode,
                version=row["version"],
                action=action,
            )
        item = _find(plan["workspace"]["tasks"], req.get("id", q.get("task")))
        return dict(digest=token, title=item["title"], recipient=employee["name"], action=action)

    def _commit(self, token: str) -> Record:
        expiry, req = self.plans.pop(token)
        dispatch = req["action"] == "office-openbot" or req.get("mode") == "codex"
        if monotonic() > expiry or (dispatch and len(self.jobs) >= 4):
            raise ValueError
        result = _transaction(self.root, req, token, client=self.client, office_session=True)
        if not result or result["state"] != "saved":
            raise ValueError
        row = result["result"]
        if req.get("command") in ("return", "accept"):
            self.seen.pop(req["task"], None)
            self.next_poll.pop(req["task"], None)
            self.poll_errors.pop(req["task"], None)
        if req["action"] == "office-openbot":
            self.jobs[row["task"]] = self.pool.submit(office_desktop.send, self.root, row)
        elif req.get("mode") == "codex" and self.client:
            self.jobs[row["task"]] = self.pool.submit(
                office_codex.send, self.root, row, self.client
            )
        if req["action"] == "office-plan":
            return {"ok": True, "task": row.get("task")}
        return {"ok": True, "task": req.get("id", req.get("task", row.get("task")))}
