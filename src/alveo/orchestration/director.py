"""Private current operating picture. Reported business outcomes are separate."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from alveo.bootstrap.professions import Record, digest, key
from alveo.knowledge import project_brain
from alveo.knowledge.project_brain import (
    _affected,
    _date,
    _history,
    _impacts,
    _status,
    _suggestions,
)
from alveo.orchestration.business import _LEADS
from alveo.orchestration.business_twin import _bounded
from alveo.orchestration.company_intelligence import brief
from alveo.orchestration.office_activity import visible_draft
from alveo.orchestration.office_plans import _blocked_chain, _current, _unavailable, blocked

_GUIDANCE = {
    "due": "Check the source before it expires.",
    "expired": "Check the terms and record a new expiry in the Library.",
    "stale": "Verify the original reply or choose a current source.",
    "superseded": "Check the pinned assignments against the new version before replacing work.",
    "missing": "Recover the missing source before relying on pinned work.",
    "unverified": "Verify the original Library history before continuing.",
}


def _priority(check: Record) -> tuple[bool, int, int, str, int]:
    return (
        check["reason"] == "due",
        -check["affected"],
        check["days"] or 0,
        check["project"],
        check["position"] or 0,
    )


@dataclass
class _Day:
    """Temporary work references. Only positions in this revision leave the projection."""

    occupied: frozenset[str]
    checks: list[Record] = field(default_factory=list)
    due: set[str] = field(default_factory=set)
    invalid: set[str] = field(default_factory=set)
    returns: Counter[str] = field(default_factory=Counter)
    ready: dict[str, Record] = field(default_factory=dict)
    waiting: list[set[str]] = field(default_factory=list)

    def dependencies(self, state: Record, task: Record, done: set[str]) -> None:
        # Only count work whose sole remaining obstacles are open drafts.
        # Neither the task nor a predecessor is modified or treated as accepted.
        needs = set(task.get("needs", []))
        if needs - done and not _unavailable(state, task):
            if not _blocked_chain(state, list(needs & done)):
                self.waiting.append(needs - done)

    def shortlist(self) -> list[Record]:
        starts: list[Record] = []
        assigned: set[str] = set()
        chosen: set[str] = set()
        for _ in range(3):
            # A joint prerequisite counts once, at the step that would clear it.
            benefit: Counter[str] = Counter()
            for group in self.waiting:
                remaining = group - chosen
                if len(remaining) == 1:
                    benefit.update(remaining)
            available = [t for t in self.ready if self.ready[t]["role"] not in assigned]
            if not available:
                break
            best = min(available, key=lambda t: (-benefit[t], self.ready[t]["position"]))
            row = self.ready[best]
            assigned.add(row["role"])
            chosen.add(best)
            starts.append(dict(row, clears=benefit[best]))
        return starts

    def summary(self, attention: str | None) -> Record:
        starts = [] if attention else self.shortlist()
        return dict(
            attention=attention,
            starts=starts,
            clears=sum(t["clears"] for t in starts),
            checks=sorted(self.checks, key=_priority),
            knowledge=dict(due=len(self.due - self.invalid), invalid=len(self.invalid)),
            coaching=[
                dict(role=role, returns=count)
                for role, count in sorted(self.returns.items())
                if count >= 2
            ],
        )


def _source(
    state: Record, project: str, fid: str, evidence: list[Record]
) -> tuple[str, Record | None, int | None]:
    try:
        row = _history(state, project, fid)[-1]
        reason = _status(row, evidence)
        days = (_date(row["expires"]) - project_brain._today()).days
        return ("due" if reason == "current" and days <= 7 else reason), row, days
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return "unverified", None, None


def _resources(state: Record, project: str, day: _Day, *, opened: bool) -> Record:
    counts = dict(current=0, due=0, expired=0, stale=0)
    tasks = [t for t in state["tasks"] if t["project"] == project]
    pinned: dict[str, list[Record]] = defaultdict(list)
    for task in tasks:
        if link := task.get("fact"):
            pinned[link["id"]].append(task)

    entries = state.get("facts", {}).get(project, {})
    evidence = _suggestions(state, project) if entries else []
    # Library positions are local to one team and one revision. Never expose a fact ID.
    for position, fid in enumerate(dict.fromkeys([*entries, *pinned]), 1):
        if fid in entries:
            reason, row, days = _source(state, project, fid, evidence)
            counts["stale" if reason == "unverified" else reason] += 1
        else:
            reason, row, days = "missing", None, None

        due: set[str] = set()
        if reason == "missing":
            affected = _affected(tasks, [t["id"] for t in pinned[fid]])
        elif row is None or reason in ("expired", "stale"):
            affected = _impacts(state, project, fid)
        else:
            # Reassignment and procedure changes do not invalidate the source.
            identity = (row["version"], digest(row))
            outdated = [
                t["id"]
                for t in pinned.get(fid, [])
                if (t["fact"]["version"], t["fact"]["revision"]) != identity
            ]
            affected = _affected(tasks, outdated) if outdated else []
            if reason == "due":
                due = set(_impacts(state, project, fid)).difference(affected)
                day.due.update(due)
            if affected:
                reason = "superseded"
            elif reason == "current":
                continue

        day.invalid.update(affected)
        day.checks.append(
            dict(
                project=project,
                position=position if opened and row else None,
                version=row["version"] if row else None,
                days=days,
                reason=reason,
                affected=len(due) if reason == "due" else len(affected),
                due=len(due),
                next=_GUIDANCE[reason]
                if opened
                else "Check the archived team with the coordinator.",
            )
        )
    return counts


def _work(state: Record, project: str, day: _Day) -> Record:
    result = dict(
        total=0, done=0, accepted=0, active=0, blocked=0, ready=0, replies=0, corrections=0
    )
    occupied = {t["role"] for t in state["tasks"] if t["status"] == "active"}
    held = {d["task"] for d in state["decisions"] if d["status"] in ("pending", "decline")}
    available = (
        {e["role"] for e in state["employees"] if e.get("assignable", True) is True}
        - occupied
        - day.occupied
    )
    opened = any(p["id"] == project and p["status"] == "open" for p in state["projects"])
    done = {t["id"] for t in state["tasks"] if t["status"] == "done"}
    for position, task in enumerate(state["tasks"], 1):
        if task["project"] != project:
            continue
        result["total"] += 1
        try:
            if task["status"] == "done":
                result["done"] += 1
            unavailable = task["status"] == "open" and (
                task["role"] not in available or not state["skills"].get(task["role"])
            )
            held_back = task["status"] != "done" and (not opened or task["id"] in held)
            if unavailable or held_back or task["id"] in day.invalid:
                result["blocked"] += 1
                continue
            proposed = task["status"] == "open" and not task.get("stage")
            if proposed and task["id"] in state.get("drafts", {}):
                result["blocked"] += 1
                continue
            if blocked(state, task):
                if proposed:
                    day.dependencies(state, task, done)
                result["blocked"] += 1
                continue
            if "retry" in task and task.get("office_owner"):
                returned = visible_draft(state, task, "returned")
                if returned.get("status") == "completed" and returned.get("answer"):
                    result["corrections"] += 1
                    day.returns[task["role"]] += 1
            draft = visible_draft(state, task)
            if draft.get("status") == "completed" and draft.get("answer"):
                result["replies"] += 1
                if (
                    task["status"] == "done"
                    and task.get("office_owner")
                    and _current(state, task)
                    and task.get("draft_accepted") == digest(draft)
                ):
                    result["accepted"] += 1
            if task["status"] == "active":
                result["active"] += 1
            elif task["status"] == "open":
                result["ready"] += 1
                if proposed:
                    day.ready[task["id"]] = dict(
                        position=position, role=task["role"], project=project
                    )
            elif task["status"] != "done":
                result["blocked"] += 1
        except (ValueError, KeyError, TypeError):
            result["blocked"] += 1
    return result


def director(state: Record, project: str = "", *, occupied: frozenset[str] = frozenset()) -> Record:
    """Summarize each team without leaking names, contents, receipts or contacts."""
    if "progress" in state or state["domain"] == "software":
        raise ValueError("Check progress with the software coordinator.")
    for name in ("employees", "projects", "tasks"):
        rows = state[name]
        if len({r["id"] for r in rows}) != len(rows) or any(
            r.get("workspace", state["id"]) != state["id"] for r in rows
        ):
            raise ValueError("Check company scope and identity.")
    people = state["employees"]
    roles = {key(p["role"]) for p in people}
    if len(roles) != len(people):
        raise ValueError("Check ambiguous assignments.")
    day = _Day(occupied)
    if not _bounded(state):
        return dict(
            coordinator="coordinator" in roles,
            teams=[],
            totals={},
            resources={},
            stop=True,
            next="Check the work map limits before continuing.",
            signals=1,
            daily=day.summary("limit"),
        )
    teams = []
    totals: Counter[str] = Counter()
    facts: Counter[str] = Counter()
    for p in state["projects"]:
        pid = key(p["id"])
        if project and pid != project:
            continue
        members = sorted(key(e["role"]) for e in people if e["department"] == p["department"])
        if (
            not project
            and pid == "management"
            and members == ["coordinator"]
            and not state.get("facts", {}).get(pid)
            and not any(t["project"] == pid for t in state["tasks"])
            and not any(r.get("project") == pid for r in state.get("business_reports", []))
            and not any(r.get("project") == pid for r in state.get("business_imports", []))
        ):
            continue
        lead = state.get("leads", {}).get(p["department"], _LEADS.get(p["department"]))
        resources = _resources(state, pid, day, opened=p["status"] == "open")
        work = _work(state, pid, day)
        facts.update(resources)
        totals.update(work)
        teams.append(
            dict(
                project=pid,
                lead=lead if lead in members else None,
                members=members,
                resources=resources,
                open=p["status"] == "open",
                **work,
            )
        )
    plan = brief(state, project=project, occupied=occupied)
    daily = day.summary(plan["opportunities"][0]["signal"] if plan["stop"] else None)
    next_step = plan["next"]
    if not plan["stop"] and not plan["selected"] and not plan["pending"]:
        if daily["starts"]:
            next_step = "Review the suggested assignments."
        elif totals["active"]:
            next_step = "Check progress on active assignments."
        elif totals["total"] > totals["done"]:
            next_step = "Check staff availability and prerequisites."
    return dict(
        coordinator="coordinator" in roles,
        teams=teams,
        totals=dict(totals),
        resources=dict(facts),
        next=next_step,
        daily=daily,
        stop=plan["stop"],
        signals=len(plan["opportunities"]),
    )
