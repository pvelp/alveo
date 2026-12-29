"""One projection shared by the owner chat and the live Office."""

from alveo.bootstrap.professions import Record, digest, key
from alveo.orchestration.decision_center import decisions
from alveo.orchestration.office_plans import blocked

_CLOSED = {"done", "applied", "approve", "cancelled"}


def map_office(state: Record) -> Record:
    """Summarize activity without revealing example, fact, answer or sample text."""
    work = [
        dict(
            id=t["id"],
            role=t["role"],
            status=t["status"],
            blocked=blocked(state, t),
            meeting=t.get("meeting"),
        )
        for t in state["tasks"]
        if t["status"] not in _CLOSED
    ]
    work.extend(
        dict(id=f"work-{index}", role=t["role"], status=t["state"], blocked=False, meeting=None)
        for index, t in enumerate(state.get("progress", {}).get("work", []))
        if t["state"] not in _CLOSED
    )
    issues = decisions(state)
    attention = {i["task"] for i in issues if i.get("task")}
    meetings = {t["meeting"] for t in work if t["meeting"]}
    facts = state.get("facts", {})
    counts = dict(
        owner=len(issues),
        library=sum(
            1
            for p in state["projects"]
            if p["status"] == "open"
            and isinstance(facts, dict)
            and isinstance(facts.get(p["id"]), dict)
            for fid, history in facts[p["id"]].items()
            if isinstance(history, list)
            and history
            and all(
                isinstance(row, dict)
                and row.get("workspace") == state["id"]
                and row.get("project") == p["id"]
                and row.get("id") == fid
                for row in history
            )
        ),
        training=sum(
            1
            for t in state.get("teaching", {}).values()
            if isinstance(t, dict) and t.get("workspace") == state["id"]
        ),
        analytics=sum(
            1
            for k, m in state.get("missions", {}).items()
            if m.get("workspace") == state["id"] and m.get("id") == k
        ),
        work=len(work),
        meeting=len(meetings),
    )
    people = []
    for person in state["employees"]:
        role = person["role"]
        rows = [t for t in work if t["role"] == role]
        waiting = any(t["id"] in attention for t in rows)
        group = any(t["meeting"] for t in rows)
        location = "owner" if waiting else "meeting" if group else "work"
        people.append(
            dict(role=role, room=location, workload=len(rows), attention=waiting, meeting=group)
        )
    return dict(rooms=counts, people=people, work=work, issues=issues)


def room(
    state: Record,
    name: str,
    filters: Record | None = None,
    *,
    occupied: frozenset[str] = frozenset(),
) -> Record:
    filters = filters or {}
    if filters and (
        name != "business"
        or set(filters) - {"period", "project", "channel"}
        or not all(isinstance(v, str) for v in filters.values())
    ):
        raise ValueError("Select known business filters.")
    if name == "business":
        if "progress" in state:
            from alveo.orchestration.company_intelligence import intelligence

            if filters:
                raise ValueError("Business filters need a company workspace.")
            return dict(
                room=name,
                revision=state["revision"],
                read_only=True,
                intelligence=intelligence(state),
            )
        from alveo.orchestration.business_reports import reports
        from alveo.orchestration.director import director

        return dict(
            room=name,
            revision=state["revision"],
            read_only=False,
            reports=reports(state, **filters),
            director=director(state, filters.get("project", ""), occupied=occupied),
        )
    if name == "analytics":
        from alveo.orchestration.company_intelligence import analytics

        report, missions = analytics(state)
        return dict(
            room=name,
            revision=state["revision"],
            count=len(missions),
            read_only="progress" in state,
            missions=missions,
            intelligence=report,
        )
    snapshot = map_office(state)
    if not isinstance(name, str) or name not in snapshot["rooms"]:
        raise ValueError("Select one known room.")
    result: Record = dict(
        room=name,
        revision=state["revision"],
        count=snapshot["rooms"][name],
        read_only="progress" in state,
    )
    if name == "owner":
        result["issues"] = snapshot["issues"]
    elif name == "library":
        from alveo.knowledge.project_brain import brain_view

        result.update(brain_view(state))
    elif name == "training":
        from alveo.learning.teaching import teaching_view

        result["candidates"] = teaching_view(state)
    elif name == "meeting":
        result["members"] = [p for p in snapshot["people"] if p["meeting"]]
        result["assignments"] = [t for t in snapshot["work"] if t["meeting"]]
    else:
        from alveo.bootstrap.company import connectable_starters

        result["starters"] = not result["read_only"] and bool(connectable_starters(state))
        result.update(people=snapshot["people"], work=snapshot["work"])
    return result


def library_check(state: Record, filters: Record) -> Record:
    """Resolve the exact check again on the final private Office read."""
    from alveo.knowledge.project_brain import _suggestions, library_item
    from alveo.orchestration.director import director

    selected = filters.get("check")
    if (
        set(filters) != {"revision", "check"}
        or type(filters["revision"]) is not int
        or filters["revision"] != state["revision"]
        or not isinstance(selected, dict)
        or type(selected.get("position")) is not int
    ):
        raise ValueError("Check the latest source list in Company.")
    project = key(selected.get("project"))
    checks = director(state, project)["daily"]["checks"]
    if not any(digest(row) == digest(selected) for row in checks):
        raise ValueError("The source changed. Check the latest list in Company.")
    fid = list(state["facts"][project])[selected["position"] - 1]
    fact = library_item(state, project, fid, _suggestions(state, project))
    return dict(
        room="library",
        revision=state["revision"],
        count=1,
        read_only=False,
        facts=[fact],
        suggestions=[],
    )
