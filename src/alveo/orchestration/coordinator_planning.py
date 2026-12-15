"""Advisory tasks, file names and staff from a single Spec Kit snapshot."""

import os
import re
import stat
from pathlib import Path, PurePosixPath
from typing import Any

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import registered_manifest
from alveo.bootstrap.team import SOFTWARE_STARTER, _packaged_team
from alveo.orchestration.batch_selection import _paths, _policy, _ready
from alveo.orchestration.chat_events import ChatLog
from alveo.orchestration.chat_planning import _new_files, _path_text, check_objective
from alveo.orchestration.chat_protocol import Board
from alveo.orchestration.chat_routing import _HINTS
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
        check_objective(summary)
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


def plan(
    log: ChatLog,
    store: Path,
    board: Board,
    feature: str | None,
    blockers: list[str],
    occupied: set[str],
) -> dict[str, Any]:
    root = log.project.root
    ready = {}
    open_tasks: set[str] = set()
    if feature is not None:
        if log.project.provider != "spec-kit":
            raise ValueError("Only select a feature for a registered Spec Kit project.")
        context, text = _read_task_context(root, feature)
        if context.feature != feature:
            raise ValueError("Use the canonical project-relative feature directory.")
        ready = _ready(text)
        open_tasks = {task.id for task in _parsed_tasks(text) if not task.completed}
        if open_tasks and not ready:
            blockers.append("Check dependencies in the first open wave.")
        occupied = occupied.intersection(open_tasks)
        ready = {k: v for k, v in ready.items() if k not in occupied}
    files = None
    references: list[str] = []
    missing: dict[str, str] = {}
    busy = {job.role for job in board.pending.values()}
    for index, row in enumerate(ready.values()):
        if index >= 32:
            break
        try:
            validate_task_text(row.summary)
        except ValueError:
            blockers.append(f"Check unsafe or ambiguous task text for {row.id}.")
            continue
        if index == 0:
            files = _files(root, row.id, row.summary)
            if files is None:
                references = _references(row.summary)
            if files and occupied:
                files["mode"] = "explicit"
        if index == 0 and files and files["suite"]:
            author = "backend" if files["profile"] == "unittest" else "frontend"
            needs = [author, "quality-reviewer"]
        else:
            words = set(re.findall(r"[^\W_]+", row.summary.casefold()))
            needs = [role for role, hints in _HINTS.items() if words & hints][:1]
        for role in needs:
            if role != "lead" and role not in board.members and role not in busy:
                missing.setdefault(role, row.id)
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
        if not board.pending and not blockers:
            roles = [role for role in missing if role in policy.roles][: max(0, slots)]
    except ValueError:
        blockers.append("Check the registered team, private binding and project limits.")
    return {
        "feature": feature,
        "open": len(open_tasks) if feature else None,
        "in_progress": sorted(occupied),
        "ready": list(ready)[:32],
        "files": files,
        "references": references,
        "staffing": {"missing": missing, "roles": roles, "parallel_limit": capacity},
    }
