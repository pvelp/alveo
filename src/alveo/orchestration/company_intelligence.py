"""One private operating brief, computed on demand from existing evidence."""

from collections import Counter
from copy import deepcopy

from alveo.bootstrap.professions import Record, key
from alveo.bootstrap.universal import _find
from alveo.orchestration.business_twin import _snapshot
from alveo.orchestration.company_replay import replay
from alveo.orchestration.decision_center import decisions
from alveo.orchestration.missions import _report, mission_action
from alveo.ui.office import _entry

_RANK = {
    "uncertain": 0,
    "risk": 1,
    "question": 2,
    "review": 3,
    "regression": 4,
    "missing": 5,
    "gap": 6,
}
_ATTENTION = {
    "uncertain": "Delivery outcome unknown. Check the original receipt before any retry.",
    "risk": "An assignment, dependency or deliverable needs attention.",
    "question": "An owner decision is pending.",
    "review": "Work is waiting for review.",
}


def _attention(state: Record) -> list[Record]:
    # Several checks can flag the same assignment. Keep the highest priority.
    unique: dict[tuple[str, str], Record] = {}
    for item in decisions(state):
        kind = item["kind"]
        identity = ("task", item["task"]) if item["task"] else ("issue", item["id"])
        if identity not in unique or _RANK[kind] < _RANK[unique[identity]["signal"]]:
            unique[identity] = dict(
                signal=kind, reason=_ATTENTION[kind], next="Open Decisions and check the evidence."
            )
    return list(unique.values())


def _opportunity(m: Record) -> Record | None:
    status = m["status"]
    if status in ("pending-review", "target-reached", "archived"):
        return None
    if status == "ready":
        signal = "regression" if m["progress"] < 0 else "gap"
        reason = f"Owner report {m['latest']} · target {m['target']} by {m['deadline']} UTC."
    elif status == "needs-measurement":
        signal, reason = "missing", "No new observation for the next experiment."
    else:
        signal, reason = "risk", f"Mission on hold ({status})."
    return dict(
        signal=signal,
        mission=key(m["id"]),
        role=key(m["role"]),
        reason=reason,
        next=m["recommendation"],
    )


def brief(state: Record, *, project: str = "", occupied: frozenset[str] = frozenset()) -> Record:
    return _analysis(state, project=project, occupied=occupied)[0]


def _analysis(
    state: Record, *, project: str = "", occupied: frozenset[str] = frozenset()
) -> tuple[Record, list[Record], Record, Record]:
    if "progress" in state or state["domain"] == "software":
        raise ValueError("Keep software work with the coordinator.")
    history = replay(state)
    valid = [h["id"] for h in history["histories"] if h["kind"] == "mission"]
    graph = _snapshot(state, set(valid))
    reports = [_report(state, state["missions"][mid]) for mid in valid]
    incomplete = not graph["coverage"]["complete"]
    selected = [row for row in reports if not project or row["project"] == project]
    outside_risk = any(
        project and row["project"] != project and (_opportunity(row) or {}).get("signal") == "risk"
        for row in reports
    )
    plan = _plan(state, selected, incomplete, occupied, outside_risk)
    return plan, reports, graph, history


def _plan(
    state: Record,
    missions: list[Record],
    incomplete: bool,
    unavailable: frozenset[str],
    outside_risk: bool,
) -> Record:
    """Rank owner interventions before measured opportunities, never predict revenue."""
    issues = _attention(state)
    if outside_risk:
        issues.append(
            dict(
                signal="risk",
                reason="A company risk requires attention.",
                next="Review company risks before starting more work.",
            )
        )
    if incomplete and not any(i["signal"] in ("uncertain", "risk") for i in issues):
        issues.append(
            dict(
                signal="risk",
                reason="Incomplete work map or invalid evidence.",
                next="Check work map coverage before preparing a group.",
            )
        )
    rows = issues + [row for m in missions if (row := _opportunity(m))]
    deadlines = {m["id"]: m["deadline"] for m in missions}
    rows.sort(
        key=lambda r: (
            _RANK[r["signal"]],
            deadlines.get(r.get("mission"), ""),
            r.get("mission", ""),
        )
    )
    stop = bool(rows and _RANK[rows[0]["signal"]] <= _RANK["review"])
    occupied = {t["role"] for t in state["tasks"] if t["status"] == "active"}
    occupied.update(unavailable)
    occupied.update(m["role"] for m in missions if m["status"] == "pending-review")
    selected: list[str] = []
    for row in rows:
        if row["signal"] not in ("regression", "gap"):
            continue
        if stop:
            row["next"] = "Resolve outstanding decisions and risks first."
        elif row["role"] in occupied:
            row["next"] = "Wait for the other assignment for this employee."
        elif len(selected) == 3:
            row["next"] = "Reassess after this group of three."
        else:
            occupied.add(row["role"])
            selected.append(row["mission"])
    pending = sum(m["status"] == "pending-review" for m in missions)
    if selected:
        next_step = "Review local experiments."
    elif rows:
        next_step = rows[0]["next"]
    elif pending:
        next_step = "Check pending experiments in Studio."
    elif missions:
        next_step = "Review the reported outcomes."
    else:
        next_step = "Set a measurable mission."
    return dict(
        stop=stop,
        selected=selected,
        opportunities=rows,
        next=next_step,
        pending=pending,
    )


def prepare(state: Record, missions: str, busy: set[str]) -> Record:
    """Rebuild the complete selection before staging any local drafts."""
    selected = brief(state)["selected"]
    if not selected or missions != ",".join(selected):
        raise ValueError("Refresh the operating plan and review its exact selection.")
    candidate = deepcopy(state)
    changes = []
    for mid in selected:
        m = candidate["missions"][mid]
        if _find(candidate["employees"], m["role"], "role")["id"] in busy:
            raise ValueError("An employee is busy. Review availability before preparing work.")
        result = mission_action(candidate, dict(command="experiment", id=mid))
        changes.append(
            f"{mid} · {m['project']} · {result['recipient']} · {m['deadline']} UTC\n"
            f"{result['title']}"
        )
    state.update(tasks=candidate["tasks"], missions=candidate["missions"])
    return dict(
        title="\n\n".join(changes), recipient="Local assignments only. Nothing will be sent."
    )


def intelligence(state: Record) -> Record:
    return analytics(state)[0]


def analytics(state: Record) -> tuple[Record, list[Record]]:
    """Do not feed a registered team's work or materials to business analysis."""
    if "progress" in state:
        work = state["progress"]["work"]
        return dict(
            scope="roster-status",
            roles=sorted(_entry(e["role"], "ready")["role"] for e in state["employees"]),
            counts=dict(Counter(_entry("specialist", row["state"])["state"] for row in work)),
            local=len(state["tasks"]),
        ), []
    from alveo.bootstrap.workforce import workforce

    plan, reports, graph, history = _analysis(state)
    return dict(
        scope="business", plan=plan, workforce=workforce(state), twin=graph, replay=history
    ), reports
