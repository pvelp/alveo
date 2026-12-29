"""Read-only relationships for one local company snapshot."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from alveo.bootstrap.professions import Record, key
from alveo.knowledge import project_brain
from alveo.knowledge.company_intake import task_source
from alveo.orchestration import missions, office_plans
from alveo.orchestration.company_replay import mission_journals
from alveo.orchestration.office_activity import visible_draft
from alveo.orchestration.office_handoff import outgoing

# Bound the transitive closure and the records fed to existing Office checks.
_MAX_NODES = 256
_MAX_LINKS = 1024
_INVALID = (KeyError, ValueError, TypeError, IndexError, AttributeError, ArithmeticError)
_STATUSES = ("open", "active", "waiting", "paused", "correction", "delayed", "done")


def _safe(value: object) -> bool:
    try:
        return key(value) == value
    except ValueError:
        return False


@dataclass
class _Graph:
    nodes: dict[str, Record] = field(default_factory=dict)
    edges: list[Record] = field(default_factory=list)
    issues: set[str] = field(default_factory=set)

    def add(self, kind: str, identity: str, label: str, detail: str, **fields: object) -> str:
        uid = f"{kind}:{identity}"
        if uid in self.nodes:
            raise ValueError("Ambiguous graph identity.")
        self.nodes[uid] = dict(id=uid, kind=kind, label=label, detail=detail, **fields)
        return uid

    def link(self, source: str, target: str, kind: str) -> None:
        if source not in self.nodes or target not in self.nodes:
            self.issues.add(f"Missing endpoint for {kind} link.")
        elif len(self.edges) >= _MAX_LINKS:
            self.issues.add("Relationship limit reached.")
        else:
            self.edges.append(dict(source=source, target=target, kind=kind, label=kind))

    def view(self) -> Record:
        following: dict[str, set[str]] = defaultdict(set)
        for edge in self.edges:
            if edge["kind"] != "staff":
                following[edge["source"]].add(edge["target"])
        impacts = []
        for uid, node in self.nodes.items():
            seen: set[str] = set()
            pending = list(following[uid])
            while pending:
                item = pending.pop()
                if item not in seen:
                    seen.add(item)
                    pending.extend(following[item])
            cycle = uid in seen
            if cycle:
                self.issues.add("Circular dependencies need review.")
            downstream = sorted(
                k
                for k in seen
                if k != uid
                and self.nodes[k]["kind"] == "task"
                and self.nodes[k]["status"] != "done"
            )
            if downstream or cycle:
                impacts.append(
                    dict(
                        id=uid,
                        label=node["label"],
                        count=len(downstream),
                        downstream=downstream,
                        cycle=cycle,
                    )
                )
        coverage = dict(
            complete=not self.issues,
            issues=sorted(self.issues),
            label="Partial coverage" if self.issues else "Complete coverage",
        )
        return dict(
            nodes=list(self.nodes.values()), edges=self.edges, impacts=impacts, coverage=coverage
        )


def _unique(state: Record, collection: str, graph: _Graph) -> list[Record]:
    rows = state[collection]
    ids = Counter(row["id"] for row in rows)
    valid = [
        row
        for row in rows
        if ids[row["id"]] == 1 and row.get("workspace", state["id"]) == state["id"]
    ]
    if len(valid) != len(rows):
        graph.issues.add(f"Ambiguous or out-of-scope {collection} omitted.")
    return valid


def _roster(state: Record, graph: _Graph) -> dict[str, str]:
    projects = _unique(state, "projects", graph)
    for project in projects:
        if not _safe(project["id"]) or project["status"] not in ("open", "closed"):
            graph.issues.add("Invalid project omitted.")
            continue
        graph.add(
            "project",
            project["id"],
            project["id"],
            "Closed project" if project["status"] == "closed" else "Open project",
        )
    for project in projects:
        uid = f"project:{project['id']}"
        if uid in graph.nodes and project.get("parent") is not None:
            graph.link(f"project:{project['parent']}", uid, "subproject")
    roles = Counter(p["role"] for p in state["employees"])
    staff = {}
    for person in _unique(state, "employees", graph):
        role = person["role"]
        if (
            roles[role] != 1
            or role not in state["roles"]
            or not _safe(role)
            or not _safe(person["id"])
        ):
            graph.issues.add("Ambiguous or invalid employee omitted.")
            continue
        staff[role] = graph.add("employee", person["id"], role, "", role=role, load=0)
        graph.link(f"project:{person['department']}", staff[role], "staff")
    return staff


def _missions(state: Record, graph: _Graph, staff: dict[str, str], valid: set[str]) -> None:
    for mid, mission in state.get("missions", {}).items():
        if mid not in valid:
            graph.issues.add("Mission evidence needs review.")
            continue
        project = f"project:{mission['project']}"
        role = mission["role"]
        if (
            not _safe(mid)
            or mission["id"] != mid
            or mission["workspace"] != state["id"]
            or project not in graph.nodes
            or role not in staff
        ):
            graph.issues.add("Invalid or out-of-scope mission omitted.")
            continue
        report = missions._report(state, mission)
        if report["status"] == "blocked":
            graph.issues.add("Mission owner or experiment needs review.")
            continue
        uid = graph.add("mission", mid, mid, report["status"], status=report["status"])
        graph.link(project, uid, "mission")
        graph.link(staff[role], uid, "owns")


def _current_task(state: Record, task: Record) -> bool:
    try:
        needs = task.get("needs", [])
        if not isinstance(needs, list) or not all(isinstance(t, str) for t in needs):
            return False
        if "office_owner" in task or "office_binding" in task:
            if not office_plans._current(state, task):
                return False
        if "reference" in task:
            outgoing(state, task)
        if "draft_accepted" in task or task["id"] in state.get("drafts", {}):
            receipt = visible_draft(state, task)
            if "draft_accepted" in task:
                return bool(
                    task.get("office_owner")
                    and receipt.get("status") == "completed"
                    and receipt.get("answer")
                )
            return bool(receipt)
        return office_plans._current_inputs(state, task)
    except _INVALID:
        return False


def _work(state: Record, graph: _Graph, staff: dict[str, str]) -> dict[str, str]:
    tasks = {}
    for number, task in enumerate(_unique(state, "tasks", graph), 1):
        project, role, status = f"project:{task['project']}", task["role"], task["status"]
        if project not in graph.nodes or role not in staff or status not in _STATUSES:
            graph.issues.add("Missing task project, owner or status.")
            continue
        if not _current_task(state, task):
            graph.issues.add("Invalid dependency, assignment or evidence omitted.")
            continue
        if "mission" in task:
            mission = f"mission:{task['mission']}"
            if mission not in graph.nodes:
                graph.issues.add("Missing mission for experiment.")
                continue
            identity = f"trial:{missions.reference_label(state, task)}"
            label = f"Experiment {number} · {role}"
        elif _safe(task["id"]):
            identity = label = task["id"]
            if re.fullmatch(r"goal-[a-f0-9]{24}-[0-9]+", identity):
                label = f"Draft {number} · {role}"
        else:
            graph.issues.add("Invalid task identity omitted.")
            continue
        detail = task["project"] if label != identity else role
        uid = graph.add("task", identity, label, f"{detail} · {status}", status=status)
        tasks[task["id"]] = uid
        graph.link(project, uid, "work")
        graph.link(staff[role], uid, "assigned")
        if "mission" in task:
            graph.link(mission, uid, "experiment")
        if status != "done":
            graph.nodes[staff[role]]["load"] += 1
    for uid in staff.values():
        person = graph.nodes[uid]
        person["detail"] = f"{person['load']} unfinished"
    return tasks


def _evidence(state: Record, graph: _Graph, tasks: dict[str, str]) -> None:
    for project, entries in state.get("facts", {}).items():
        scope = f"project:{project}"
        if scope not in graph.nodes:
            graph.issues.add("Missing project for evidence.")
            continue
        suggestions = None
        for fid in entries:
            try:
                row = project_brain._history(state, project, fid)[-1]
                if task_source(row["source"]) and suggestions is None:
                    suggestions = project_brain._suggestions(state, project)
                if project_brain._status(row, suggestions or []) != "current":
                    raise ValueError
                source = next(
                    (s["task"] for s in suggestions or [] if s["source"] == row["source"]), None
                )
                if source is not None and source not in tasks:
                    raise ValueError
            except _INVALID:
                graph.issues.add("Stale or invalid project evidence omitted.")
                continue
            uid = graph.add("fact", f"{project}:{fid}", fid, f"{project} · v{row['version']}")
            graph.link(scope, uid, "fact")
            if source is not None:
                graph.link(tasks[source], uid, "supports")


def _dependencies(state: Record, graph: _Graph, tasks: dict[str, str]) -> None:
    for task in state["tasks"]:
        if task["id"] not in tasks:
            continue
        uid = tasks[task["id"]]
        for prior in dict.fromkeys(task.get("needs", [])):
            graph.link(tasks.get(prior, ""), uid, "prerequisite")
        if delivery := task.get("reference", {}).get("delivery"):
            source = state["deliverables"][delivery][-1]["task"]
            graph.link(tasks.get(source, ""), uid, "component")
        # A pinned follow-up must never fall back to a plain title reference.
        if "fact" in task:
            facts = [task["fact"]["id"]]
        else:
            facts = re.findall(r"\[fact:([^\]]+)\]", task.get("title", ""))
        for fid in dict.fromkeys(facts):
            graph.link(f"fact:{task['project']}:{fid}", uid, "informs")


def _bounded(state: Record) -> bool:
    missions_by_id = state.get("missions", {})
    facts = state.get("facts", {})
    size = sum(len(state[k]) for k in ("employees", "projects", "tasks")) + len(missions_by_id)
    if not isinstance(facts, dict) or size > _MAX_NODES or len(facts) > _MAX_NODES:
        return False
    if any(not isinstance(entries, dict) for entries in facts.values()):
        return False
    if size + sum(map(len, facts.values())) > _MAX_NODES:
        return False
    if sum(len(t.get("needs", [])) for t in state["tasks"]) > _MAX_LINKS:
        return False
    if any(
        len(m["experiments"]) > 3 or len(m["samples"]) > _MAX_LINKS for m in missions_by_id.values()
    ):
        return False
    # Invalid non-list histories are rejected by _history without traversing them.
    return all(
        len(rows) <= _MAX_LINKS
        for entries in facts.values()
        for rows in entries.values()
        if isinstance(rows, list)
    )


def twin(state: Record) -> Record:
    return _snapshot(state, None)


def _snapshot(state: Record, valid: set[str] | None) -> Record:
    """Return local relationships and unfinished downstream work without private payloads."""
    try:
        if "progress" in state or state.get("domain") == "software":
            return _Graph(issues={"Business graph unavailable for software projects."}).view()
        if not _bounded(state):
            # A prefix cannot prove global uniqueness or the absence of dependencies.
            return _Graph(issues={"Workspace exceeds graph limits."}).view()
        graph = _Graph()
        staff = _roster(state, graph)
        _missions(state, graph, staff, set(mission_journals(state)) if valid is None else valid)
        tasks = _work(state, graph, staff)
        _evidence(state, graph, tasks)
        _dependencies(state, graph, tasks)
        return graph.view()
    except _INVALID:
        return _Graph(issues={"Check workspace identities and evidence."}).view()
