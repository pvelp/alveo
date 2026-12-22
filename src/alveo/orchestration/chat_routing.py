"""Read-only selection of current parent tasks for persistent project chats."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from alveo.bootstrap.discovery import _directory, _read
from alveo.context.request import CHAT_REQUEST_LIMIT
from alveo.orchestration.advisor import _paths_overlap
from alveo.orchestration.batch_selection import _paths, _policy, _ready, select
from alveo.orchestration.runs import plan_request_run
from alveo.providers.specs.speckit import _read_task_context
from alveo.security.secrets import validate_task_text

# Advisory only. Match the deliverable (e.g. API documentation or tests)
# before its subject. The caller supplies the eligible registered roles.
_HINTS = {
    "technical-writer": {"docs", "document", "documentation", "readme", "документация"},
    "appsec": {"appsec", "security", "threat", "безопасность"},
    "quality-reviewer": {"review", "reviewer", "ревью"},
    "qa": {
        "qa",
        "test",
        "tests",
        "testing",
        "verification",
        "тесты",
        "тестирование",
        "тест",
        "тестов",
        "тестирования",
    },
    "lead": {"lead", "coordinate", "координация"},
    "devops": {"devops", "ci", "deploy", "deployment", "pipeline", "docker", "деплой"},
    "analyst": {"analyst", "requirements", "требования"},
    "architect": {"architect", "architecture", "adr", "архитектура", "архитектуру", "архитектуры"},
    "frontend": {
        "frontend",
        "ui",
        "web",
        "website",
        "view",
        "css",
        "html",
        "tsx",
        "сайт",
        "интерфейс",
        "вёрстка",
        "верстка",
    },
    "backend": {
        "backend",
        "api",
        "endpoint",
        "database",
        "service",
        "server",
        "сервер",
        "бэкенд",
        "бэкенда",
    },
}


@dataclass(frozen=True, slots=True)
class Assignment:
    role: str
    task: str
    brief: str
    digest: str


def specialties(brief: str) -> list[str]:
    words = set(re.findall(r"[^\W_]+", brief.casefold()))
    return [role for role, hints in _HINTS.items() if words & hints]


def _match(
    briefs: dict[str, str], roles: tuple[str, ...], *, specialists_only: bool = False
) -> dict[str, str]:
    """Maximize specialist matches before assigning unclassified work by roster order."""
    options = {task: [r for r in specialties(text) if r in roles] for task, text in briefs.items()}
    owners: dict[str, str] = {}

    def place(task: str, seen: set[str]) -> bool:
        # Prefer an idle match over displacing an earlier assignment.
        for role in sorted(options[task], key=owners.__contains__):
            if role in seen:
                continue
            seen.add(role)
            if role not in owners or place(owners[role], seen):
                owners[role] = task
                return True
        return False

    for task in sorted(briefs, key=lambda key: len(options[key])):
        place(task, set())
    preferred = {task: role for role, task in owners.items()}
    if specialists_only:
        return {task: preferred[task] for task in briefs if task in preferred}
    fallback = iter(role for role in roles if role not in owners)
    return {task: preferred[task] if task in preferred else next(fallback) for task in briefs}


def _wave(root: Path, feature: str, limit: int, skip: frozenset[str]) -> dict[str, str]:
    context, text = _read_task_context(root, feature)
    if context.feature != feature:
        raise ValueError("Use the canonical project-relative feature directory.")
    return independent(
        {k: row.summary for k, row in _ready(text, occupied=skip).items()}, limit, skip
    )


def independent(
    candidates: dict[str, str], limit: int, skip: frozenset[str] = frozenset()
) -> dict[str, str]:
    briefs: dict[str, str] = {}
    claimed: set[str] = set()
    for task, summary in candidates.items():
        if len(briefs) >= limit:
            break
        if task in skip:
            continue
        try:
            paths = _paths(summary)
        except ValueError:
            # An unclear scope can only go out on its own.
            if not briefs:
                return {task: summary}
            continue
        if any(_paths_overlap(a, b) for a in paths for b in claimed):
            continue
        briefs[task] = summary
        claimed.update(paths)
    return briefs


def _markdown(
    root: Path, store: Path, request: str, roles: tuple[str, ...], role: str | None
) -> Assignment:
    policy = _policy(root, for_request=True, chat_store=store)
    if not set(roles).issubset(policy.roles):
        raise ValueError("Select recipients from the registered team.")
    plan = plan_request_run(root, request, store)
    if plan.project.registration_digest != policy.registration:
        raise ValueError("Project registration changed during routing.")
    # The plan carries only the hash. Reopen without following links and
    # disclose only the exact bytes that were bound to that plan.
    try:
        with _directory(None, plan.project.root.parts[1:]) as fd:
            raw = _read(fd, PurePosixPath(plan.source.path), CHAT_REQUEST_LIMIT)
    except (OSError, ValueError):
        raise ValueError(
            f"Select a readable Markdown file of at most {CHAT_REQUEST_LIMIT} bytes."
        ) from None
    if hashlib.sha256(raw).hexdigest() != plan.source.sha256:
        raise ValueError("Request changed during routing.")
    brief = raw.decode("utf-8-sig")
    validate_task_text(brief)
    recipient = role or _match({request: brief}, roles)[request]
    return Assignment(recipient, request, brief, plan.digest)


def route(
    root: Path,
    store: Path,
    *,
    feature: str | None,
    request: str | None,
    roles: tuple[str, ...],
    assigned: dict[str, str],
    limit: int,
    skip: frozenset[str] = frozenset(),
    grouped: bool = False,
) -> list[Assignment]:
    """Propose one wave from eligible roles and capacity supplied by the coordinator."""
    if (feature is None) == (request is None):
        raise ValueError("Choose one Spec Kit feature or one local Markdown request.")
    recipients = set(assigned.values())
    if (
        (not grouped and len(recipients) != len(assigned))
        or (grouped and (not feature or not 2 <= len(assigned) <= 3 or len(recipients) != 1))
        or not recipients.issubset(roles)
        or len(assigned) > limit
        or assigned.keys() & skip
    ):
        raise ValueError("Use available tasks and distinct eligible roles within capacity.")
    if request is not None:
        if PurePosixPath(request).suffix.lower() != ".md" or (assigned and request not in assigned):
            raise ValueError("Select only the named Markdown request.")
        validate_task_text(request)
        if request in skip or not roles or not limit:
            return []
        return [_markdown(root, store, request, roles, assigned.get(request))]
    assert feature is not None
    briefs = {} if assigned else _wave(root, feature, min(limit, len(set(roles))), skip)
    choices = assigned or _match(briefs, roles)
    if not choices:
        return []
    selected = select(root, feature, store, choices, chat=True, occupied=skip)
    if any(len(row.summary.encode()) > CHAT_REQUEST_LIMIT for row in selected):
        raise ValueError(f"Shorten task text to {CHAT_REQUEST_LIMIT} UTF-8 bytes.")
    if not assigned and any(row.summary != briefs[row.task_id] for row in selected):
        raise ValueError("Task text changed during routing.")
    return [Assignment(row.role, row.task_id, row.summary, row.digest) for row in selected]


def recheck(
    root: Path, store: Path, *, feature: str | None, task: str, role: str, digest: str
) -> bool:
    """Rebuild the individual pin even if other assignments have finished."""
    try:
        rows = route(
            root,
            store,
            feature=feature,
            request=task if feature is None else None,
            roles=(role,),
            assigned={task: role},
            limit=1,
        )
    except (OSError, ValueError):
        return False
    return rows[0].digest == digest
