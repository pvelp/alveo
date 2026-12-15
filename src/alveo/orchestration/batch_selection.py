"""Read-only selection of one independent wave of registered Spec Kit tasks."""

import hashlib
import re
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from alveo.bootstrap.project import (
    _decode_registration,
    _json_bytes,
    _project_root,
    _read_registration,
    _resolve_root,
    _stored_lock,
    registered_manifest,
)
from alveo.bootstrap.team import preview_packaged_team
from alveo.config.models import DispatchBudget
from alveo.orchestration.advisor import _paths_overlap
from alveo.orchestration.runs import plan_run
from alveo.orchestration.scoped_sdd import _PHASE
from alveo.orchestration.workspace_scope import _path
from alveo.providers.specs.speckit import (
    SpecKitTask,
    _parsed_task_rows,
    _read_task_context,
    _task_line_offsets,
)
from alveo.security.secrets import validate_task_text

_REFERENCE = re.compile(r"\bT[0-9]+\b", re.I)
_DEPENDENCY = re.compile(
    r"\b(?:depends? on|dependenc(?:y|ies)|blocked by|after|requires?|"
    r"после|зависит от|зависят от|по\s+согласованию)\b"
    r"[\s:=`\[(]*",
    re.I,
)
_ITEM = re.compile(r'[`\[(]*T[0-9]+\b["`\])]*\s*', re.I)
_JOIN = re.compile(r"(?:&|\+|and\b|и\b)\s*", re.I)
_RANGE = re.compile(r"(?:[-–—]|\.\.|to\b|through\b|до\b)\s*[`\[(]*T?[0-9]", re.I)
_INCOMPLETE = re.compile(r"[`\[(]*(?:$|T(?:[0-9]|\b))", re.I)
_MANUAL = re.compile(
    r'\bT[0-9]+\b["`\])]*\s*(?:,|&|\+|and\b|и\b)\s*'
    r"(?:(?:the|owner(?:['’]s)?|client|user|manual|explicit|separate|получения|ручного)\s+){0,4}"
    r"(?:approval|acceptance|(?:owner|client|user|contract)\s+review|sign[- ]?off|confirmation"
    r"|permission|consent|согласован\w*|утвержден\w*|одобрен\w*|при[её]мк\w*|подтвержден\w*"
    r"|разрешен\w*)\b",
    re.I,
)


@dataclass(frozen=True, slots=True)
class Selection:
    task_id: str
    role: str
    summary: str
    digest: str


@dataclass(frozen=True, slots=True)
class _Policy:
    roles: tuple[str, ...]
    parallel: int
    budget: DispatchBudget | None
    registration: str


def _policy(root: Path, *, for_request: bool = False, chat_store: Path | None = None) -> _Policy:
    # Read the adoption lock and manifest from the same managed file version.
    with _project_root(_resolve_root(root)) as fd:
        raw, _ = _read_registration(fd)
    if raw is None:
        raise ValueError("Select a registered project.")
    manifest, provider, _ = _decode_registration(raw)
    if for_request and (provider != "none" or manifest.project.kind != "software"):
        raise ValueError("Select a registered software project without SDD.")
    if not for_request and provider != "spec-kit":
        raise ValueError("Task batches require a registered Spec Kit project.")
    lock = _stored_lock(raw)
    preview = preview_packaged_team(manifest)
    chat_roles = None
    if preview is None and chat_store is not None:
        from alveo.orchestration.chat_team import binding, with_starter

        plan = binding(root, chat_store, None)
        if plan["registration"] != hashlib.sha256(raw).hexdigest():
            raise ValueError("Check the selected team registration.")
        preview = preview_packaged_team(with_starter(manifest))
        assert preview is not None
        chat_roles = tuple(plan["roles"])
    elif (
        preview is None
        or lock is None
        or lock.packaged_team_sha256 != hashlib.sha256(_json_bytes(preview)).hexdigest()
    ):
        raise ValueError("Register the current packaged team before assigning roles.")
    members, limits = preview["members"], preview["template_limits"]
    if not isinstance(members, list) or not isinstance(limits, dict):
        raise ValueError("The registered team is unavailable.")
    roles = chat_roles or tuple(member["role"]["id"] for member in members)
    if len(set(roles)) != len(roles):
        raise ValueError("The registered team has ambiguous role IDs.")
    settings = manifest.team
    parallel = min(
        limits["max_parallel_agents"],
        limits["max_total_agents"],
        settings.max_parallel_agents or len(members),
        settings.max_total_agents or len(members),
        1 if settings.mode == "solo" else len(roles) + int(chat_roles is not None),
    )
    return _Policy(roles, parallel, manifest.dispatch_budget, hashlib.sha256(raw).hexdigest())


def team(root: Path) -> tuple[tuple[str, ...], int]:
    policy = _policy(root)
    return policy.roles, policy.parallel


def max_steps(root: Path) -> int | None:
    budget = registered_manifest(root)[0].dispatch_budget
    return budget.max_steps if budget is not None else None


def _check_budget(budget: DispatchBudget | None, count: int) -> None:
    if budget is None:
        return
    if any(v is not None for v in (budget.max_tokens, budget.max_cost_micros, budget.max_time_ms)):
        raise ValueError("Desktop cannot enforce the project's token, cost or time budget.")
    if budget.max_steps is not None and count > budget.max_steps:
        raise ValueError("Initial dispatches exceed the project step budget.")


def dependency_groups(text: str) -> tuple[list[dict[str, SpecKitTask]], set[str]]:
    """Preserve serial and phase barriers between open Spec Kit rows."""
    rows = tuple(_parsed_task_rows(text))
    if len(rows) > 4096 or any(not task.summary for task, _ in rows):
        raise ValueError("The canonical task list cannot be resolved.")
    phases = [
        pos for pos, line in _task_line_offsets(text, include_headings=True) if _PHASE.match(line)
    ]
    groups: list[dict[str, SpecKitTask]] = []
    accepted = {task.id for task, _ in rows if task.completed}
    last_parallel_phase = None
    for task, offset in rows:
        if task.completed:
            continue
        phase = bisect_right(phases, offset)
        if not task.parallel or phase != last_parallel_phase:
            groups.append({})
        groups[-1][task.id] = task
        last_parallel_phase = phase if task.parallel else None
    return groups, accepted


def references(task: SpecKitTask) -> set[str]:
    return {ref.upper() for ref in _REFERENCE.findall(task.summary)}


def manual_gate(task: SpecKitTask) -> bool:
    """An unexplained prerequisite needs human review regardless of task references."""
    text = task.summary
    if _MANUAL.search(text):
        return True
    for marker in _DEPENDENCY.finditer(text):
        item = _ITEM.match(text, marker.end())
        if not item:
            return True
        while item:
            pos = item.end()
            if _RANGE.match(text, pos):
                return True
            comma = text.startswith(",", pos)
            if comma:
                pos += 1
                while pos < len(text) and text[pos].isspace():
                    pos += 1
            join = _JOIN.match(text, pos)
            if not comma and not join:
                break
            item = _ITEM.match(text, join.end() if join else pos)
            # A comma may introduce the actual instruction. An explicit
            # conjunction or a partial ID requires another complete ID.
            if not item and (join or _INCOMPLETE.match(text, pos)):
                return True
    return False


def held_scopes(tasks: dict[str, SpecKitTask], occupied: frozenset[str]) -> set[str]:
    """A pending review cannot confer permission to enter the same file scope."""
    held = occupied.intersection(tasks)
    if not held:
        return set()
    try:
        scopes = {path for name in held for path in _paths(tasks[name].summary)}
    except ValueError:
        return set(tasks)
    unavailable = set(held)
    for name in tasks.keys() - held:
        try:
            if any(_paths_overlap(a, b) for a in _paths(tasks[name].summary) for b in scopes):
                unavailable.add(name)
        except ValueError:
            unavailable.add(name)
    return unavailable


def _ready(text: str, *, occupied: frozenset[str] = frozenset()) -> dict[str, SpecKitTask]:
    """Only the first pending serial row or the leading parallel group can run."""
    groups, accepted = dependency_groups(text)
    if not groups:
        return {}
    held = held_scopes(groups[0], occupied)
    return {
        name: task
        for name, task in groups[0].items()
        if name not in held and not manual_gate(task) and references(task) <= accepted
    }


def _paths(summary: str) -> set[str]:
    """Treat every visible relative path as potentially written. Never open it."""
    paths = set()
    for word in re.split(r"""[\s`'":,;()\[\]]+""", summary):
        token = word.removesuffix(".")
        if "/" not in token and "." not in token and "\\" not in token:
            continue
        name = token.removesuffix("/")
        if not re.fullmatch(r"[\w./-]+", name):
            raise ValueError("Use literal relative paths for parallel tasks.")
        path = _path(name)
        if not token.endswith("/") and not re.fullmatch(r"\.[a-zA-Z][\w-]*", path.suffix):
            raise ValueError("Specify a filename with an extension or a directory ending in '/'.")
        paths.add(path.as_posix())
    if not paths or len(paths) > 32:
        raise ValueError("Parallel tasks require explicit bounded file scopes.")
    return paths


def select(
    root: Path,
    feature: str,
    store: Path,
    assignments: dict[str, str],
    *,
    chat: bool = False,
    occupied: frozenset[str] = frozenset(),
) -> list[Selection]:
    """Check assignments against one snapshot and pin each task for individual rechecks."""
    if not assignments:
        raise ValueError("Select at least one task.")
    policy = _policy(root, chat_store=store if chat else None)
    if not set(assignments.values()) <= set(policy.roles):
        raise ValueError("Use roles from the project's registered team.")
    _check_budget(policy.budget, len(assignments))
    context, text = _read_task_context(root, feature)
    if context.feature != feature:
        raise ValueError("Use the canonical project-relative feature directory.")
    ready = _ready(text, occupied=occupied)
    if not assignments.keys() <= ready.keys():
        raise ValueError("Select open tasks with accepted dependencies from the first ready wave.")
    selected = []
    claimed: set[str] = set()
    snapshot = None
    for task_id, role in assignments.items():
        task = ready[task_id]
        validate_task_text(task.summary)
        if len(assignments) > 1:
            paths = _paths(task.summary)
            if any(_paths_overlap(a, b) for a in paths for b in claimed):
                raise ValueError("The selected parallel task scopes overlap.")
            claimed.update(paths)
        plan = plan_run(root, feature, task_id, store)
        current = plan.project, plan.feature_binding, plan.journal
        if (
            plan.project.registration_digest != policy.registration
            or plan.artifacts != context.artifacts
            or (snapshot is not None and current != snapshot)
        ):
            raise ValueError("Canonical inputs changed during batch selection.")
        snapshot = current
        selected.append(Selection(task_id, role, task.summary, plan.digest))
    return selected
