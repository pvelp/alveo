"""Owner decisions and next actions for a single Office snapshot."""

from alveo.bootstrap.professions import Record, key, line
from alveo.bootstrap.universal import _find
from alveo.orchestration.office_activity import visible_draft
from alveo.orchestration.office_plans import _current, _current_inputs
from alveo.ui.office import _ACTIONS


def _item(
    identifier: str,
    kind: str,
    title: str,
    reason: str,
    recommendation: str,
    task: str = "",
    *,
    urgent: bool = False,
) -> Record:
    return dict(
        id=identifier,
        kind=kind,
        priority="high" if urgent else "normal",
        title=title,
        reason=reason,
        recommendation=recommendation,
        task=task,
        options=["approve", "decline"] if kind == "question" else [],
    )


def _native(progress: Record) -> list[Record]:
    # The coordinator already chose actionable work and screened role/task labels.
    rows = []
    for index, item in enumerate(progress["decisions"]):
        action = item["action"]
        matches = [
            f"work-{i}"
            for i, work in enumerate(progress["work"])
            if work["role"] == item["role"] and work["task"] == item["task"]
        ]
        rows.append(
            _item(
                f"native:{index}",
                "native",
                " · ".join(filter(None, (item["role"], item["task"], action))),
                "The project coordinator manages this work.",
                _ACTIONS[action],
                matches[0] if len(matches) == 1 else "",
                urgent=action in ("reconcile", "application", "inspect"),
            )
        )
    return rows


def _assignment(state: Record, task: Record) -> Record | None:
    tid, title = task["id"], task["title"]
    draft = state.get("drafts", {}).get(tid)
    if draft and draft["status"] == "uncertain":
        return _item(
            f"draft:{tid}",
            "uncertain",
            title,
            "The original draft delivery has no confirmed outcome.",
            "Check the original receipt with the provider. Do not resend.",
            tid,
            urgent=True,
        )
    if (draft and (task["status"] == "open" or not visible_draft(state, task))) or (
        not draft
        and (
            not _current_inputs(state, task)
            or ("office_owner" in task and not _current(state, task))
        )
    ):
        return _item(
            f"draft:{tid}",
            "risk",
            title,
            "The assignment or its evidence has changed.",
            "Check the original recipient and prerequisites before continuing.",
            tid,
            urgent=True,
        )
    if task["status"] == "done":
        return None
    if task["role"] not in state["skills"]:
        return _item(
            f"task:{tid}",
            "risk",
            title,
            "The assigned role has no current procedure.",
            "Restore a reviewed procedure for this role.",
            tid,
            urgent=True,
        )
    if draft and draft["status"] in ("failed", "cancelled", "interrupted", "needs-person"):
        return _item(
            f"draft:{tid}",
            "risk",
            title,
            f"Draft delivery needs attention ({draft['status']}).",
            "Check the original delivery in the client before continuing.",
            tid,
        )
    if any(d["task"] == tid and d["status"] in ("pending", "decline") for d in state["decisions"]):
        return None
    if task["status"] in ("correction", "delayed", "waiting", "paused"):
        return _item(
            f"task:{tid}",
            "risk",
            title,
            f"The task is {task['status']}.",
            "Check the assignment and prerequisites with its owner.",
            tid,
        )
    if draft and draft["status"] == "completed" and task["status"] == "active":
        if not draft.get("answer"):
            return _item(
                f"draft:{tid}",
                "risk",
                title,
                "The completed draft has no readable reply.",
                "Check the original provider for the missing reply.",
                tid,
            )
        if task.get("office_owner"):
            return _item(
                f"draft:{tid}",
                "review",
                title,
                "A draft reply is ready for owner review.",
                "Read the current reply and check the assignment criteria in Office.",
                tid,
            )
    return None


def _service_task(state: Record, grant: Record) -> str:
    versions = state["deliverables"].get(grant.get("deliverable"))
    if not versions or grant.get("project") != state["id"]:
        return ""
    current = versions[-1]
    if current["version"] != grant.get("version") or current["revision"] != grant.get("revision"):
        return ""
    return str(current.get("task", ""))


def decisions(state: Record) -> list[Record]:
    """Project only the selected workspace. Keep provider receipts and notes private."""
    rows = []
    for i, grant in enumerate(state.get("grants", {}).values()):
        if grant["status"] == "uncertain":
            rows.append(
                _item(
                    f"service:{i}",
                    "uncertain",
                    "Unconfirmed service outcome",
                    "The service has no confirmed outcome for this request.",
                    "Reconcile the original service receipt. Do not resend.",
                    _service_task(state, grant),
                    urgent=True,
                )
            )
    if "progress" in state:
        rows.extend(_native(state["progress"]))
    else:
        for question in state["decisions"]:
            if question["status"] not in ("pending", "decline"):
                continue
            task = _find(state["tasks"], question["task"])
            if task["status"] == "done":
                continue
            if question["status"] == "pending":
                rows.append(
                    _item(
                        question["id"],
                        "question",
                        line(question["question"]),
                        f"Your decision is required for {task['title']}.",
                        "Check the scope. Declining pauses the task.",
                        task["id"],
                    )
                )
            else:
                rows.append(
                    _item(
                        f"declined:{question['id']}",
                        "risk",
                        task["title"],
                        "The owner declined a decision on this task.",
                        "Revise the proposal and raise a new question.",
                        task["id"],
                    )
                )
    for task in state["tasks"]:
        if issue := _assignment(state, task):
            rows.append(issue)
    for name, versions in state["deliverables"].items():
        current = versions[-1]
        status = current["status"]
        if status in ("pending", "returned", "stale"):
            rows.append(
                _item(
                    f"delivery:{name}",
                    "review" if status == "pending" else "risk",
                    name,
                    f"The latest deliverable is {status}.",
                    {
                        "pending": "Request independent review of the current version.",
                        "returned": "Address the review findings and submit a revised version.",
                        "stale": "Recheck the source and assignments before submitting again.",
                    }[status],
                    current.get("task", ""),
                    urgent=status == "stale",
                )
            )
    return sorted(rows, key=lambda row: row["priority"] != "high")


def decide(state: Record, id: str, outcome: str) -> Record:
    """Apply one answer in memory. Office previews and commits under its workspace lock."""
    from alveo.bootstrap.universal import _decision

    if "progress" in state or key(id) != id:
        raise ValueError("Select a local owner question.")
    question = _find(state["decisions"], id)
    task = _find(state["tasks"], question["task"])
    text = line(question["question"])
    effect = (
        "This pauses the task."
        if outcome == "decline"
        else "This answers the question only. Work still requires review."
    )
    title = f"{outcome.capitalize()} · {id}\n{text}\n{task['title']} · {task['id']}\n{effect}"
    _decision(state, dict(id=id, task=task["id"], outcome=outcome))
    return dict(title=title, recipient="Local workspace")
