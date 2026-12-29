"""Build private draft requests from one workspace snapshot. No execution or I/O."""

import re
from datetime import date
from itertools import groupby

from alveo.bootstrap.professions import Record, digest, line

# Equal stage numbers mean independent drafts. Missing stages consume no wave.
_STEPS = {
    "lead": (1, "Scope the request", "List exclusions and decisions reserved for the owner."),
    "analyst": (1, "Define acceptance cases", "Include inputs and expected outcomes."),
    "architect": (2, "Compare designs", "Identify interfaces, tradeoffs and migration risks."),
    "backend": (2, "Propose server changes", "Include a contract test and error response."),
    "frontend": (2, "Sketch interactions", "Cover keyboard access, empty and error states."),
    "devops": (2, "Outline rollout", "Describe the readiness check and rollback trigger."),
    "appsec": (3, "Review access controls", "Map each control to evidence or a gap."),
    "technical-writer": (3, "Draft instructions", "Give prerequisites and expected results."),
    "qa": (3, "Check the proposals", "Link each requirement to a pass case and a regression."),
    "store-manager": (1, "Select a listing brief", "Identify SKU, audience and listing rules."),
    "product-analyst": (1, "Check product facts", "Match SKU and dimensions to source records."),
    "copywriter": (2, "Draft copy", "Trace each claim to a verified fact."),
    "designer": (2, "Draft visuals", "Check approved assets and legibility at delivery size."),
    "sales-manager": (1, "Scope the offer", "Flag missing dates, budget and owner decisions."),
    "travel-agent": (1, "Compare offers", "Cite supplier, dates, currency, price and expiry."),
    "marketer": (2, "Draft channel copy", "Check terms and exclude customer identifiers."),
    "developer": (2, "Draft website changes", "Include page states and a price display test."),
    "editor": (3, "Check claims", "Report discrepancies against dated sources by component."),
    "producer": (0, "Draft the production brief", "List duration, format and asset rights."),
    "video-editor": (1, "Outline the cut", "Identify the cut revision and scene timecodes."),
    "animator": (2, "Plan motion cues", "Match timecodes to the cut and check safe areas."),
    "sound-designer": (2, "Draft a cue sheet", "Check timing, track rights and voice clarity."),
    "reviewer": (4, "Review the drafts", "List defects by revision and unmet requirement."),
    "quality-reviewer": (4, "Review evidence", "Identify untested claims and blocking defects."),
}


def _available(state: Record) -> dict[str, Record]:
    if type(state["revision"]) is not int or state["revision"] < 1:
        raise ValueError("Check the workspace revision.")
    if len({p["id"] for p in state["projects"]}) != len(state["projects"]):
        raise ValueError("Resolve ambiguous departments before planning.")
    projects = {
        p["id"] for p in state["projects"] if p["id"] == p["department"] and p["status"] == "open"
    }
    busy = {t["role"] for t in state["tasks"] if t["status"] == "active"}
    people = state["employees"]
    roles = set(state["roles"] if "roles" in state else state["skills"])
    if any(len({p[field] for p in people}) != len(people) for field in ("id", "role")):
        raise ValueError("Resolve ambiguous employee assignments before planning.")
    return {
        p["role"]: p
        for p in people
        if p["role"] != "coordinator"
        and p["role"] not in busy
        and p["role"] in state["skills"]
        and p["role"] in roles
        and p["department"] in projects
        and p.get("assignable", True) is True
    }


def _step(state: Record, role: str) -> tuple[int, str, str]:
    if role in _STEPS:
        return _STEPS[role]
    criterion = state["skills"][role].get("criteria") or "Cite sources and flag assumptions."
    return 2, f"Prepare the {role.replace('-', ' ')} draft", line(criterion)


def _token(state: Record, tasks: list[Record]) -> str:
    # Wave membership implies all edges, so IDs can be derived before linking the graph.
    assignments = {p["role"]: p["id"] for p in state["employees"]}
    rows = [{k: v for k, v in t.items() if k not in ("id", "needs")} for t in tasks]
    return digest([state["id"], state["revision"], assignments, rows])[:24]


def validate_plan(state: Record, tasks: list[Record]) -> None:
    """Check the ordered draft against its source snapshot, before appending any tasks."""
    if not tasks:
        raise ValueError("Provide at least one staffed draft.")
    staff = _available(state)
    existing = {t["id"] for t in state["tasks"]} | set(state.get("drafts", {}))
    token = _token(state, tasks)
    waves: dict[int, list[str]] = {0: []}
    assigned: set[str] = set()
    wave = 0
    for index, task in enumerate(tasks, 1):
        if set(task) != set("id title project role status criterion due wave needs".split()):
            raise ValueError("Expected an Office draft.")
        if (
            type(task["wave"]) is not int
            or task["wave"] not in (wave, wave + 1)
            or task["wave"] < 1
        ):
            raise ValueError("Use consecutive waves in dependency order.")
        wave = task["wave"]
        if task["needs"] != waves[wave - 1]:
            raise ValueError("Each draft must depend on exactly the preceding wave.")
        role = line(task["role"])
        if (
            role not in staff
            or role != task["role"]
            or role in assigned
            or task["project"] != staff[role]["department"]
            or task["status"] != "open"
        ):
            raise ValueError("Check staff availability, project and assignment.")
        due = task["due"]
        if (
            not isinstance(due, str)
            or due != tasks[0]["due"]
            or (due and date.fromisoformat(due).isoformat() != due)
        ):
            raise ValueError("Use one goal deadline in YYYY-MM-DD format or leave it empty.")
        line(task["title"])
        line(task["criterion"])
        if task["id"] != f"goal-{token}-{index}" or task["id"] in existing:
            raise ValueError("Draft changed or already exists. Refresh the goal preview.")
        assigned.add(role)
        waves.setdefault(wave, []).append(task["id"])


def plan_goal(state: Record, title: str, due: str = "") -> list[Record]:
    """Propose ordered local tasks. Only the caller can confirm and store them."""
    title = line(title)
    staff = _available(state)
    if state["domain"] == "travel" and not re.search(r"website|web page|сайт", title, re.I):
        staff = {r: p for r, p in staff.items() if p["department"] != "website"}
    if not staff:
        raise ValueError("Select an available professional in an open department.")
    steps = sorted((_step(state, role), role) for role in staff)
    tasks: list[Record] = []
    for wave, (_, group) in enumerate(groupby(steps, key=lambda row: row[0][0]), 1):
        for (_, instruction, criterion), role in group:
            tasks.append(
                dict(
                    role=role,
                    project=staff[role]["department"],
                    title=line(f"{instruction} · {title}"),
                    status="open",
                    wave=wave,
                    criterion=criterion,
                    due=due,
                )
            )
    token = _token(state, tasks)
    for index, task in enumerate(tasks, 1):
        task["id"] = f"goal-{token}-{index}"
        task["needs"] = [t["id"] for t in tasks if t["wave"] == task["wave"] - 1]
    validate_plan(state, tasks)
    return tasks
