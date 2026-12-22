"""Advisory tasks, file names and staff from a single Spec Kit snapshot."""

import os
import re
import stat
from pathlib import Path, PurePosixPath
from typing import Any
from unicodedata import normalize

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import registered_manifest
from alveo.bootstrap.team import SOFTWARE_STARTER, _packaged_team
from alveo.orchestration.batch_selection import _paths, _policy, _ready
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_planning import _new_files, _path_text, check_objective
from alveo.orchestration.chat_protocol import Board
from alveo.orchestration.chat_routing import _match, independent, specialties
from alveo.orchestration.coordinator_waves import Availability, forecast, recommend, wave_limit
from alveo.orchestration.office_requests import queue
from alveo.providers.runtimes.code_contract import _SENSITIVE, _distinct, _scope, _screen
from alveo.providers.specs.speckit import _parsed_tasks, _read_task_context
from alveo.registry.catalog import load_builtin_catalog
from alveo.security.secrets import validate_task_text


def _references(summary: str) -> list[str]:
    """Report untrusted names independently of any permission to inspect or execute."""
    try:
        cleaned = _path_text(summary)
        if re.search(r"/(?:[\s`]|$)", cleaned):
            return []
        names = tuple(sorted(_paths(cleaned)))
        _distinct(names)
        for name in names:
            _screen(name)
            if _SENSITIVE.search(name.replace("/", "-").replace(".", "-")):
                return []
        return list(names)
    except ValueError:
        return []


def _files(root: Path, task: str, summary: str) -> dict[str, Any] | None:
    """Classify explicit names without opening source files or following links."""
    try:
        if re.search(r"/(?:[\s`]|$)", summary):
            return None
        names = sorted(_paths(_path_text(summary)))
        profile = "unittest" if all(n.endswith(".py") for n in names) else "web"
        _scope(tuple(names), profile=profile)
        context, create = [], []
        with _directory(None, root.parts[1:]) as fd:
            for name in names:
                path = PurePosixPath(name)
                try:
                    with _directory(fd, path.parent.parts) as parent:
                        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    create.append(name)
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    return None
                context.append(name)
    except (OSError, ValueError):
        return None
    try:
        scope = _new_files(summary)
    except ValueError:
        scope = None
    return {
        "task": task,
        "profile": profile,
        "context": context,
        "create": create,
        "mode": "auto" if scope and not context else "explicit",
        "suite": bool(scope),
    }


def _code_checkpoint(
    root: Path,
    text: str,
    sequence: dict[str, Any],
    ready: dict[str, str],
    board: Board,
) -> dict[str, Any]:
    """Describe code prerequisites. Never stat paths from a future assignment."""
    summaries = {row.id: row.summary for row in _parsed_tasks(text) if not row.completed}
    count = 0
    writes: set[PurePosixPath] = set()
    directories: set[PurePosixPath] = set()

    def stop(task: str, reason: str) -> dict[str, Any]:
        return {"conditional_tasks": count, "code_checkpoint": {"task": task, "reason": reason}}

    for wave in sequence["waves"]:
        for task in wave:
            if count >= 32:
                return stop(task, "limit")
            summary = summaries[task]
            try:
                check_objective(summary)
            except ValueError:
                return stop(task, "astro")
            if task in ready:
                info = _files(root, task, summary)
                if info is None:
                    return stop(task, "explicit-scope")
                if info["context"]:
                    return stop(task, "existing-file")
                if not info["suite"]:
                    return stop(task, "test-scope")
            try:
                # A file projected for creation cannot be implicitly recreated later.
                for path in _paths(_path_text(summary)):
                    key = PurePosixPath(normalize("NFC", path.casefold()))
                    if (
                        key in writes
                        or key in directories
                        or any(parent in writes for parent in key.parents)
                    ):
                        return stop(task, "prior-target")
                    writes.add(key)
                    directories.update(key.parents)
                scope = _new_files(summary)
                check_objective(summary, scope)
            except ValueError:
                return stop(task, "explicit-scope")
            author = "backend" if scope.profile == "unittest" else "frontend"
            if author not in board.members or "quality-reviewer" not in board.members:
                return stop(task, "staffing")
            count += 1
    return {"conditional_tasks": count, "code_checkpoint": None}


def plan(
    log: ChatLog,
    store: Path,
    board: Board,
    feature: str | None,
    blockers: list[str],
    occupied: set[str],
    *,
    office: bool = False,
    availability: Availability | None = None,
) -> dict[str, Any]:
    root = log.project.root
    ready = {}
    stalled = False
    open_tasks: set[str] = set()
    if feature is not None:
        if log.project.provider != "spec-kit":
            raise ValueError("Only select a feature for a registered Spec Kit project.")
        context, text = _read_task_context(root, feature)
        if context.feature != feature:
            raise ValueError("Use the canonical project-relative feature directory.")
        if context.missing_artifacts:
            blockers.append("Restore the canonical feature plan before assignment.")
        ready = _ready(text)
        open_tasks = {task.id for task in _parsed_tasks(text) if not task.completed}
        stalled = bool(open_tasks) and not ready
        occupied = occupied.intersection(open_tasks)
        if occupied:
            ready = _ready(text, occupied=frozenset(occupied))
    files = None
    code_limit = None
    references: list[str] = []
    missing: dict[str, str] = {}
    busy = {job.role for job in board.pending.values()}
    candidates = {}
    for index, row in enumerate(ready.values()):
        if index >= 32:
            break
        try:
            validate_task_text(row.summary)
        except ValueError:
            blockers.append(f"Check unsafe or ambiguous task text for {row.id}.")
            continue
        candidates[row.id] = row.summary
        if index == 0:
            try:
                check_objective(row.summary)
            except ValueError as exc:
                code_limit = f"{row.id} · {exc}"
            else:
                files = _files(root, row.id, row.summary)
            if files is None:
                references = _references(row.summary)
            if files and occupied:
                files["mode"] = "explicit"
    roles = []
    capacity = 0
    try:
        policy = _policy(root, for_request=log.project.provider == "none", chat_store=store)
        manifest, _, digest = registered_manifest(root)
        template = _packaged_team(
            load_builtin_catalog(), manifest.team.template or SOFTWARE_STARTER
        )
        if (
            template is None
            or digest != policy.registration
            or digest != log.project.registration_digest
            or not board.members.keys() <= set(policy.roles)
            or policy.parallel <= 1
            or (policy.budget and policy.budget.model_dump(exclude_none=True))
        ):
            raise ValueError
        maximum = template.max_total_agents
        slots = min(maximum, manifest.team.max_total_agents or maximum) - 1 - len(board.members)
        capacity = policy.parallel - 1
        # Size additions for this wave only. Match current employees before
        # proposing a new specialist, keeping the code reviewer independent.
        eligible = independent(candidates, 32)
        remaining = capacity
        used = set(busy)
        if files and files["suite"] and files["task"] in eligible:
            # Plan only the author and reviewer needed for the initial code
            # assignment. Other work can wait or use an already bound peer.
            # A test filename on a sibling is not a request for a QA hire.
            eligible.clear()
            author = "backend" if files["profile"] == "unittest" else "frontend"
            for role in (author, "quality-reviewer"):
                if role not in board.members and role not in busy:
                    missing[role] = files["task"]
                used.add(role)
        current = tuple(role for role in board.members if role not in used)
        covered = _match(eligible, current, specialists_only=True)
        used.update(covered.values())
        for task, summary in eligible.items():
            if remaining <= 0:
                break
            if task in covered:
                remaining -= 1
                continue
            options = [r for r in specialties(summary) if r != "lead" and r not in used]
            if options:
                role = next((r for r in options if r in policy.roles), options[0])
                missing[role] = task
                used.add(role)
                if role in policy.roles:
                    remaining -= 1
        if not board.pending and not blockers:
            roles = [role for role in missing if role in policy.roles][: max(0, slots)]
    except ValueError:
        blockers.append("Check the registered team, private binding and project limits.")
    suggestions = []
    if not board.pending and not blockers and board.members:
        if files and files["suite"]:
            author = "backend" if files["profile"] == "unittest" else "frontend"
            if author in board.members and "quality-reviewer" in board.members:
                suggestions.append(
                    {"role": author, "task": files["task"], "reason": "code and test profile"}
                )
        else:
            wave = independent(candidates, min(capacity, len(board.members)))
            for task, role in _match(wave, tuple(board.members)).items():
                reason = (
                    "specialist match" if role in specialties(wave[task]) else "roster fallback"
                )
                suggestions.append({"role": role, "task": task, "reason": reason})
    result: dict[str, Any] = {
        "suggested_assignments": suggestions,
        "feature": feature,
        "open": len(open_tasks) if feature else None,
        "in_progress": sorted(occupied),
        "ready": list(ready)[:32],
        "files": files,
        "code_limit": code_limit,
        "references": references,
        "staffing": {"missing": missing, "roles": roles, "parallel_limit": capacity},
    }
    if feature is not None:
        result["sequence"] = forecast(text, occupied, wave_limit(board, capacity))
        if stalled:
            holds = result["sequence"]["blocked"]
            if holds:
                first = holds[0]
                blockers.append(f"{first['task']} · {first['reason']}")
            else:
                blockers.append("Check dependencies in the first open wave.")
        if context.missing_artifacts and open_tasks:
            result["milestone"] = {
                "conditional_tasks": 0,
                "code_checkpoint": {
                    "task": next(iter(ready), min(open_tasks)),
                    "reason": "missing-artifacts",
                },
            }
        else:
            result["milestone"] = _code_checkpoint(
                root, text, result["sequence"], candidates, board
            )
    if availability is not None:
        if feature is None or blockers:
            raise ValueError("Select an unblocked feature to review availability.")
        if availability.mode == "balanced" and occupied:
            raise ValueError("Reconcile existing work before requesting a fresh code group.")
        result.update(recommend(log, store, board, feature, availability, candidates, capacity))
        if availability.code is not None:
            # Explicit existing scopes require a connected team. Never ask
            # to add people inferred from filenames on other ready tasks.
            result["staffing"] = {"missing": {}, "roles": [], "parallel_limit": capacity}
        if _read_task_context(root, feature) != (context, text):
            raise ValueError("The feature changed. Refresh availability.")
    if office:
        if feature is None:
            raise ValueError("Select the original Spec Kit feature for office planning.")
        result["queue"] = (
            queue(log, store, context, candidates, suggestions)
            if not board.pending and not blockers and board.members
            else []
        )
    return result
