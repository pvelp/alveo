"""One owner-reviewed local organization. No external accounts or model calls."""

from pathlib import Path

from alveo.bootstrap.professions import Record, digest, key, line, proposal
from alveo.bootstrap.universal import _find
from alveo.orchestration.business import metrics
from alveo.orchestration.goal_plan import plan_goal
from alveo.orchestration.office_plans import bind_task
from alveo.orchestration.workflow_rules import rule_view, rules_action

_INTAKE = {
    "travel": ("travel-agent", "quote", "Check dates, terms and expiry for the requested quote"),
    "marketplace": (
        "product-analyst",
        "stock",
        "Verify availability and compare the listing to current stock",
    ),
    "video": ("video-editor", "cut", "Check edit notes and identify affected timecodes"),
}


def company_plan(root: Path, uid: str, req: Record) -> Record:
    """Only invoked for an unregistered, previously unused workspace identity."""
    source = None
    if "document" in req:
        from alveo.knowledge.company_document import read_field

        idea, revision = read_field(root, req["document"], req["field"])
        source = dict(document=req["document"], field=req["field"], sha256=revision)
    elif "excerpt" in req:
        from alveo.knowledge.company_intake import extract

        idea = extract(req["excerpt"], req["field"])
    else:
        idea = line(req["idea"])
    if len(idea) > 460:
        raise ValueError("Summarize your company in 460 characters.")
    if "teams" in req:
        from alveo.bootstrap.portfolio import build_portfolio

        return build_portfolio(uid, idea, req["teams"])
    state = proposal(uid, dict(idea=idea))
    if source is not None:
        state["company_source"] = source
    # Replace the generic starter assignment only on the uncommitted candidate.
    state["tasks"] = []
    tasks = plan_goal(state, idea)
    for task in tasks:
        bind_task(state, task)
    state["tasks"] = tasks
    if state["domain"] in _INTAKE:
        role, condition, title = _INTAKE[state["domain"]]
        rules_action(
            root, state, dict(action="rule-create", role=role, condition=condition, title=title)
        )
    state["company_starters"] = {t["id"]: digest([t, state["skills"][t["role"]]]) for t in tasks}
    state["starter_rules"] = {k: digest(row) for k, row in state.get("workflow_rules", {}).items()}
    return state


def summary(state: Record) -> Record:
    """Only show the organization, work labels and supported capabilities."""
    people = []
    for person in state["employees"]:
        role = person["role"]
        skill = state["skills"].get(role, {})
        people.append(
            dict(
                role=role,
                department=person["department"],
                procedure=skill.get("procedure", "Unavailable"),
                tool=skill.get("tool"),
                availability=skill.get("availability", "unknown"),
                chat=state.get("chat_bindings", {}).get(role, {}).get("employee") == person["id"],
                grants=[],
            )
        )
    result: Record = dict(
        domain=state["domain"],
        departments=state["departments"],
        projects=[dict(id=p["id"], status=p["status"]) for p in state["projects"]],
        people=people,
        indicator=metrics(state)["indicator"] or "Accepted drafts",
        rules=rule_view(state)["rules"],
        work=[
            {
                k: t[k]
                for k in (
                    "id",
                    "role",
                    "title",
                    "status",
                    "project",
                    "wave",
                    "criterion",
                    "needs",
                    "deliverable",
                )
                if k in t
            }
            for t in state["tasks"]
        ],
        guidance="Local drafts only. Connect employees separately.",
    )
    if "leads" in state:
        result["leads"] = dict(state["leads"])
    if source := state.get("company_source"):
        result["source"] = {k: source[k] for k in ("document", "field", "sha256")}
    return result


def meeting(state: Record, req: Record, busy: set[str]) -> Record:
    """Prepare separate questions for the selected people. No implicit context exchange."""
    group = key(req["id"])
    title = line(req["title"])
    roles = req["attendees"].split(",")
    if len(set(roles)) != len(roles) or not 2 <= len(roles) <= 8 or "coordinator" in roles:
        raise ValueError("Choose two to eight distinct workers.")
    if any(t.get("meeting") == group for t in state["tasks"]):
        raise ValueError("Select a new meeting identifier.")
    planned = []
    for role in roles:
        worker = _find(state["employees"], key(role), "role")
        _find(state["employees"], worker["id"])
        dept = worker["department"]
        project = _find(state["projects"], dept)
        if (
            worker["id"] in busy
            or role != worker["role"]
            or role not in state["roles"]
            or not state["skills"].get(role)
            or worker.get("assignable", True) is not True
            or project["status"] != "open"
            or project["department"] != dept
        ):
            raise ValueError("Select available staff with active guidance.")
        tid = "meeting-" + digest([state["id"], group, role])[:24]
        if any(t["id"] == tid for t in state["tasks"]) or tid in state.get("drafts", {}):
            raise ValueError("Resolve the conflicting assignment.")
        task = dict(
            id=tid,
            meeting=group,
            role=role,
            project=dept,
            status="open",
            title=line(f"{title} · Give the {role} perspective and one decision for the owner."),
        )
        bind_task(state, task)
        planned.append(task)
    state["tasks"].extend(planned)
    return dict(
        title="\n\n".join(f"{t['role']} · {t['project']}\n{t['title']}" for t in planned),
        recipient="Local meeting drafts",
        task=planned[0]["id"],
    )


def connectable_starters(state: Record) -> list[Record]:
    """Only untouched, never-bound local drafts may follow their original employee."""
    from alveo.orchestration.office_plans import _current

    result = []
    for tid, pin in state.get("company_starters", {}).items():
        task = _find(state["tasks"], tid)
        role = task["role"]
        chat = state.get("chat_bindings", {}).get(role, {})
        if not chat.get("thread") or _current(state, task):
            continue
        person = _find(state["employees"], role, "role")
        if (
            pin == digest([task, state["skills"].get(role)])
            and task["status"] == "open"
            and tid not in state.get("drafts", {})
            and tid not in state.get("returned", {})
            and chat.get("employee") == task["office_owner"] == person["id"]
            and person.get("assignable", True) is True
            and person["department"] == task["project"]
            and _find(state["projects"], task["project"])["status"] == "open"
        ):
            result.append(task)
    return result


def _connect(root: Path, state: Record) -> Record:
    changes = []
    roles = set()
    for task in connectable_starters(state):
        role = task["role"]
        chat = state["chat_bindings"][role]
        bind_task(state, task)
        changes.append(f"{role} · {task['project']} · chat …{chat['thread'][-8:]}\n{task['title']}")
        roles.add(role)
        del state["company_starters"][task["id"]]
    if not changes:
        raise ValueError("No untouched starter assignments to connect.")
    rules = state.get("workflow_rules", {})
    for rid, pin in list(state["starter_rules"].items()):
        row = rules.get(rid)
        if (
            not row
            or row["role"] not in roles
            or digest(row) != pin
            or any(t.get("rule") == rid for t in state["tasks"])
        ):
            continue
        del rules[rid]
        del state["starter_rules"][rid]
        result = rules_action(
            root,
            state,
            dict(action="rule-create", **{k: row[k] for k in ("role", "condition", "title")}),
        )
        changes.append(f"{row['role']} · {result['title']}")
    return dict(title="\n\n".join(changes), recipient="Update local assignments only")


def action(state: Record, req: Record, busy: set[str], root: Path | None = None) -> Record:
    if "progress" in state or "roles" not in state:
        raise ValueError("Use a universal workspace for company actions.")
    command = req["command"]
    if command == "connect-starters" and root is not None:
        return _connect(root, state)
    if command == "meeting":
        return meeting(state, req, busy)
    from alveo.orchestration.office_plans import APPLICATION_FIELDS

    if command in APPLICATION_FIELDS and root is not None:
        from alveo.orchestration.application_journal import reconcile

        return reconcile(root, state, req)
    if command in ("business-record", "business-void"):
        from alveo.orchestration.business_reports import report_action

        return report_action(state, req)
    if command == "company-staff":
        from alveo.bootstrap.team_advice import staff
        from alveo.bootstrap.workforce import workforce

        suggestion = _find(workforce(state)["suggestions"], req["role"], "role")
        if not suggestion["addable"]:
            raise ValueError("Check existing roles and available departments.")
        count = len(state["employees"])
        result = staff(state, suggestion["brief"])
        if len(state["employees"]) != count + 1:
            raise ValueError("Review staffing changes separately.")
        return result
    if command == "company-plan":
        from alveo.orchestration.company_intelligence import prepare

        return prepare(state, req["missions"], busy)
    if command == "fact-choice":
        from alveo.knowledge.company_intake import compare

        return compare(state, req)
    if command in ("fact", "fact-work"):
        from alveo.knowledge.project_brain import brain_action

        return brain_action(state, req)
    if command in ("mission", "measure", "experiment"):
        from alveo.orchestration.missions import mission_action

        return mission_action(state, req)
    if command in ("teach", "practice"):
        from alveo.learning.teaching import teaching_action

        return teaching_action(state, req)
    raise ValueError("Unknown company action.")


def route(root: Path, req: Record, approval: str | None) -> Record:
    """Expose selected local views and reviewed operations without private journal export."""
    from alveo.bootstrap.universal import _transaction
    from alveo.orchestration.office_plans import COMPANY_FIELDS

    operation = req["action"]
    if operation == "company-view":
        filters = {k: v for k, v in req.items() if k not in ("action", "room")}
        if "room" not in req or approval is not None:
            raise ValueError("Select one read-only room.")
        snapshot = _transaction(
            root,
            {"action": "status"},
            optional=True,
            office_session=True,
            include_capacity=req["room"] == "business",
        )
        if not snapshot:
            raise ValueError("Select an existing workspace.")
        from alveo.ui.company_office import room

        return room(
            snapshot["workspace"],
            req["room"],
            filters,
            occupied=snapshot.get("busy_roles", frozenset()),
        )
    if operation == "company":
        if set(req) not in (
            {"action", "idea"},
            {"action", "idea", "teams"},
            {"action", "field", "excerpt"},
            {"action", "field", "document"},
        ):
            raise ValueError("Provide only the company brief or a labelled selection.")
        if "idea" in req:
            line(req["idea"])
        result = _transaction(root, req, approval)
    else:
        if not isinstance(req.get("command"), str) or req["command"] not in COMPANY_FIELDS:
            raise ValueError("Select a supported company action.")
        result = _transaction(root, dict(req, action="office-plan"), approval, office_session=True)
    if not result:
        raise ValueError("Review this workspace first.")
    return {k: v for k, v in result.items() if k in ("state", "changed", "digest", "result")}
