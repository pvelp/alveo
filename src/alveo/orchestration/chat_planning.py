"""Plan one new module and its tests from the first ready Spec Kit row."""

import re
from pathlib import Path, PurePosixPath

from alveo.orchestration.batch_selection import _paths
from alveo.orchestration.chat_routing import _wave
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
    if _ASTRO.search(_DEFERRED.sub("", summary)):
        raise ValueError(
            "The offline code profiles cannot build Astro or load its collections. "
            "Plan a standalone module with tests and a separate Astro integration task."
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


def plan_new_files(root: Path, feature: str, free: tuple[str, ...]) -> tuple[str, str, str, Scope]:
    """Resolve untrusted names only. The existing snapshot checks absence without reading."""
    wave = _wave(root, feature, 1, frozenset())
    if not wave:
        raise ValueError("No ready Spec Kit task. Check the current dependencies.")
    task, summary = next(iter(wave.items()))
    check_objective(summary)
    scope = _new_files(summary)
    role = "backend" if scope.profile == "unittest" else "frontend"
    if role not in free:
        raise ValueError(f"Wait for an idle {role} or choose an explicit author and code scope.")
    return task, summary, role, scope
