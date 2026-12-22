"""Plan new modules and tests from the first ready Spec Kit wave."""

import re
from pathlib import Path, PurePosixPath

from alveo.orchestration.batch_selection import _paths
from alveo.orchestration.chat_routing import _match, _wave
from alveo.providers.runtimes.chat_code import Scope
from alveo.providers.runtimes.code_contract import _EXTENSIONS

_ASTRO = re.compile(
    r"(?i)(?:\b(?:src/)?content\.config\.[cm]?[jt]s\b|\.astro\b|"
    r"\bastro(?:\.config\.|:content\b|/loaders\b|\s+(?:(?:production|static)\s+)?"
    r"(?:build|check|sync|(?:content\s+)?collections?)\b)|"
    r"\b(?:сборк[а-я]+|коллекци[а-я]+|build|configure)\s+astro\b)"
)
# Treat only an explicit deferral of that specific step as a note.
_DEFERRED = re.compile(
    r"(?i)\b(?:astro (?:production |static )?build (?:is |will be )?(?:tested|checked) separately|"
    r"сборка astro проверя(?:ется|ются) отдельно)\b"
)
_COMPARISON = re.compile(r"(?<![\w./])\w+(?:\.\w+)+(?=\s*(?:===?|!==?)\s*(?:true|false|null)\b)")
_SOURCE = re.compile(r"(?<![\w./-])(?:[\w-]+/)*[\w.-]+\.(?:[cm]?[jt]sx?|css|html|py)\b")
_RUNTIME = re.compile(r"""(?i)(?<![\w./`"'-])(?:node|next|vue|react)\.js(?![\w/`"'-]|\.\w)""")


def _path_text(summary: str) -> str:
    return _RUNTIME.sub("", _COMPARISON.sub("", summary))


def check_objective(summary: str, scope: Scope | None = None) -> None:
    if scope and scope.profile == "astro":
        if re.search(r"(?i)\bastro(?:\s+(?:check|sync|dev|preview)\b|\.config\.)", summary):
            raise ValueError("Only static Astro collection builds are supported.")
        names = set(_SOURCE.findall(_path_text(summary)))
        names.update(re.findall(r"(?<![\w./-])(?:[\w-]+/)*[\w.-]+\.(?:astro|md)\b", summary))
        if names - set(scope.targets) - set(scope.context):
            raise ValueError("Check all named Astro files against the selected scope.")
        return
    if _ASTRO.search(_DEFERRED.sub("", summary)):
        raise ValueError(
            "Select one explicit Balanced Astro scope for collection checks. "
            "For a static snapshot, review alveo team astro --collections separately."
        )
    if scope and scope.profile == "web":
        selected = set(scope.targets) | set(scope.context)
        if set(_SOURCE.findall(_path_text(summary))) - selected:
            raise ValueError(
                "The task names source files outside the web scope. "
                "Split the objective or review explicit targets and read-only context."
            )


def _new_files(summary: str) -> Scope:
    try:
        # A dotted property in a description is not a request to create a file.
        names = sorted(_paths(_path_text(summary)))
        if len(names) < 2:
            raise ValueError
        if all(name.endswith(".py") for name in names):
            tests = [name for name in names if re.fullmatch(r"(?:tests/)?test\w*\.py", name)]
            if tests and len(tests) < len(names):
                return Scope(profile="unittest", create=names)
        if all(PurePosixPath(name).suffix in _EXTENSIONS["web"] for name in names):
            tests = [name for name in names if re.search(r"\.test\.[cm]?[jt]s$", name)]
            if tests and len(tests) < len(names):
                return Scope(profile="web", create=names)
    except ValueError:
        pass
    raise ValueError(
        "Name new Python files with test_*.py or standalone web files with "
        "*.test.ts or *.test.js in one ready task. Otherwise select explicit code scopes."
    )


def plan_new_files(
    root: Path,
    feature: str,
    free: tuple[str, ...],
    limit: int,
    *,
    profiles: dict[str, dict[str, int]] | None = None,
) -> tuple[dict[str, str], dict[str, str], dict[str, Scope]]:
    """Only add same-profile peers with a matching idle author in this wave."""
    capacity = min(limit, len(free))
    # Filter a bounded set before counting authors. Never cross a wave barrier.
    wave = _wave(root, feature, 32 if capacity > 1 else capacity, frozenset())
    if not wave:
        raise ValueError("No ready Spec Kit task or free employee. Check current dependencies.")
    tasks = iter(wave.items())
    task, summary = next(tasks)
    check_objective(summary)
    scope = _new_files(summary)
    role = "backend" if scope.profile == "unittest" else "frontend"
    if profiles is not None:
        demonstrated = profiles.get(scope.profile, {})
        if role not in demonstrated:
            raise ValueError("No verified author for this test profile. Review a new assignment.")
        free = tuple(r for r in free if r in demonstrated)
    if role not in free:
        raise ValueError(f"Wait for an idle {role} or choose an explicit author and code scope.")
    briefs = {task: summary}
    assigned = {task: role}
    scopes = {task: scope}
    available = tuple(r for r in free if r not in (role, "quality-reviewer"))
    objectives: dict[str, str] = {}
    for peer, text in tasks:
        if len(assigned) >= capacity:
            break
        # Files such as tests/site.test.ts do not by themselves request QA.
        proposal = {**objectives, peer: _SOURCE.sub(" ", text)}
        matches = _match(proposal, available, specialists_only=True)
        if matches.keys() != proposal.keys():
            continue
        try:
            check_objective(text)
            other = _new_files(text)
        except ValueError:
            continue
        if other.profile == scope.profile:
            briefs[peer] = text
            # Reassign only during preview, preserving earlier ready tasks.
            objectives = proposal
            assigned.update(matches)
            scopes[peer] = other
    return briefs, assigned, scopes
