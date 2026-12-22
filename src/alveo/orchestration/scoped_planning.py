"""Propose the smallest team for explicitly scoped existing edits."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

from alveo.orchestration.batch_selection import _paths
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Assign, Board, Claim
from alveo.orchestration.chat_routing import specialties
from alveo.orchestration.chat_strategy import select
from alveo.orchestration.grouped_proposals import GroupTooLarge
from alveo.orchestration.project_chats import _check_idle_turns, _coordinate
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes.chat_code import Scope, snapshot
from alveo.providers.runtimes.code_contract import _distinct, source_candidate, test_paths

if TYPE_CHECKING:
    from alveo.orchestration.coordinator_waves import Availability


def _simple(root: Path, summary: str, scope: Scope, role: str) -> bool:
    # Ignore file names when interpreting role cues or a vague objective.
    original = summary
    for path in sorted((*scope.editable, *scope.context), key=len, reverse=True):
        summary = summary.replace(path, " ")
    if set(specialties(summary)) - {role}:
        return False
    files = snapshot(root, scope)
    return all(
        select(text.encode(), scope, files)["path"] == "light" for text in (original, summary)
    )


def recommend_edits(
    log: ChatLog,
    store: Path,
    board: Board,
    feature: str,
    activity: "Availability",
    candidates: dict[str, str],
    busy: list[str],
    capacity: int,
) -> dict[str, Any]:
    """Use only the supplied files and the current ready wave. No implicit reads."""
    code = activity.code
    reviewer = "quality-reviewer"
    if (
        activity.mode != "balanced"
        or not code
        or not code.keys() <= candidates.keys()
        or not activity.assigned.keys() <= code.keys()
        or reviewer not in board.members
    ):
        raise ValueError("Choose ready Balanced edits and a connected independent reviewer.")
    _check_idle_turns(board, activity.threads)
    roles = {}
    for task, scope in code.items():
        named = _paths(candidates[task])
        if (
            scope.profile not in ("unittest", "web")
            or scope.create
            or len(scope.editable) != 1
            or len(scope.context) != 1
            or not source_candidate(scope.editable[0], scope.profile)
            or not test_paths(tuple(scope.context), scope.profile)
            or scope.editable[0] not in named
            or not named <= {*scope.editable, *scope.context}
        ):
            raise ValueError("Name one existing source per edit and supply one read-only test.")
        specialist = "backend" if scope.profile == "unittest" else "frontend"
        role = activity.assigned.get(task, specialist)
        if role == reviewer or role not in board.members:
            raise ValueError("Choose a connected author distinct from the reviewer.")
        roles[task] = role
    first = next(t for t in candidates if t in code)
    author = roles[first]
    slots = max(0, capacity - len(busy))
    report: dict[str, Any] = {
        "mode": "balanced",
        "busy": busy,
        "idle": [r for r in board.members if r not in busy],
        "reviewer": reviewer,
        "plan_id": None,
        "slots": 0,
    }
    proposals: list[dict[str, str]] = []
    output = {"availability": report, "suggested_assignments": proposals}
    if not slots or author in busy or reviewer in busy:
        return output

    chosen = {first: code[first]}
    root = log.project.root
    if len(code) > 1 and slots > 1 and _simple(root, candidates[first], code[first], author):
        for task, summary in candidates.items():
            if task not in code or task == first or len(chosen) >= slots:
                continue
            peer = code[task]
            if roles[task] != author or peer.profile != code[first].profile:
                continue
            paths = tuple(
                name for s in (*chosen.values(), peer) for name in (*s.editable, *s.context)
            )
            try:
                _distinct(paths)
            except ValueError:
                continue
            if _simple(root, summary, peer, author):
                chosen[task] = peer
    # Only an oversized shared prompt permits dropping a peer. Stale
    # snapshots, invalid assignments or receipt failures must still stop.
    while True:
        command = Assign(
            action="assign",
            mode="balanced",
            coordinator=activity.coordinator,
            threads=activity.threads,
            focus=activity.focus,
            feature=feature,
            group_author=len(chosen) > 1,
            code=chosen,
            assigned=dict.fromkeys(chosen, author),
        )
        try:
            preview = _coordinate(log, store, command, approval=None)
            break
        except GroupTooLarge:
            if len(chosen) == 1:
                raise
            chosen.popitem()
    if not isinstance(preview, dict) or preview["state"] != "preview":
        raise ValueError("Refresh the Balanced preview.")
    claim = Claim.model_validate(preview["operation"])
    if (
        not claim.grant
        or claim.grant.reviewer != board.members[reviewer]
        or claim.grant.group_author != command.group_author
        or claim.supersedes
        or [job.task for job in claim.pending] != list(chosen)
    ):
        raise ValueError("Check existing proposals and roles before grouping.")
    for job in claim.pending:
        if (
            not job.task
            or job.thread != board.members[author]
            or job.feature != feature
            or not job.code
            or job.code.scope != chosen[job.task]
            or _digest(snapshot(root, job.code.scope)) != job.code.source
        ):
            raise ValueError("Refresh the scoped assignment.")
        proposals.append({"task": job.task, "role": author, "reason": "scoped Balanced edit"})
    report.update(
        slots=1,
        plan_id=preview["plan_id"],
        assignment=command.model_dump(mode="json", include={"code", "assigned", "group_author"}),
    )
    return output
