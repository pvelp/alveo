"""Local staffing and procedure gaps from a single business workspace."""

from alveo.bootstrap.professions import Record, key
from alveo.bootstrap.role_library import playbook, teams
from alveo.bootstrap.team_advice import _canonical, staff
from alveo.learning.teaching import _baseline
from alveo.orchestration.goal_plan import _available

# The compound designer names also match the general designer in a video brief.
_BRIEFS = {"motion-designer": "animation", "sound-designer": "audio"}


def _row(role: str, reason: str) -> Record:
    book = playbook(role) if role != "unknown" else {}
    return dict(
        role=role,
        reason=reason,
        procedure=book.get("procedure", ""),
        tools=book.get("tools", []),
        addable=False,
    )


def _suggest(state: Record, role: str, optional: bool) -> Record:
    """Offer the existing preview only if it can add exactly this profession."""
    brief = _BRIEFS.get(role, role)
    reason = "Optional catalogue role." if optional else "Unfilled preset role."
    # Isolate all four collections changed by staff. Discard its private preview.
    candidate = dict(state)
    for field in ("employees", "roles", "skills", "unfilled"):
        candidate[field] = state[field].copy()
    try:
        staff(candidate, brief)
    except ValueError:
        return _row(role, reason + " Staffing unavailable. Check assignments and department.")
    added = candidate["roles"][len(state["roles"]) :]
    if list(map(_canonical, added)) != [role]:
        return _row(role, reason + " A single-role staffing preview is unavailable.")
    return dict(
        _row(role, reason + " Local guidance only. Tools unverified. No permissions or chat."),
        addable=True,
        brief=brief,
    )


def _current(role: str, skill: Record) -> bool:
    try:
        return skill.get("version") == "1.0.0" and skill.get("sha256") == _baseline(role, skill)
    except ValueError:
        return False


def _report(state: Record) -> Record:
    if any(
        row.get("workspace", state["id"]) != state["id"]
        for name in ("employees", "projects", "tasks")
        for row in state[name]
    ):
        raise ValueError("Check the roster scope.")
    available = _available(state)
    people = {_canonical(p["role"]): p for p in state["employees"]}
    assigned = {_canonical(r) for r in state["roles"]}
    vacant = {_canonical(r) for r in state["unfilled"]}
    if (
        len(people) != len(state["employees"])
        or any(key(p["id"]) != p["id"] for p in people.values())
        or len(assigned) != len(state["roles"])
        or len(vacant) != len(state["unfilled"])
        or len(set(state["departments"])) != len(state["departments"])
    ):
        raise ValueError("Check ambiguous staffing.")

    gaps = []
    reuse = []
    suggestions = []
    catalogue = set(teams().get(state["domain"], []))
    unknown = False
    for role in sorted(people.keys() | assigned | vacant | catalogue):
        try:
            book = playbook(role)
        except ValueError:
            unknown = True
            continue
        person = people.get(role)
        if not person:
            if role in assigned:
                gaps.append(_row(role, "Check the missing employee for this assignment."))
                continue
            if role in vacant:
                gaps.append(_row(role, "The preset has no employee in this role."))
            suggestions.append(_suggest(state, role, optional=role not in vacant))
            continue

        actual = person["role"]
        skill = state["skills"].get(actual, {})
        if not _current(actual, skill):
            gaps.append(_row(role, "Restore or review the missing or changed procedure."))
            continue
        if actual == "coordinator":
            # Coordination is reserved and never a draft worker in goal planning.
            continue
        if actual not in available or person["department"] not in state["departments"]:
            gaps.append(_row(role, "Check assignment, active work and open department."))
            continue
        tool = skill.get("tool")
        status = "Tools unverified."
        if tool in book["tools"] and skill.get("availability") == "missing":
            status = f"{tool} missing."
            gaps.append(_row(role, status + " Verify availability before delivery."))
        chat = state.get("chat_bindings", {}).get(actual, {})
        bound = chat.get("employee") == person["id"] and bool(chat.get("thread"))
        connection = "Chat bound." if bound else "Chat unbound."
        reuse.append(_row(role, f"Existing procedure. {connection} {status} No permissions added."))

    if unknown:
        gaps.append(_row("unknown", "A local role has no catalogue guidance. Review it locally."))
    return dict(gaps=gaps, reuse=reuse, suggestions=suggestions)


def workforce(state: Record) -> Record:
    """Return only catalogue guidance and screened readiness, never workspace text."""
    try:
        return _report(state)
    except (KeyError, TypeError, ValueError, AttributeError):
        gap = _row("unknown", "Resolve incomplete or ambiguous staffing before continuing.")
        return dict(gaps=[gap], reuse=[], suggestions=[])
