"""Read-only selection of one independent wave of registered Spec Kit tasks."""

import hashlib
import re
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
    r"\b(?:depends? on|dependenc(?:y|ies)|blocked by|after|requires?)\b"
    r"(?![\s:=`\[(]*T[0-9]+\b)",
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


def _ready(text: str) -> dict[str, SpecKitTask]:
    """Only the first pending serial row or the leading parallel group can run."""
    rows = tuple(_parsed_task_rows(text))
    if len(rows) > 4096 or any(not task.summary for task, _ in rows):
        raise ValueError("The canonical task list cannot be resolved.")
    pending = [(task, offset) for task, offset in rows if not task.completed]
    if not pending:
        return {}
    accepted = {task.id for task, _ in rows if task.completed}
    first, start = pending[0]
    boundary = next(
        (
            pos
            for pos, line in _task_line_offsets(text, include_headings=True)
            if pos > start and _PHASE.match(line)
        ),
        len(text),
    )
    ready = {}
    for task, offset in pending:
        if offset >= boundary or (task != first and not (first.parallel and task.parallel)):
            break
        # A reference to a task in this wave cannot satisfy a prerequisite.
        if (
            _DEPENDENCY.search(task.summary)
            or not set(_REFERENCE.findall(task.summary)) <= accepted
        ):
            continue
        ready[task.id] = task
    return ready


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
    root: Path, feature: str, store: Path, assignments: dict[str, str], *, chat: bool = False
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
    ready = _ready(text)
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
