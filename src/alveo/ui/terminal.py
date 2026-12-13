"""Local keyboard client. Resolve every command against the current Sidecar grant."""

import hashlib
import hmac
import json
import re
import sqlite3
import sys
from pathlib import Path

from starlette.requests import Request

from alveo.knowledge.journal import KnowledgeJournal
from alveo.orchestration.advisor_events import _snapshot
from alveo.server.api import SidecarAPI
from alveo.server.auth import Confirmation, ServiceError, _read_private, load_sidecar_config
from alveo.server.reviews import Approval
from alveo.storage import _DATABASE_NAME, LocalEventStore

_HELP = """projects   context   tasks   next   activity   skills   approvals
run RUN_ID   log RUN_ID   approve RUN_ID APPROVAL_ID   reject RUN_ID APPROVAL_ID
Review the exact plan independently before deciding. Type q to quit."""


def _approval(item: Approval) -> list[str]:
    lines = [
        f"{item.task_id} | {item.status} | {item.operation} | expires {item.expires_at}",
        f"  Run      {item.run_id}",
        f"  Approval {item.approval_id}",
    ]
    if item.decision_id:
        lines.append(f"  Decision {item.decision_id}")
    return lines


def _activity(
    api: SidecarAPI, request: Request, tenant: str, project: str, feature: str
) -> list[str]:
    review = api.reviews(request, tenant, project)
    bound = review.bound
    rows = ["Agent activity | Dependencies | Cost (micros per latest attempt)"]
    if not (bound.journal[0] / _DATABASE_NAME).exists():
        return rows + ["No recorded work. Cost unknown.", "Stale documents queued: 0"]
    store = LocalEventStore(bound.journal[0], create=False, expected_location=bound.journal)
    head = store.head_sequence(review.scope)
    snapshot, _, _ = _snapshot(store, review.scope, head, {})
    visible = {
        key: t
        for key, t in snapshot.tasks.items()
        if (f := t.package.frozen_inputs)
        and f.registration_instance == bound.registration_instance
        and f.feature == feature
    }
    labels = {
        key: t.package.frozen_inputs.task_id
        for key, t in visible.items()
        if t.package.frozen_inputs
    }
    for key in sorted(visible)[:50]:
        task = visible[key]
        api._current_run(bound, task.package.run_id)
        agent = "unassigned"
        if task.lease:
            agent = "assigned"
            if re.fullmatch(r"[a-z][a-z0-9-]{0,62}", task.lease.worker.actor_id):
                agent = task.lease.worker.actor_id
        usage = task.dispatch_reservation.usage if task.dispatch_reservation else None
        cost = "unknown"
        if usage and usage.cost_micros.amount is not None:
            cost = f"{usage.cost_micros.kind} {usage.cost_micros.amount}"
        deps = [labels.get(d, "outside view") for d in task.package.dependency_ids[:12]]
        if len(task.package.dependency_ids) > 12:
            deps.append("more")
        rows.append(
            f"{labels[key]} {task.phase.value} {agent} | {', '.join(deps) or 'none'} | {cost}"
        )
    if len(visible) > 50:
        rows.append(f"Showing 50 of {len(visible)} packages.")
    if not visible:
        rows.append("No recorded work for this feature. Cost unknown.")
    knowledge = KnowledgeJournal(bound.root, bound.journal[0])
    if (
        knowledge._store.location != bound.journal
        or knowledge._instance != bound.registration_instance
    ):
        raise ValueError("Registration changed.")
    rows.append(f"Stale documents queued: {len(knowledge.queue())}")
    if store.head_sequence(review.scope) != head:
        raise ValueError("Activity changed.")
    return rows


class Terminal:
    def __init__(self, config: Path, token_file: Path, tenant: str, project: str, feature: str):
        if not 1 <= len(feature) <= 1024:
            raise ValueError("Select one feature.")
        self.api = SidecarAPI(load_sidecar_config(config), config_path=config.absolute())
        self.token_file = token_file.absolute()
        self._credential = hashlib.sha256(_read_private(self.token_file, 129)).digest()
        self.tenant, self.project, self.feature = tenant, project, feature
        self.page: tuple[str, str] | None = None

    def _request(self) -> Request:
        raw = _read_private(self.token_file, 129)
        if not hmac.compare_digest(self._credential, hashlib.sha256(raw).digest()):
            raise ServiceError(401, "Restart after a credential change.")
        value = raw.removesuffix(b"\n")
        return Request({"type": "http", "headers": [(b"authorization", b"Bearer " + value)]})

    def execute(self, command: str) -> str:
        request = self._request()
        api = self.api
        args = (request, self.tenant, self.project)
        parts = command.split()
        cursor = None
        if parts == ["next"] and self.page:
            name, cursor = self.page
            parts = name.split()
        self.page = None
        lines = []
        match parts:
            case ["projects"]:
                projects = api.projects(request, cursor=cursor)
                lines = [f"{p.tenant}/{p.project} ({p.role})" for p in projects.items]
                cursor = projects.next_cursor
            case ["context"]:
                context = api.context(*args, self.feature)
                lines = [f"{self.tenant}/{self.project} | {context.provider} | {context.feature}"]
                lines.extend(f"{a.kind} {a.sha256}" for a in context.artifacts)
                lines.extend(f"Missing {kind}" for kind in context.missing_artifacts)
            case ["tasks"]:
                tasks = api.tasks(*args, self.feature, cursor=cursor)
                lines = [f"{t.id} {'done' if t.completed else 'open'}" for t in tasks.items]
                cursor = tasks.next_cursor
            case ["skills"] | ["approvals"]:
                fetch = api.candidates if parts[0] == "skills" else api.approvals
                records = fetch(*args, cursor=cursor)
                for record in records.items:
                    if isinstance(record, Approval):
                        lines.extend(_approval(record))
                    else:
                        lines.append(f"Skill candidate {record.sequence} | {record.reference}")
                cursor = records.next_cursor
            case ["activity"]:
                lines = _activity(api, *args, self.feature)
            case ["run", run] if re.fullmatch("[0-9a-f]{64}", run):
                item = api.run(*args, run)
                lines = [f"{item.feature} {item.task_id} {item.state} {item.run_id}"]
            case ["log", run] if re.fullmatch("[0-9a-f]{64}", run):
                batch = api.events(*args, run, last_event_id=cursor, limit=25)
                cursor = None
                for line in bytes(batch.body).decode().splitlines():
                    if line.startswith("id: "):
                        cursor = line[4:]
                    if line.startswith("data: "):
                        data = json.loads(line[6:])
                        lines.append(f"{data['sequence']} {data['kind']} {data['created_at']}")
            case ["approve" | "reject" as decision, run, approval]:
                confirmation = Confirmation(
                    approval_id=approval, confirm_plan=run, decision=decision
                )
                lines = _approval(api.decide(*args, run, confirmation))
            case _:
                return _HELP
        if parts != ["projects"]:
            api.recheck_response(request)
        else:
            api.recheck_identity(request)
        self._request()
        if cursor:
            self.page = (" ".join(parts), cursor)
            lines.append("Type next for another page.")
        return (
            "\n".join("".join(c if c.isprintable() else "?" for c in line) for line in lines)
            or "No records."
        )

    def interact(self) -> None:
        print(self.execute("context"))
        print(_HELP)
        while True:
            print("alveo> ", end="", flush=True)
            line = sys.stdin.readline(1025)
            if not line or line.strip() == "q":
                return
            if len(line) > 1024:
                raise ValueError("Command too long.")
            try:
                print(self.execute(line))
            except ServiceError as exc:
                if exc.status in (401, 429, 503):
                    raise
                print("Denied or unavailable. Refresh and check your grant.")
            except (OSError, ValueError, sqlite3.Error):
                print("Denied or unavailable. Check current inputs.")
