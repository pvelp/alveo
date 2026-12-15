"""Read-only stack hints. A native check is a suggestion, never a runner selection."""

import hashlib
import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from alveo.bootstrap.discovery import _discovery_root, _inventory, _read, _root_path
from alveo.config.loader import _json_mapping, _reject_json_constant

_NATIVE = {
    "go.mod": ("go", "go test ./..."),
    "cargo.toml": ("rust", "cargo test"),
    "pom.xml": ("java", "mvn test"),
    "build.gradle": ("java", "gradle test"),
    "build.gradle.kts": ("java", "gradle test"),
    "composer.json": ("php", "vendor/bin/phpunit"),
    "gemfile": ("ruby", "bundle exec rake test"),
    "deno.json": ("deno", "deno test"),
    "mix.exs": ("elixir", "mix test"),
    "package.swift": ("swift", "swift test"),
    "pubspec.yaml": ("dart", "dart test"),
}
_NODE_LOCKS = {
    "package-lock.json": "npm",
    "npm-shrinkwrap.json": "npm",
    "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "yarn",
    "bun.lock": "bun",
    "bun.lockb": "bun",
}
_PYTHON = {"pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "pytest.ini", "pipfile"}
_LOCKS = {
    "uv.lock": "python",
    "poetry.lock": "python",
    "pipfile.lock": "python",
    "cargo.lock": "rust",
    "go.sum": "go",
    "composer.lock": "php",
    "gemfile.lock": "ruby",
}
_MARKERS = _NATIVE.keys() | _NODE_LOCKS.keys() | _PYTHON | _LOCKS.keys() | {"package.json"}
_DOTNET = (".csproj", ".fsproj", ".vbproj", ".sln", ".slnx")
_MAX_FILE = 2 * 1024 * 1024
_MAX_TOTAL = 8 * 1024 * 1024


@dataclass
class _Hints:
    stacks: set[str] = field(default_factory=set)
    checks: set[str] = field(default_factory=set)
    conflict: bool = False
    api: bool = False


def _node(files: dict[str, bytes], hints: _Hints) -> None:
    manifest = json.loads(
        files["package.json"].decode(),
        object_pairs_hook=_json_mapping,
        parse_constant=_reject_json_constant,
    )
    if not isinstance(manifest, dict):
        raise ValueError("invalid package manifest")
    names: set[str] = set()
    for section in ("dependencies", "devDependencies", "scripts"):
        values = manifest.get(section, {})
        if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
            raise ValueError("invalid package fields")
        if section != "scripts":
            names.update(values)
    managers = {_NODE_LOCKS[key] for key in _NODE_LOCKS.keys() & files.keys()}
    if "packageManager" in manifest:
        declared = manifest["packageManager"]
        if not isinstance(declared, str) or declared.partition("@")[0] not in _NODE_LOCKS.values():
            raise ValueError("unknown package manager")
        managers.add(declared.partition("@")[0])
    hints.stacks = names & {"next", "astro", "react-native"} or names & {"react"} or {"node"}
    hints.api = bool(names & {"express", "fastify", "@nestjs/core", "koa"})
    if len(managers) <= 1 and manifest.get("scripts", {}).get("test", "").strip():
        hints.checks.add(f"{next(iter(managers), 'npm')} test")
    hints.conflict = len(managers) > 1 or (hints.api and hints.stacks != {"node"})


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ValueError("invalid dependency table")
    return value


def _python(files: dict[str, bytes], hints: _Hints) -> None:
    data = tomllib.loads(files.get("pyproject.toml", b"").decode())
    project = _table(data, "project")
    tool = _table(data, "tool")
    groups = _table(data, "dependency-groups")
    optional = project.get("optional-dependencies", {})
    dependencies = project.get("dependencies", [])
    if not isinstance(optional, dict) or not isinstance(dependencies, list):
        raise ValueError("invalid project dependencies")

    def names(values: list[Any]) -> set[str]:
        return {
            match[0].lower()
            for item in values
            if isinstance(item, str)
            if (match := re.match(r"[a-zA-Z0-9._-]+", item.strip()))
        }

    runtime = names(dependencies) | names(files.get("requirements.txt", b"").decode().splitlines())
    poetry = _table(tool, "poetry")
    pip = tomllib.loads(files.get("pipfile", b"").decode())
    runtime.update(k.lower() for k in _table(poetry, "dependencies"))
    runtime.update(k.lower() for k in _table(pip, "packages"))
    development = list(_table(poetry, "dev-dependencies")) + list(_table(pip, "dev-packages"))
    poetry_groups = _table(poetry, "group")
    for key in poetry_groups:
        development.extend(_table(_table(poetry_groups, key), "dependencies"))
    hints.api |= bool(runtime & {"fastapi", "django", "flask", "starlette", "litestar"})
    pytest = (
        "pytest" in runtime
        or "pytest" in names(development)
        or "pytest" in tool
        or "pytest.ini" in files
        or bool(re.search(rb"(?im)^[ \t]*\[tool:pytest\]", files.get("setup.cfg", b"")))
    )
    for extra in (*optional.values(), *groups.values()):
        if isinstance(extra, list) and "pytest" in names(extra):
            pytest = True
    hints.stacks.add("python")
    if pytest:
        hints.checks.add("python -m pytest")
    elif not hints.api and "project" in data and not runtime and not poetry:
        hints.checks.add("python -m unittest discover")


def _component(files: dict[str, bytes]) -> _Hints:
    hints = _Hints()
    if "package.json" in files:
        _node(files, hints)
    if _PYTHON & files.keys():
        _python(files, hints)
    if any(key.endswith(_DOTNET) for key in files):
        hints.stacks.add("dotnet")
        hints.checks.add("dotnet test")
    for marker in _NATIVE.keys() & files.keys():
        slug, check = _NATIVE[marker]
        hints.stacks.add(slug)
        hints.checks.add(check)
    if "index.html" in files and not hints.stacks:
        hints.stacks.add("web")
    if _NODE_LOCKS.keys() & files.keys() and "package.json" not in files:
        raise ValueError("missing package manifest")
    if any(_LOCKS[lock] not in hints.stacks for lock in _LOCKS.keys() & files.keys()):
        raise ValueError("missing build manifest")
    hints.conflict |= len({"uv.lock", "pipfile.lock", "poetry.lock"} & files.keys()) > 1
    hints.conflict |= len(hints.stacks) > 1 or len(hints.checks) > 1
    return hints


def advice(root: Path) -> dict[str, Any]:
    """Summarise only known metadata, with a path-bound digest and no repository text."""
    evidence: list[tuple[str, str]] = []
    directories: dict[PurePosixPath, dict[str, bytes]] = {}
    remaining = _MAX_TOTAL
    with _discovery_root(_root_path(root)) as fd:
        files, warnings = _inventory(fd)
        incomplete = bool(warnings)
        nested = {p.parent for p in files if p.name == ".git" and len(p.parts) > 1}
        for path in sorted(files):
            name = path.name.lower()
            if (
                name not in _MARKERS
                and not name.endswith(_DOTNET)
                and path.parts != ("index.html",)
            ):
                continue
            if any(d.startswith(".") or d == "target" for d in path.parent.parts):
                continue
            if any(parent in nested for parent in path.parents):
                continue
            group = directories.setdefault(path.parent, {})
            if len(evidence) >= 64:
                incomplete = True
                break
            try:
                raw = _read(fd, path, min(remaining, _MAX_FILE))
            except (ValueError, OSError):
                incomplete = True
                evidence.append((str(path), "unreadable"))
                continue
            remaining -= len(raw)
            evidence.append((str(path), hashlib.sha256(raw).hexdigest()))
            if name in group:
                incomplete = True
            group[name] = raw

    stacks: set[str] = set()
    checks: set[str] = set()
    api = False
    mixed = len(directories) > 1
    for group in directories.values():
        try:
            hints = _component(group)
        except (ValueError, RecursionError):
            incomplete = True
            continue
        incomplete |= not hints.stacks
        mixed |= hints.conflict
        api |= hints.api
        stacks.update(hints.stacks)
        checks.update(hints.checks)
    state = "unknown"
    if incomplete:
        state = "incomplete"
    elif mixed:
        state = "mixed"
    elif stacks:
        state = "detected"
    profile = None
    focus = "general"
    if state == "detected":
        slug = next(iter(stacks))
        if api or slug in {"go", "java", "dotnet", "elixir", "php"}:
            focus = "api"
        if slug in {"web", "react", "next", "astro"}:
            focus, profile = "web", slug
        elif slug == "python" and "python -m unittest discover" in checks:
            profile = "unittest"
    return {
        "state": state,
        "stacks": sorted(stacks),
        "checks": [] if incomplete else sorted(checks),
        "components": len(directories),
        "focus": focus,
        "profile": profile,
        "digest": hashlib.sha256(json.dumps([state, evidence]).encode()).hexdigest(),
        "executed": False,
    }
