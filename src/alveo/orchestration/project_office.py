"""Private draft assignments for an existing team. No imported chat history."""

from pathlib import Path

from alveo.bootstrap.professions import Record, digest, practice
from alveo.bootstrap.start_environment import default_store
from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import chat_history
from alveo.ui.office import board_view


def project_state(
    root: Path, registration: Record, states: Record, *, progress: bool = False
) -> Record:
    """Bind the draft namespace to this registration and exact employee identities."""
    store = default_store(root)
    bindings: dict[str, str] = {}
    kind = registration["project_kind"]
    report: Record = {"people": [], "work": [], "decisions": []}
    binding = None
    if registration["project_kind"] == "software" and store.exists():
        with chat_history(root, store) as log:
            board = replay(log)
            binding = log.binding
            if progress:
                report = board_view(log, board, store)
            if board.coordinator:
                bindings["coordinator"] = board.coordinator
            bindings.update(board.members)
    uid = (
        "office-"
        + digest(
            [
                str(root),
                registration["registration_instance"],
                registration["registration_sha256"],
                binding,
                bindings,
            ]
        )[:24]
    )
    employees = []
    chats = {}
    for role, thread in bindings.items():
        person = "person-" + digest([uid, role, thread])[:16]
        employees.append(dict(id=person, name=role, role=role, department="software"))
        if role != "coordinator":
            chats[role] = dict(thread=thread, employee=person)
    return dict(
        id=uid,
        name=root.name,
        domain=kind,
        progress=report,
        departments=[kind],
        projects=[dict(id=kind, name=root.name, department=kind, status="open")],
        employees=employees,
        chat_bindings=chats,
        skills={role: practice(role) for role in chats},
        decisions=[],
        deliverables={},
        **states.get(uid, dict(tasks=[], drafts={}, revision=1)),
    )


def add_progress(report: Record, view: Record) -> None:
    """Only add the same allowlisted progress fields as the standalone Office."""
    people = {e["role"]: e for e in report["people"]}
    for e in view["employees"]:
        e.update(people.get(e["role"], {}))
        e["assignable"] = e["role"] != "coordinator"
    for i, row in enumerate(report["work"]):
        view["tasks"].append(
            dict(
                id=f"work-{i}",
                title=row["task"] or row["role"].replace("-", " ").title() + " · Project work",
                role=row["role"],
                status=row["state"],
                project="software",
                native=True,
            )
        )
    totals = view["totals"]
    totals["total"] = len(view["tasks"])
    totals["open"] += sum(
        row["state"] not in ("applied", "cancelled", "approve") for row in report["work"]
    )
    totals["pending"] += sum(row["state"] == "review" for row in report["work"])
    totals["decisions"] += [
        " · ".join(filter(None, [r["role"], r["task"], r["action"]])) for r in report["decisions"]
    ]
    view["readOnly"] = not any(e["assignable"] for e in view["employees"])
    view["hint"] = (
        "Choose a teammate for a draft. Code tasks stay with the coordinator."
        if not view["readOnly"]
        else "Ask your project coordinator to connect the team, then reopen Office."
    )
    if view["domain"] != "software":
        view["hint"] = "This registration has no software team journal. Keep the existing setup."
