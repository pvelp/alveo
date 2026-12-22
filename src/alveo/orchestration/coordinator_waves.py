"""Bounded read-only projections. Only live canonical rows can authorize a preview."""

from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from alveo.config.models import ConfigModel, StableId
from alveo.context.request import CHAT_REQUEST_LIMIT
from alveo.orchestration.batch_selection import (
    dependency_groups,
    held_scopes,
    manual_gate,
    references,
)
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_protocol import Assign, Board, Claim, Focus, HostId, Thread
from alveo.orchestration.chat_routing import _match, independent, specialties
from alveo.orchestration.project_chats import (
    _check_idle_turns,
    _check_snapshots,
    _coordinate,
    incomplete_roster,
)
from alveo.providers.runtimes.chat_code import Scope
from alveo.security.secrets import validate_task_text

_LIMIT = 32


class Availability(ConfigModel):
    mode: Literal["guided", "balanced"] = "guided"
    focus: Focus | None = None
    coordinator: HostId
    threads: list[Thread] = Field(min_length=1, max_length=_LIMIT)
    assigned: dict[str, StableId] = Field(default_factory=dict, max_length=_LIMIT)
    code: dict[str, Scope] | None = Field(default=None, min_length=1, max_length=3)


def _cyclic(task: str, edges: dict[str, set[str]]) -> bool:
    # Bounded by the task parser, without Python recursion for long dependency chains.
    seen: set[str] = set()
    todo = list(edges[task])
    while todo:
        node = todo.pop()
        if node == task:
            return True
        if node not in seen and node in edges:
            seen.add(node)
            todo.extend(edges[node] - seen)
    return False


def wave_limit(board: Board, capacity: int) -> int:
    """Size the advisory wave by registered seats and the available roster."""
    return max(1, min(capacity, len(board.members) or capacity))


def forecast(text: str, occupied: set[str], limit: int) -> dict[str, Any]:
    """Simulate acceptance in memory only. Do not remove pending work or skip barriers."""
    groups, accepted = dependency_groups(text)
    tasks = {name: row for group in groups for name, row in group.items()}
    restricted: set[str] = set()
    for name, row in tasks.items():
        try:
            validate_task_text(row.summary)
        except ValueError:
            restricted.add(name)
        if len(row.summary.encode()) > CHAT_REQUEST_LIMIT:
            restricted.add(name)
    manual = {name for name, row in tasks.items() if name not in restricted and manual_gate(row)}
    edges = {
        name: references(row) - accepted if name not in restricted else set()
        for name, row in tasks.items()
    }
    unavailable = restricted | manual
    waves: list[list[str]] = []
    blocked: list[dict[str, Any]] = []
    projected: set[str] = set()
    held: set[str] = set()
    stopped: set[str] = set()
    truncated = False
    for group in groups:
        pending = dict(group)
        held = held_scopes(group, frozenset(occupied))
        while pending:
            if len(waves) == _LIMIT:
                truncated = True
                break
            eligible = {}
            for name, task in pending.items():
                if name in held or name in unavailable or not edges[name] <= projected:
                    continue
                eligible[name] = task.summary
                if len(eligible) == _LIMIT:
                    break
            wave = independent(eligible, limit)
            if not wave:
                stopped = set(pending)
                break
            waves.append(list(wave))
            projected.update(wave)
            for name in wave:
                del pending[name]
        if stopped or truncated:
            break

    if stopped:
        for name in tasks:
            if name in projected:
                continue
            if len(blocked) == _LIMIT:
                truncated = True
                break
            waiting = edges[name] - projected
            missing = waiting - tasks.keys()
            if name in occupied:
                reason = "in-progress"
            elif name in restricted:
                reason = "restricted"
            elif name in manual:
                reason = "manual"
            elif name in held:
                reason = "scope"
            elif missing:
                reason = "missing"
                waiting = missing
            elif _cyclic(name, edges):
                reason = "cycle"
            elif name not in stopped or waiting - stopped:
                reason = "order"
            else:
                reason = "dependency"
            blocked.append({"task": name, "reason": reason, "requires": sorted(waiting)[:_LIMIT]})
            truncated |= len(waiting) > _LIMIT
    return {"waves": waves, "blocked": blocked, "truncated": truncated, "advisory": True}


def _balanced(
    log: ChatLog,
    store: Path,
    board: Board,
    feature: str,
    activity: Availability,
    candidates: dict[str, str],
    busy: list[str],
    free: tuple[str, ...],
    slots: int,
) -> dict[str, Any]:
    """Project the normal private preview without disclosing calls or identifiers."""
    from alveo.orchestration.chat_planning import _new_files, check_objective
    from alveo.providers.runtimes.chat_code import snapshot

    if activity.assigned or not candidates:
        raise ValueError("Use a ready feature without overrides for automatic code selection.")
    _check_idle_turns(board, activity.threads)
    first = next(iter(candidates.values()))
    check_objective(first)
    scope = _new_files(first)
    author = "backend" if scope.profile == "unittest" else "frontend"
    reviewer = "quality-reviewer"
    if not {author, reviewer} <= board.members.keys():
        raise ValueError("Connect the developer and a separate reviewer first.")
    availability: dict[str, Any] = {
        "mode": "balanced",
        "busy": busy,
        "idle": list(free),
        "reviewer": reviewer,
        "plan_id": None,
        "slots": 0,
    }
    suggestions = []
    if slots and author in free and reviewer in free:
        command = Assign(
            action="assign",
            mode="balanced",
            coordinator=activity.coordinator,
            threads=activity.threads,
            focus=activity.focus,
            feature=feature,
            code="auto-group",
        )
        result = _coordinate(log, store, command, approval=None, board=board)
        if not isinstance(result, dict) or result["state"] != "preview":
            raise ValueError("Refresh the group preview.")
        claim = Claim.model_validate(result["operation"])
        if (
            not claim.grant
            or claim.grant.reviewer != board.members[reviewer]
            or claim.supersedes
            or not claim.pending
        ):
            raise ValueError("Check prior proposals and the current reviewer.")
        availability.update(plan_id=result["plan_id"], slots=min(slots, len(free) - 1))
        if (
            len(claim.pending) == 2
            and "qa" in free
            and all(job.role != "qa" for job in claim.pending)
        ):
            # Show two distinct plans. Only a fresh full preview can authorize either.
            settings = {"parallel_review": True, "overlap": True}
            pair = command.model_copy(update=settings)
            alternate = _coordinate(log, store, pair, approval=None, board=board)
            if not isinstance(alternate, dict) or alternate.get("state") != "preview":
                raise ValueError("Check the independent review preview.")
            pipeline = Claim.model_validate(alternate["operation"])
            if (
                pipeline.pending != claim.pending
                or not pipeline.grant
                or not pipeline.grant.overlap
            ):
                raise ValueError("The proposed assignment changed. Refresh availability.")
            roles = {ident: role for role, ident in board.members.items()}
            availability["pipeline"] = {
                "plan_id": alternate["plan_id"],
                "settings": settings,
                "reviewers": {
                    task: roles[ident] for task, ident in pipeline.grant.reviewers.items()
                },
            }
        for job in claim.pending:
            if (
                not job.code
                or not job.task
                or job.task not in candidates
                or job.feature != feature
                or job.code.scope.context
                or job.code.scope.editable
                or job.role not in free
                or job.thread != board.members[job.role]
                or job.code.scope.profile != scope.profile
            ):
                raise ValueError("Review the current source scope and employee bindings.")
            # A selected target might have appeared during another employee's preview.
            snapshot(log.project.root, job.code.scope)
            suggestions.append(
                {"role": job.role, "task": job.task, "reason": "balanced code preview"}
            )
        # The same request has already checked all bound threads, the registered
        # roster, and the planned toolchain. Never treat a pin as a live preflight.
        if not busy and not incomplete_roster(board):
            availability["reuse"] = {
                "roles": sorted(board.members),
                "profile": scope.profile,
                "preflight_required": True,
            }
    return {"availability": availability, "suggested_assignments": suggestions}


def recommend(
    log: ChatLog,
    store: Path,
    board: Board,
    feature: str,
    activity: Availability,
    candidates: dict[str, str],
    capacity: int,
) -> dict[str, Any]:
    """Revalidate the requested proposal using normal preview checks, without returning prompts."""
    if activity.coordinator != board.coordinator or board.pending:
        raise ValueError("Resume from the original coordinator and reconcile pending work.")
    _check_snapshots(log, board, activity.threads)
    active = {t.id for t in activity.threads if t.status == "active"}
    busy = sorted(role for role, ident in board.members.items() if ident in active)
    free = tuple(role for role in board.members if role not in busy)
    slots = max(0, min(len(free), capacity - len(busy)))
    if activity.code is not None:
        from alveo.orchestration.scoped_planning import recommend_edits

        return recommend_edits(log, store, board, feature, activity, candidates, busy, capacity)
    if activity.mode == "balanced":
        return _balanced(log, store, board, feature, activity, candidates, busy, free, slots)
    if activity.focus is not None:
        raise ValueError("Only Balanced planning accepts an optional code focus.")
    chosen = activity.assigned
    if (
        len(chosen) > slots
        or not chosen.keys() <= candidates.keys()
        or not set(chosen.values()) <= set(free)
        or len(set(chosen.values())) != len(chosen)
    ):
        raise ValueError("Choose ready tasks and distinct idle roles within available capacity.")
    ordered = {name: summary for name, summary in candidates.items() if name in chosen}
    ordered.update(candidates)
    wave = independent(ordered, slots)
    if not chosen.keys() <= wave.keys():
        raise ValueError("Owner choices must have independent scopes.")
    remaining = {name: brief for name, brief in wave.items() if name not in chosen}
    roles = tuple(role for role in free if role not in chosen.values())
    assigned = {**chosen, **_match(remaining, roles)}
    if assigned:
        _coordinate(
            log,
            store,
            Assign(
                coordinator=activity.coordinator,
                action="assign",
                feature=feature,
                threads=activity.threads,
                assigned=assigned,
            ),
            approval=None,
        )
    suggestions = []
    for task, summary in wave.items():
        role = assigned[task]
        if task in chosen:
            reason = "owner choice"
        elif role in specialties(summary):
            reason = "specialist match"
        else:
            reason = "available fallback"
        suggestions.append({"role": role, "task": task, "reason": reason})
    return {
        "availability": {"busy": busy, "idle": list(free), "slots": slots, "mode": "guided"},
        "suggested_assignments": suggestions,
    }
