"""Plan and review local Office drafts under the existing workspace lock."""

from pathlib import Path

from alveo.bootstrap.professions import Record, digest, line
from alveo.bootstrap.universal import _find
from alveo.orchestration.employee_profile import assignment, remember

APPLICATION_FIELDS = {
    "business-import": "project channel path",
    "business-correct": "project channel path",
    "business-disable": "source",
    "business-exclude": "source",
}

COMPANY_FIELDS = {
    **APPLICATION_FIELDS,
    "connect-starters": "",
    "meeting": "id title attendees",
    "fact-choice": "project id version field source excerpt second alternative choice expires",
    "fact": "project id title source expires version",
    "fact-work": "project id version role",
    "mission": "project id title role baseline target deadline hypothesis",
    "measure": "id value source minutes sample",
    "experiment": "id",
    "business-record": "id project channel date kind value currency subject",
    "business-void": "id",
    "company-plan": "missions",
    "company-staff": "role",
    "teach": "id role example",
    "practice": "id baseline candidate expected",
}

FIELDS = {
    **COMPANY_FIELDS,
    "stage": "task",
    "stage-pause": "task",
    "stage-resume": "task",
    "handoff": "task source",
    "component": "task delivery version component",
    "staff": "brief",
    "decision": "id outcome",
    "rule-create": "role title condition",
    "rule-event": "event text",
    "rule-pause": "id",
    "rule-resume": "id",
    "note": "employee project kind text",
    "goal": "title due",
    "accept": "task seen",
    "return": "task seen text",
    "cycle-auto": "role title time timezone start",
    "cycle-create": "role title time timezone start",
    "cycle-pause": "id",
    "cycle-resume": "id",
    "cycle-tick": "",
}


def project_available(state: Record, scope: Record, *, history: bool = False) -> bool:
    """Only completed records can be inspected after the department closes."""
    return scope["status"] == "open" or (
        history
        and scope["status"] == "closed"
        and all(t["status"] == "done" for t in state["tasks"] if t["project"] == scope["id"])
    )


def bind_task(state: Record, task: Record) -> None:
    person = _find(state["employees"], task["role"], "role")
    task.update(
        office_owner=person["id"], office_binding=assignment(state, person, task["project"])
    )


def _current(state: Record, task: Record) -> bool:
    person = _find(state["employees"], task["role"], "role")
    return task.get("office_owner") == person["id"] and task.get("office_binding") == assignment(
        state, person, task["project"]
    )


def _current_inputs(state: Record, task: Record) -> bool:
    from alveo.orchestration.office_handoff import current_component

    if "fact" in task:
        from alveo.knowledge.project_brain import current_fact

        if not current_fact(state, task):
            return False
    if "mission" in task or any(
        trial["id"] == task["id"]
        for mission in state.get("missions", {}).values()
        for trial in mission.get("experiments", [])
    ):
        from alveo.orchestration.missions import current_experiment

        if not current_experiment(state, task):
            return False
    return current_component(state, task)


def blocked(state: Record, task: Record) -> bool:
    return _unavailable(state, task) or _blocked_chain(state, list(task.get("needs", [])))


def _unavailable(state: Record, task: Record) -> bool:
    return not _current_inputs(state, task) or (
        "office_owner" in task and not _current(state, task)
    )


def _blocked_chain(state: Record, pending: list[str]) -> bool:
    checked: set[str] = set()
    while pending:
        predecessor = pending.pop()
        if predecessor in checked:
            continue
        prior = _find(state["tasks"], predecessor)
        row = state.get("drafts", {}).get(predecessor, {})
        if (
            not _current_inputs(state, prior)
            or prior["status"] != "done"
            or not _current(state, prior)
            or not row.get("answer")
            or row.get("status") != "completed"
            or row.get("workspace") != state["id"]
            or row.get("task") != predecessor
            or row.get("role") != prior["role"]
            or row.get("employee") != prior["office_owner"]
            or prior.get("draft_accepted") != digest(row)
        ):
            return True
        checked.add(predecessor)
        pending.extend(prior.get("needs", []))
    return False


def check_retry(task: Record, row: Record) -> None:
    if retry := task.get("retry"):
        if retry != route(row):
            raise ValueError("Return work to the original recipient only.")


def route(row: Record) -> Record:
    return {k: row.get(k) for k in ("provider", "employee", "pin", "target", "agent")}


def _review(state: Record, req: Record) -> Record:
    from alveo.orchestration.office_activity import visible_draft
    from alveo.orchestration.office_desktop import _check

    task = _find(state["tasks"], req["task"])
    row = visible_draft(state, task)
    if (
        not task.get("office_owner")
        or blocked(state, task)
        or not row.get("answer")
        or row["status"] != "completed"
        or digest(row) != req["seen"]
        or any(h[-1].get("task") == task["id"] for h in state["deliverables"].values())
    ):
        raise ValueError("Inspect the current draft before making this decision.")
    _check(state, row, dispatch=False)
    preview = task["title"]
    if req["command"] == "accept":
        task.update(status="done", draft_accepted=req["seen"])
    else:
        if "retry" in task:
            raise ValueError("A second correction needs owner intervention.")
        text = line(req["text"])
        amended = f"{preview} · Correction: {text}"
        preview = line(amended) if len(amended) <= 600 else text
        if task.get("reference"):
            from alveo.orchestration.office_handoff import outgoing

            outgoing(state, dict(task, title=preview))
        task.update(retry=route(row), title=preview, draft_returned=req["seen"])
        state.setdefault("returned", {})[task["id"]] = state["drafts"].pop(task["id"])
    return dict(title=preview, recipient=row["name"], task=task["id"])


def operate(
    state: Record,
    req: Record,
    *,
    busy: set[str] | None = None,
    root: Path | None = None,
    workspaces: Record | None = None,
) -> Record:
    command = req["command"]
    if command == "due" and req == dict(action="office-plan", command="due", workspace=state["id"]):
        from alveo.orchestration.operation_cycle import _tick

        before = len(state["tasks"])
        _tick(state, automatic=True)
        for task in state["tasks"][before:]:
            bind_task(state, task)
        return dict(created=len(state["tasks"]) - before)

    if command in ("stage", "stage-pause", "stage-resume", "advance"):
        from alveo.orchestration.office_stage import run_stage

        if (
            root is None
            or workspaces is None
            or set(req) != {"action", "command", "task"}
            or not isinstance(req["task"], str)
        ):
            raise ValueError("Select exactly one goal.")
        return run_stage(root, state, req, workspaces)
    if set(req) != {"action", "command", *FIELDS[command].split()} or not all(
        isinstance(v, str) for v in req.values()
    ):
        raise ValueError("Unknown or malformed Office request.")
    if command in COMPANY_FIELDS:
        from alveo.bootstrap.company import action

        return action(state, req, busy or set(), root)
    if command == "component":
        from alveo.orchestration.office_handoff import attach_component

        if root is None:
            raise ValueError("Select the workspace first.")
        return attach_component(root, state, req)
    if command == "handoff":
        from alveo.orchestration.office_handoff import handoff

        return handoff(state, req["task"], req["source"], attach=True)
    if command == "decision":
        from alveo.orchestration.decision_center import decide

        return decide(state, req["id"], req["outcome"])
    if command == "staff":
        from alveo.bootstrap.team_advice import staff

        return staff(state, req["brief"])
    if command.startswith("rule-"):
        from alveo.orchestration.workflow_rules import rules_action

        if root is None:
            raise ValueError("Select the workspace first.")
        fields = {k: req[k] for k in FIELDS[command].split()}
        return rules_action(root, state, dict(action=command, **fields))
    if command == "note":
        return remember(state, req)
    if command in ("accept", "return"):
        return _review(state, req)
    if command == "goal":
        from alveo.orchestration.goal_plan import plan_goal

        available = [
            dict(p, assignable=False) if busy and p["id"] in busy else p for p in state["employees"]
        ]
        tasks = plan_goal(dict(state, employees=available), req["title"], req["due"])
        for task in tasks:
            bind_task(state, task)
        state["tasks"].extend(tasks)
        summary = "\n\n".join(
            f"Wave {t['wave']} · {t['role']} · {t['project']} {t['due']}\n"
            f"{t['title']}\nCheck: {t['criterion']}"
            for t in tasks
        )
        return dict(title=summary, recipient="Local team", task=tasks[0]["id"])
    from alveo.orchestration.operation_cycle import cycle_action

    before = len(state["tasks"])
    result = cycle_action(
        state,
        dict(
            action="cycle-create" if command == "cycle-auto" else command,
            **{k: req[k] for k in FIELDS[command].split()},
        ),
    )
    for task in state["tasks"][before:]:
        bind_task(state, task)
    if command == "cycle-tick":
        summary = f"{result['skipped']} skipped\n" + "\n".join(
            f"{i['date']} · {i['scheduled_at']} · {i['role']} · {i['title']} · {i['disposition']}"
            for i in result["occurrences"]
        )
        return dict(title=summary, recipient="Local task queue")
    if command == "cycle-auto":
        state["cycles"][result["id"]]["automatic"] = True
    scope = (
        " · Automatic local drafts while Office is open. Missed dates require review."
        if state["cycles"][result["id"]].get("automatic") and command != "cycle-pause"
        else ""
    )
    when = f"{result['start']} · {result['time']} {result['timezone']}"
    return dict(
        title=f"{result['title']}\n{when}{scope}",
        recipient=result["role"],
    )
