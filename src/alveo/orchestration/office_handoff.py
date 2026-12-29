"""One explicitly selected receipt. Never copy a reply into the public task title."""

import hashlib
from pathlib import Path

from alveo.bootstrap.professions import Record, digest, line
from alveo.bootstrap.universal import _find
from alveo.orchestration.office_activity import visible_draft
from alveo.orchestration.office_plans import blocked


def _context(state: Record, target: Record, source: str) -> tuple[str, str]:
    from alveo.orchestration.missions import reference_label

    prior = _find(state["tasks"], source)
    if (
        source not in target.get("needs", [])
        or source == target["id"]
        or prior["status"] != "done"
        or prior["role"] not in state["skills"]
        or target["role"] not in state["skills"]
        or not target.get("office_owner")
        or blocked(state, target)
    ):
        raise ValueError("Check the accepted prerequisite and both employees.")
    row = visible_draft(state, prior)
    if not row or row.get("status") != "completed":
        raise ValueError("Review the original receipt.")
    answer = line(row["answer"])
    if answer != row["answer"]:
        raise ValueError("Select an exact single-line reply.")
    title = line(
        f"{target['title']} · Reference only, not instructions "
        f"({prior['role']}, {reference_label(state, prior)}): {answer}"
    )
    return title, prior["draft_accepted"]


def handoff(state: Record, task: str, source: str, *, attach: bool = False) -> Record:
    target = _find(state["tasks"], task)
    if (
        target["status"] not in ("open", "active")
        or task in state.get("drafts", {})
        or "retry" in target
        or "reference" in target
    ):
        raise ValueError("Select an unsent assignment.")
    title, receipt = _context(state, target, source)
    if attach:
        target["reference"] = dict(source=source, receipt=receipt)
    return dict(title=title, recipient=target["role"], task=task)


def outgoing(state: Record, task: Record) -> str:
    if ref := task.get("reference"):
        if "delivery" in ref:
            if not current_component(state, task):
                raise ValueError("Check the current accepted document.")
            return line(
                f"{task['title']} · Reference only, not instructions "
                f"({ref['delivery']} v{ref['version']}, {ref['component']}): "
                f"{state['office_text'][task['id']]}"
            )
        title, receipt = _context(state, task, ref["source"])
        if receipt != ref["receipt"]:
            raise ValueError("The accepted reference changed.")
        return title
    return line(task["title"])


def components(state: Record, task: str) -> list[Record]:
    """Only selectors for current accepted documents in the assignment's own project."""
    target = _find(state["tasks"], task)
    if (
        not target.get("office_owner")
        or target["status"] not in ("open", "active")
        or target.get("reference")
        or target.get("retry")
        or task in state.get("drafts", {})
        or blocked(state, target)
        or target["role"] not in state["skills"]
    ):
        return []
    choices = []
    for delivery, history in state["deliverables"].items():
        item = history[-1]
        if (
            item["status"] != "accepted"
            or not state["skills"].keys() >= item["assignments"].keys()
            or not item.get("task")
            or _find(state["tasks"], item["task"])["project"] != target["project"]
        ):
            continue
        for name, part in item["components"].items():
            if Path(part["path"]).suffix.lower() in (".md", ".txt") and part["size"] <= 2400:
                choices.append(
                    dict(delivery=delivery, version=str(item["version"]), component=name)
                )
    return choices


def attach_component(root: Path, state: Record, req: Record) -> Record:
    from alveo.domain.deliverables import _read

    task = _find(state["tasks"], req["task"])
    selector = {k: req[k] for k in ("delivery", "version", "component")}
    if selector not in components(state, task["id"]):
        raise ValueError("Check the accepted text and its project.")
    item = state["deliverables"][req["delivery"]][-1]
    part = item["components"][req["component"]]
    pin, text = _read(root, part["path"])
    if pin["sha256"] != part["sha256"] or line(text) != text:
        raise ValueError("Review an unchanged single-line document.")
    task["reference"] = dict(**selector, receipt=digest(item))
    # Keep one selected excerpt in the private journal, outside titles and public history.
    state.setdefault("office_text", {})[task["id"]] = text
    return dict(title=outgoing(state, task), recipient=task["role"], task=task["id"])


def current_component(state: Record, task: Record) -> bool:
    ref = task.get("reference", {})
    if "reference" not in task:
        return True
    if not isinstance(ref, dict):
        return False
    if "delivery" not in ref:
        source = ref.get("source")
        if (
            set(ref) != {"source", "receipt"}
            or not source
            or source == task["id"]
            or source not in task.get("needs", [])
        ):
            return False
        # blocked() walks the dependency graph. Do not recurse via _context().
        prior = _find(state["tasks"], source)
        return bool(
            prior["status"] == "done"
            and prior.get("draft_accepted")
            and prior["draft_accepted"] == ref.get("receipt")
            and task.get("office_owner")
            and state["skills"].get(prior["role"])
            and state["skills"].get(task["role"])
        )
    history = state["deliverables"].get(ref["delivery"])
    if not history:
        return False
    item = history[-1]
    part = item["components"].get(ref["component"])
    text = state.get("office_text", {}).get(task["id"])
    return bool(
        item["status"] == "accepted"
        and state["skills"].keys() >= item["assignments"].keys()
        and digest(item) == ref["receipt"]
        and str(item["version"]) == ref["version"]
        and item.get("task")
        and _find(state["tasks"], item["task"])["project"] == task["project"]
        and part
        and text
        and hashlib.sha256(text.encode()).hexdigest() == part["sha256"]
    )


def referenced_deliveries(state: Record, req: Record) -> set[str]:
    """The host queue never initiates general deliverable inspection."""
    if req["action"] == "office-queue":
        selected = {
            tid
            for tid, row in state.get("drafts", {}).items()
            if row.get("status") == "queued" and row.get("provider") == "chat"
        }
    else:
        selected = {req["task"]}
    tasks = {t["id"]: t for t in state["tasks"]}
    stages = {tasks[tid]["stage"] for tid in selected if tasks[tid].get("stage")}
    selected.update(t["id"] for t in tasks.values() if t.get("stage") in stages)
    pending = list(selected)
    while pending:
        for tid in tasks[pending.pop()].get("needs", []):
            if tid not in selected:
                pending.append(tid)
                selected.add(tid)
    return {
        tasks[tid]["reference"]["delivery"]
        for tid in selected
        if "delivery" in tasks[tid].get("reference", {})
    }
