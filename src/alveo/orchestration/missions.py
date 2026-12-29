"""Private mission proposals, owner measurements and reviewed local experiments."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal

from alveo.bootstrap.professions import Record, digest, key, line
from alveo.bootstrap.universal import _find
from alveo.orchestration.employee_profile import assignment
from alveo.orchestration.office_activity import visible_draft
from alveo.orchestration.office_handoff import outgoing
from alveo.orchestration.office_plans import COMPANY_FIELDS, bind_task, project_available

_RECOMMEND = {
    "blocked": "Review the assignment, decisions and evidence.",
    "expired": "Revisit the deadline and create a new mission.",
    "needs-measurement": "Record an observation and the operator time spent since the last one.",
    "ready": "Prepare one local test of the hypothesis.",
    "target-reached": "Check the reported outcome with the owner.",
    "pending-review": "Review the existing draft before taking another measurement.",
    "archived": "Review retained history. This project is closed.",
    "review-limit": "Review the three experiments with the owner before setting a new objective.",
}


def _today() -> date:
    return datetime.now(UTC).date()


def _number(text: str) -> float:
    if (
        len(text) > 16
        or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text)
        or Decimal(text) != Decimal(str(float(text)))
    ):
        raise ValueError("Provide a short decimal measurement.")
    return float(text)


def _owner(state: Record, project: str, role: str, *, history: bool = False) -> Record:
    scope = _find(state["projects"], project)
    person = _find(state["employees"], role, "role")
    _find(state["employees"], person["id"])
    if (
        state["domain"] == "software"
        or scope.get("workspace", state["id"]) != state["id"]
        or person.get("workspace", state["id"]) != state["id"]
        or not project_available(state, scope, history=history)
        or person["department"] != scope["department"]
        or person.get("assignable", True) is not True
        or role == "coordinator"
        or role not in state.get("roles", [])
        or role not in state["skills"]
    ):
        raise ValueError("Select an available professional from the open project's department.")
    return person


def _current(state: Record, mission: Record, *, history: bool = False) -> bool:
    try:
        person = _owner(state, mission["project"], mission["role"], history=history)
    except ValueError:
        return False
    return bool(
        mission["workspace"] == state["id"]
        and mission["binding"] == assignment(state, person, mission["project"])
        and mission["skill"] == digest(state["skills"][mission["role"]])
    )


def _progress(mission: Record, latest: float) -> float:
    start, end = Decimal(str(mission["baseline"])), Decimal(str(mission["target"]))
    return float(100 * (Decimal(str(latest)) - start) / (end - start))


def _experiment_id(mission: Record, count: int) -> str:
    # Pin the objective and observations in their original journal order.
    inputs = {k: v for k, v in mission.items() if k not in ("samples", "experiments")}
    return "experiment-" + digest([inputs, mission["samples"][:count]])[:32]


def reference_label(state: Record, task: Record) -> str:
    """Only a verified experiment may substitute its opaque ID in human-facing text."""
    if "mission" not in task:
        return key(task["id"])
    if not current_experiment(state, task):
        raise ValueError("Check the original experiment.")
    return "experiment-" + digest([state["id"], task["id"]])[:24]


def _title(mission: Record, value: str) -> str:
    return line(
        f"Draft a test for {mission['title']} · {mission['hypothesis']} "
        f"· Latest {value} → {mission['target']}. "
        "Describe the comparison and stopping rule. No external actions."
    )


def _matches(state: Record, task: Record, mission: Record, count: int) -> bool:
    if not 1 <= count <= len(mission["samples"]) or task.get("due") != mission["deadline"]:
        return False
    title = _title(mission, str(mission["samples"][count - 1]["value"]))
    if "retry" in task:
        # Office can append or replace the title on one reviewed correction.
        original = state.get("returned", {}).get(task["id"], {})
        text = original.get("text", "")
        # A handoff can include a private reference after the original title.
        # Calling outgoing here would re-enter this same assignment guard.
        return bool(
            task.get("draft_returned") == digest(original)
            and (text == title or (task.get("reference") and text.startswith(title + " · ")))
        )
    return bool(task["title"] == title)


def _accepted(state: Record, task: Record) -> bool:
    if task["status"] != "done":
        return False
    try:
        row = visible_draft(state, task)
        text = outgoing(state, task)
    except ValueError:
        return False
    return bool(
        row.get("status") == "completed"
        and row.get("answer")
        and row.get("text") == text
        and task.get("draft_accepted") == digest(row)
    )


def current_experiment(state: Record, task: Record) -> bool:
    """Recheck the original observation and prior reviews at ordinary Office gates."""
    mission = state.get("missions", {}).get(task.get("mission"))
    if not mission or not _current(state, mission, history=task.get("status") == "done"):
        return False
    try:
        trial = _find(mission["experiments"], task["id"])
        person = _find(state["employees"], mission["role"], "role")
        index = mission["experiments"].index(trial)
        prior_ids = [t["id"] for t in mission["experiments"][:index]]
        if (
            task["mission"] != mission["id"]
            or task.get("needs", []) != prior_ids
            or task["project"] != mission["project"]
            or task["role"] != mission["role"]
            or task.get("office_binding") != mission["binding"]
            or task.get("office_owner") != person["id"]
            or not _matches(state, task, mission, trial["count"])
            or task["id"] != _experiment_id(mission, trial["count"])
            or any(
                d["task"] == task["id"] and d["status"] in ("pending", "decline")
                for d in state["decisions"]
            )
        ):
            return False
        if task["status"] != "done" and (
            date.fromisoformat(mission["deadline"]) < _today()
            or trial["count"] != len(mission["samples"])
            or index != len(mission["experiments"]) - 1
        ):
            return False
        return all(_accepted(state, _find(state["tasks"], tid)) for tid in prior_ids)
    except ValueError:
        return False


def _reviews(state: Record, mission: Record) -> tuple[int, str]:
    accepted = 0
    for trial in mission["experiments"]:
        try:
            task = _find(state["tasks"], trial["id"])
        except ValueError:
            return accepted, "blocked"
        if not current_experiment(state, task):
            return accepted, "blocked"
        if not _accepted(state, task):
            return accepted, "blocked" if task["status"] == "done" else "pending-review"
        accepted += 1
    return accepted, ""


def _report(state: Record, mission: Record) -> Record:
    samples = mission["samples"]
    latest = samples[-1]["value"] if samples else None
    progress = _progress(mission, latest) if latest is not None else None
    missing = [s["sample"] for s in samples if s["minutes"] is None]
    minutes = sum(s["minutes"] or 0 for s in samples)
    accepted, review = _reviews(state, mission)
    trials = mission["experiments"]
    if not _current(state, mission, history=True):
        status = "blocked"
    elif _find(state["projects"], mission["project"])["status"] == "closed":
        status = "blocked" if review else "archived"
    elif date.fromisoformat(mission["deadline"]) < _today():
        status = "expired"
    elif review:
        status = review
    elif progress is not None and progress >= 100:
        status = "target-reached"
    elif not samples or (trials and trials[-1]["count"] == len(samples)):
        status = "needs-measurement"
    elif len(trials) >= 3:
        status = "review-limit"
    else:
        status = "ready"
    fields = ("id", "project", "title", "role", "baseline", "target", "deadline", "hypothesis")
    return dict(
        **{k: mission[k] for k in fields},
        direction="increase" if mission["target"] > mission["baseline"] else "decrease",
        samples=[dict(s) for s in samples],
        latest=latest,
        progress=progress if status != "blocked" else None,
        status=status,
        recommendation=_RECOMMEND[status],
        can_measure=status in ("needs-measurement", "ready"),
        can_experiment=status == "ready",
        missing_minutes=missing,
        accepted=accepted,
        minutes=minutes if samples and not missing else None,
        accepted_per_hour=(
            60 * accepted / minutes if minutes and not missing and status != "blocked" else None
        ),
    )


def mission_view(state: Record) -> list[Record]:
    """Project local observations without exposing bindings or other workspaces."""
    return [
        _report(state, mission)
        for mid, mission in state.get("missions", {}).items()
        if mission["workspace"] == state["id"] and mission["id"] == mid
    ]


def _create(state: Record, req: Record, mid: str) -> Record:
    project, role = key(req["project"]), key(req["role"])
    person = _owner(state, project, role)
    title, hypothesis = line(req["title"]), line(req["hypothesis"])
    baseline, target = _number(req["baseline"]), _number(req["target"])
    deadline = date.fromisoformat(req["deadline"])
    if mid in state.get("missions", {}) or baseline == target:
        raise ValueError("Select a new mission and a target different from the baseline.")
    if deadline.isoformat() != req["deadline"] or deadline < _today():
        raise ValueError("Check the UTC deadline in YYYY-MM-DD format.")
    mission = dict(
        id=mid,
        project=project,
        role=role,
        title=title,
        hypothesis=hypothesis,
        baseline=baseline,
        target=target,
        deadline=deadline.isoformat(),
        workspace=state["id"],
        binding=assignment(state, person, project),
        skill=digest(state["skills"][role]),
        samples=[],
        experiments=[],
    )
    # Reserve room for a serialized numeric reading in every future local draft.
    _title(mission, "0" * 24)
    state.setdefault("missions", {})[mid] = mission
    return dict(
        title=f"{mid} · {project} · {title}\n{baseline} → {target} by {deadline} UTC\n{hypothesis}",
        recipient=person["name"],
    )


def _measure(state: Record, mission: Record, req: Record) -> Record:
    sample, source = key(req["sample"]), line(req["source"])
    value = _number(req["value"])
    minutes = _number(req["minutes"]) if req["minutes"] else None
    if minutes is not None and minutes <= 0:
        raise ValueError("Report positive incremental operator minutes or leave them blank.")
    if any(s["sample"] == sample for m in state["missions"].values() for s in m["samples"]):
        raise ValueError("Record each observation once.")
    mission["samples"].append(
        dict(
            sample=sample,
            source=source,
            value=value,
            minutes=minutes,
            date=_today().isoformat(),
            verified=False,
        )
    )
    effort = f"{minutes} min" if minutes else "effort unknown"
    title = f"{mission['id']} · {sample} · {value} · {source} · {effort}"
    return dict(
        title=f"{title}\nOwner report, unverified",
        recipient=mission["role"],
    )


def _experiment(state: Record, mission: Record) -> Record:
    count = len(mission["samples"])
    tid = _experiment_id(mission, count)
    if any(t["id"] == tid for t in state["tasks"]) or tid in state.get("drafts", {}):
        raise ValueError("Check existing draft identities.")
    title = _title(mission, str(mission["samples"][-1]["value"]))
    task: Record = dict(
        id=tid,
        mission=mission["id"],
        project=mission["project"],
        role=mission["role"],
        title=title,
        status="open",
        needs=[t["id"] for t in mission["experiments"]],
        due=mission["deadline"],
    )
    bind_task(state, task)
    state["tasks"].append(task)
    mission["experiments"].append(dict(id=tid, count=count))
    return dict(title=title, recipient=task["role"], task=tid)


def mission_action(state: Record, req: Record) -> Record:
    """Change only the caller's candidate under the existing Office confirmation."""
    if not all(isinstance(v, str) for v in req.values()):
        raise ValueError("Use text fields for mission requests.")
    command = req.get("command", "")
    if (
        command not in ("mission", "measure", "experiment")
        or req.get("action", "office-plan") != "office-plan"
        or (set(req) - {"action"} != {"command", *COMPANY_FIELDS[command].split()})
    ):
        raise ValueError("Check the mission request fields.")
    mid = key(req["id"])
    if command == "mission":
        return _create(state, req, mid)
    mission = state.get("missions", {}).get(mid)
    if not mission or mission["id"] != mid or mission["workspace"] != state["id"]:
        raise ValueError("Select a mission from this workspace.")
    from alveo.orchestration.company_replay import mission_journals

    if mid not in mission_journals(state):
        raise ValueError("Check original mission evidence before continuing.")
    report = _report(state, mission)
    if command == "measure" and report["can_measure"]:
        return _measure(state, mission, req)
    if command == "experiment" and report["can_experiment"]:
        return _experiment(state, mission)
    raise ValueError(report["recommendation"])
