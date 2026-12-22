"""Bounded local workspace inventory without loading project configuration or tools."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import struct
import zlib
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from dulwich.config import ConfigFile
from dulwich.errors import ObjectFormatException, PackedRefsException
from dulwich.index import (
    SerializedIndexEntry,
    Stage,
    UnsupportedIndexFormat,
    commit_tree,
    read_index,
    read_index_header,
)
from dulwich.object_store import MemoryObjectStore
from dulwich.objects import Commit, ObjectID
from dulwich.refs import read_packed_refs_with_peeled

_MAX_DEPTH = 12
_MAX_ENTRIES = 20_000
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_SKIP_DIRECTORIES = {
    ".aws",
    ".cache",
    ".cargo",
    ".codex",
    ".config",
    ".docker",
    ".gnupg",
    ".gradle",
    ".kube",
    ".local",
    ".npm",
    ".pytest_cache",
    ".ruff_cache",
    ".ssh",
    ".terraform",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "vendor",
}
_PRIVATE_ROOTS = {Path("/home"), Path("/root"), Path("/Users"), *Path.home().parents}
_SKIP_ROOT_PARTS = (_SKIP_DIRECTORIES - {"build", "dist", "vendor"}) | {".git"}
_INSTRUCTIONS = {"agents.md", "claude.md", "gemini.md", "copilot-instructions.md", ".cursorrules"}
_MANIFESTS = {
    "cargo.toml",
    "composer.json",
    "deno.json",
    "gemfile",
    "go.mod",
    "package.json",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "pyproject.toml",
    "requirements.txt",
    "mix.exs",
    "package.swift",
    "pubspec.yaml",
}
_LOCKS = {
    "cargo.lock",
    "composer.lock",
    "gemfile.lock",
    "go.sum",
    "package-lock.json",
    "pipfile.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "yarn.lock",
}
_LOCAL_EVIDENCE = {
    ".gitmodules": "submodule-config",
    ".gitignore": "git-ignore",
    ".pre-commit-config.yaml": "hook-config",
    "lefthook.yml": "hook-config",
    ".gitlab-ci.yml": "ci",
    "azure-pipelines.yml": "ci",
    "jenkinsfile": "ci",
    "codeowners": "ownership",
    "dockerfile": "container",
    "chart.yaml": "helm",
    "kustomization.yaml": "kubernetes",
    "kustomization.yml": "kubernetes",
    "repo.yml": "multi-repo-manifest",
    "repo.yaml": "multi-repo-manifest",
    "west.yml": "multi-repo-manifest",
    "pnpm-workspace.yaml": "workspace-manifest",
    "go.work": "workspace-manifest",
    "lerna.json": "workspace-manifest",
}
_CONFIDENCE_INFERRED = {"tracker-hint", "kubernetes", "ai-dlc-state"}
_COMPOSE = re.compile(r"(?:docker-)?compose(?:[.-][^.]+)?\.ya?ml$")
_OID = re.compile(rb"[0-9a-f]{40}")
_SPEC_FEATURE = re.compile(r"^[0-9][0-9][0-9][-_]")
_SPEC_FILES = {"spec.md", "plan.md", "tasks.md", "research.md", "data-model.md", "quickstart.md"}
DEFAULT_NATIVE_MANIFEST = ".alveo/specification.json"
LEGACY_NATIVE_MANIFEST = ".agentfactory/specification.json"
_NATIVE_MANIFESTS = {DEFAULT_NATIVE_MANIFEST, LEGACY_NATIVE_MANIFEST}
_PROVIDER_TREES = {".specify", "specs", "openspec", ".kiro"}
_INDEX_EXTENSION = struct.Struct(">4sI")
_GIT_READ_LIMIT = 4 * 1024 * 1024
_MAX_STATUS_CHECKS = 64


@dataclass(frozen=True)
class Evidence:
    kind: str
    path: str
    confidence: str
    workspace: str

    def to_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "path": self.path,
            "confidence": self.confidence,
            "workspace": self.workspace,
        }


@dataclass(frozen=True)
class Disagreement:
    kind: str
    paths: tuple[str, ...]
    decision: str

    def to_dict(self) -> dict[str, object]:
        return {"kind": self.kind, "paths": list(self.paths), "decision": self.decision}


@dataclass(frozen=True)
class Component:
    path: str
    evidence: tuple[str, ...]
    repository: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "evidence": list(self.evidence),
            "repository": self.repository,
            "confidence": "inferred",
        }


@dataclass(frozen=True)
class Repository:
    path: str
    metadata: str
    kind: str
    dirty: bool | None

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "metadata": self.metadata,
            "kind": self.kind,
            "dirty": self.dirty,
        }


@dataclass(frozen=True)
class Submodule:
    path: str
    evidence: str

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "evidence": self.evidence, "confidence": "observed"}


@dataclass(frozen=True)
class DiscoveryReport:
    root: str
    providers: tuple[str, ...]
    provider_inventory_complete: bool
    repositories: tuple[Repository, ...]
    submodules: tuple[Submodule, ...]
    components: tuple[Component, ...]
    evidence: tuple[Evidence, ...]
    disagreements: tuple[Disagreement, ...]
    warnings: tuple[str, ...]

    @property
    def root_providers(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                {
                    item.kind.removesuffix("-artifact")
                    for item in self.evidence
                    if item.workspace == "." and item.kind.endswith("-artifact")
                }
            )
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "root": self.root,
            "roots": [self.root],
            "providers": list(self.providers),
            "root_providers": list(self.root_providers),
            "provider_inventory_complete": self.provider_inventory_complete,
            "repositories": [item.to_dict() for item in self.repositories],
            "submodules": [item.to_dict() for item in self.submodules],
            "components": [item.to_dict() for item in self.components],
            "evidence": [item.to_dict() for item in self.evidence],
            "disagreements": [item.to_dict() for item in self.disagreements],
            "warnings": list(self.warnings),
        }


@contextmanager
def _directory(base: int | None, parts: tuple[str, ...]) -> Iterator[int]:
    fd = os.open("/" if base is None else ".", _DIRECTORY_FLAGS, dir_fd=base)
    try:
        for part in parts:
            child = os.open(part, _DIRECTORY_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _root_path(root: Path) -> Path:
    absolute = root.absolute()
    if (
        absolute.anchor != "/"
        or absolute in _PRIVATE_ROOTS
        or absolute == Path.home()
        or ".." in absolute.parts
        or any(part.lower() in _SKIP_ROOT_PARTS for part in absolute.parts)
    ):
        raise ValueError("discovery requires an explicit project directory")
    return absolute


@contextmanager
def _discovery_root(root: Path) -> Iterator[int]:
    with _directory(None, root.parts[1:]) as fd:
        selected = os.fstat(fd)
        for protected in _PRIVATE_ROOTS | {Path.home()}:
            try:
                protected_stat = protected.stat()
            except FileNotFoundError:
                continue
            if os.path.samestat(selected, protected_stat):
                raise ValueError("discovery requires an explicit project directory")
        yield fd


def _inventory(
    root_fd: int, *, vaults_only: bool = False
) -> tuple[dict[PurePosixPath, os.stat_result], set[str]]:
    files: dict[PurePosixPath, os.stat_result] = {}
    warnings: set[str] = set()
    pending: list[tuple[str, ...]] = [()]
    remaining = _MAX_ENTRIES
    while pending and remaining:
        parts = pending.pop()
        try:
            with _directory(root_fd, parts) as fd:
                if vaults_only:
                    try:
                        marker = os.stat(".obsidian", dir_fd=fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        if stat.S_ISDIR(marker.st_mode):
                            files[PurePosixPath(*parts, ".obsidian")] = marker
                            continue
                children = []
                with os.scandir(fd) as entries:
                    for entry in entries:
                        remaining -= 1
                        if not vaults_only or not entry.name.startswith("."):
                            children.append(entry)
                        if remaining == 0:
                            warnings.add("Discovery entry limit reached.")
                            break
                for entry in sorted(children, key=lambda item: item.name, reverse=True):
                    path = PurePosixPath(*parts, entry.name)
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        warnings.add(f"Could not inspect {path.as_posix()}.")
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        if entry.name == ".git":
                            files[path] = info
                        elif entry.name.lower() not in _SKIP_DIRECTORIES | {".git"}:
                            if len(parts) < _MAX_DEPTH:
                                pending.append(path.parts)
                            else:
                                warnings.add("Discovery depth limit reached.")
                    elif not vaults_only and (
                        stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)
                    ):
                        files[path] = info
        except OSError:
            warnings.add(f"Could not inspect {PurePosixPath(*parts).as_posix()}.")
    return files, warnings


def _read(root_fd: int, path: PurePosixPath, limit: int) -> bytes:
    with _directory(root_fd, path.parent.parts) as fd:
        child = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            info = os.fstat(child)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise ValueError("unsupported metadata file")
            with os.fdopen(child, "rb", closefd=False) as stream:
                data = stream.read(limit + 1)
            if len(data) > limit:
                raise ValueError("metadata read limit exceeded")
            return data
        finally:
            os.close(child)


def _safe_relative(value: object) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ValueError("invalid project-relative path")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or not path.parts
        or any(part.lower() in {"..", ".git", *_SKIP_DIRECTORIES} for part in path.parts)
    ):
        raise ValueError("invalid project-relative path")
    return path


def _spec_feature_path(value: object, workspace: Path) -> PurePosixPath:
    if not isinstance(value, str) or not value or len(value) > 4096 or not value.isprintable():
        raise ValueError("invalid Spec Kit feature directory")
    if any(part in {"", ".", ".."} for part in value.removeprefix("/").split("/")):
        raise ValueError("invalid Spec Kit feature directory")
    if value.startswith("/"):
        value = PurePosixPath(value).relative_to(workspace).as_posix()
    return _safe_relative(value)


def _unique_spec_fields(fields: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in fields:
        if key in result:
            raise ValueError("duplicate Spec Kit metadata field")
        result[key] = value
    return result


def _spec_override(
    root_fd: int,
    root_path: Path,
    workspace: PurePosixPath,
    files: dict[PurePosixPath, os.stat_result],
    warnings: set[str],
) -> PurePosixPath | None:
    marker = workspace / ".specify/feature.json"
    if marker not in files:
        return None
    try:
        data = json.loads(
            _read(root_fd, marker, 65_536).decode("utf-8"), object_pairs_hook=_unique_spec_fields
        )
        if not isinstance(data, dict):
            raise ValueError("invalid feature metadata")
        override = _spec_feature_path(data["feature_directory"], root_path / workspace)
        with _directory(root_fd, (workspace / override).parts):
            return override
    except (OSError, KeyError, ValueError, RecursionError):
        warnings.add(f"Could not resolve a local feature directory from {marker.as_posix()}.")
        return None


def _classify(path: PurePosixPath, override: PurePosixPath | None) -> str | None:
    name = path.name.lower()
    parts = path.parts
    if name == "aidlc-state.md":
        return "ai-dlc-state"
    if path.as_posix() in _NATIVE_MANIFESTS:
        return "native-artifact"
    if name in _INSTRUCTIONS:
        return "instruction"
    if name == "readme" or name.startswith("readme."):
        return "readme"
    if name in _MANIFESTS:
        return "language-manifest"
    if name in _LOCKS:
        return "dependency-lock"
    if name in _LOCAL_EVIDENCE:
        return _LOCAL_EVIDENCE[name]
    if _COMPOSE.fullmatch(name):
        return "compose"
    if path.suffix.lower() == ".proto" or (
        path.stem.lower() in {"openapi", "swagger"}
        and path.suffix.lower() in {".yaml", ".yml", ".json"}
    ):
        return "api-schema"
    if path.suffix.lower() in {".yml", ".yaml"} and {"k8s", "kubernetes"}.intersection(parts[:-1]):
        return "kubernetes"
    if parts[:2] == (".github", "workflows") or parts[0] == ".circleci":
        return "ci"
    if "ISSUE_TEMPLATE" in parts or parts[:2] == (".gitlab", "issue_templates"):
        return "tracker-hint"
    if name in {"adr.md", "adrs.md"} or (
        path.suffix.lower() == ".md" and {"adr", "adrs"}.intersection(parts[:-1])
    ):
        return "adr"
    if parts[0] == ".specify" and name in {
        "constitution.md",
        "feature.json",
        "init-options.json",
        "integration.json",
        "spec-template.md",
    }:
        return "spec-kit-artifact"
    if override is not None and path.is_relative_to(override):
        return "spec-kit-artifact"
    if (
        len(parts) >= 3
        and parts[0] == "specs"
        and _SPEC_FEATURE.match(parts[1])
        and (name in _SPEC_FILES or {"contracts", "checklists"}.intersection(parts[2:-1]))
    ):
        return "spec-kit-artifact"
    if parts[0] == "openspec" and (
        (len(parts) == 2 and name in {"config.yaml", "config.yml"})
        or name in {"spec.md", "proposal.md", "design.md", "tasks.md"}
    ):
        return "openspec-artifact"
    if (
        parts[0] == ".kiro"
        and path.suffix.lower() in {".md", ".json"}
        and (len(parts) > 2 and parts[1] in {"specs", "steering"})
    ):
        return "cc-sdd-artifact"
    return None


def _git_index(data: bytes) -> list[SerializedIndexEntry]:
    payload, checksum = data[:-20], data[-20:]
    if hashlib.sha1(payload, usedforsecurity=False).digest() != checksum:
        raise ValueError("invalid index checksum")
    stream = io.BytesIO(payload)
    version, count = read_index_header(stream)
    if version not in {2, 3} or count > _MAX_ENTRIES:
        raise ValueError("unsupported Git index")
    stream.seek(0)
    entries = list(read_index(stream))
    for entry in entries:
        parts = entry.name.split(b"/")
        if (
            entry.extended_flags
            or len(parts) > _MAX_DEPTH
            or any(part.lower() in {b"", b".", b"..", b".git"} for part in parts)
        ):
            raise ValueError("unsupported Git index entry")
    # Mandatory extensions, such as split indexes, change the meaning of the index.
    while stream.tell() < len(payload):
        extension, size = _INDEX_EXTENSION.unpack(stream.read(_INDEX_EXTENSION.size))
        if not extension[:1].isupper() or stream.tell() + size > len(payload):
            raise ValueError("unsupported Git index extension")
        stream.seek(size, os.SEEK_CUR)
    if stream.tell() != len(payload):
        raise ValueError("invalid Git index length")
    return entries


def _head_revision(root_fd: int, git_path: PurePosixPath) -> str | None:
    oid = _read(root_fd, git_path / "HEAD", 4096).strip()
    if oid.startswith(b"ref: "):
        value = oid[5:].decode("ascii")
        ref = _safe_relative(value)
        if ref.parts[0] != "refs" or len(ref.parts) < 2 or ref.as_posix() != value:
            raise ValueError("invalid HEAD reference")
        try:
            oid = _read(root_fd, git_path / ref, 4096).strip()
        except FileNotFoundError:
            try:
                packed = _read(root_fd, git_path / "packed-refs", _GIT_READ_LIMIT)
            except FileNotFoundError:
                return None
            name = ref.as_posix().encode()
            oid = next(
                (
                    value
                    for value, key, _ in read_packed_refs_with_peeled(io.BytesIO(packed))
                    if key == name
                ),
                b"",
            )
            if not oid:
                return None
    if not _OID.fullmatch(oid):
        raise ValueError("unsupported HEAD")
    return oid.decode("ascii")


def _head_tree(
    root_fd: int, git_path: PurePosixPath, *, expected: str | None = None
) -> ObjectID | None:
    hex_id = _head_revision(root_fd, git_path)
    if expected is not None and hex_id != expected:
        raise ValueError("The reviewed Git revision changed.")
    if hex_id is None:
        return None
    raw = _read(root_fd, git_path / "objects" / hex_id[:2] / hex_id[2:], _GIT_READ_LIMIT)
    decoder = zlib.decompressobj()
    data = decoder.decompress(raw, _GIT_READ_LIMIT)
    if not decoder.eof or hashlib.sha1(data, usedforsecurity=False).hexdigest() != hex_id:
        raise ValueError("invalid HEAD object")
    header, _, payload = data.partition(b"\0")
    if not header.startswith(b"commit "):
        raise ValueError("invalid HEAD commit")
    tree = Commit.from_string(payload).tree
    if not isinstance(tree, bytes) or not _OID.fullmatch(tree):
        raise ValueError("invalid HEAD tree")
    return ObjectID(tree)


def _git_dirty(
    root_fd: int,
    marker: PurePosixPath,
    files: dict[PurePosixPath, os.stat_result],
    complete_inventory: bool,
) -> bool | None:
    try:
        index = _git_index(_read(root_fd, marker / "index", _GIT_READ_LIMIT))
    except FileNotFoundError:
        index = []
    except (OSError, ValueError, struct.error, AssertionError, UnsupportedIndexFormat):
        return None

    root = marker.parent
    worktree = {
        os.fsencode(path.relative_to(root).as_posix()): info
        for path, info in files.items()
        if path.is_relative_to(root) and path.name != ".git"
    }
    # The index stores stat information. No tracked file contents or filter definitions are read.
    uncertain = not complete_inventory
    for entry in index:
        name = entry.name
        if entry.stage() is not Stage.NORMAL:
            return True
        if entry.mode == 0o160000:
            uncertain = True
            continue
        observed = worktree.get(name)
        if observed is None:
            if complete_inventory and not _SKIP_DIRECTORIES.intersection(
                os.fsdecode(name).split("/")
            ):
                return True
            uncertain = True
        elif stat.S_IFMT(observed.st_mode) != stat.S_IFMT(entry.mode):
            return True
        elif observed.st_size != entry.size:
            return True
        elif (observed.st_mode ^ entry.mode) & stat.S_IXUSR:
            # Git can ignore file modes depending on configuration discovery never loads.
            uncertain = True
        elif isinstance(entry.mtime, tuple):
            seconds, nanoseconds = entry.mtime
            if observed.st_mtime_ns != seconds * 1_000_000_000 + nanoseconds:
                uncertain = True
        else:
            uncertain = True
    untracked = worktree.keys() - {entry.name for entry in index}
    if untracked:
        if any(name.rsplit(b"/", 1)[-1] == b".gitignore" for name in worktree):
            uncertain = True
        else:
            return True
    try:
        head = _head_tree(root_fd, marker)
        if head is None and index:
            return True
        if head is not None and head != commit_tree(
            MemoryObjectStore(), ((entry.name, entry.sha, entry.mode) for entry in index)
        ):
            return True
    except (OSError, ValueError, zlib.error, ObjectFormatException, PackedRefsException):
        return None
    return None if uncertain else False


def _repositories(
    root_fd: int,
    files: dict[PurePosixPath, os.stat_result],
    inventory_warnings: set[str],
    diagnostics: set[str],
) -> tuple[Repository, ...]:
    repositories = []
    complete_inventory = not inventory_warnings
    status_checks = 0
    for path in sorted(files):
        if path.name != ".git":
            continue
        mode = files[path].st_mode
        if stat.S_ISDIR(mode):
            try:
                head = _read(root_fd, path / "HEAD", 4096).strip()
            except (OSError, ValueError):
                inventory_warnings.add(f"Could not identify the repository at {path.as_posix()}.")
                continue
            if not (head.startswith(b"ref: refs/") or _OID.fullmatch(head)):
                continue
            kind = "git"
            dirty = None
            if status_checks < _MAX_STATUS_CHECKS:
                dirty = _git_dirty(root_fd, path, files, complete_inventory)
                status_checks += 1
        elif stat.S_ISREG(mode):
            try:
                pointer = _read(root_fd, path, 4096)
            except (OSError, ValueError):
                inventory_warnings.add(f"Could not identify the repository at {path.as_posix()}.")
                continue
            if not pointer.startswith(b"gitdir: "):
                continue
            kind, dirty = "git-link", None
        else:
            continue
        if dirty is None:
            diagnostics.add(f"Git dirty state is unknown for {path.parent.as_posix()}.")
        repositories.append(Repository(path.parent.as_posix(), path.as_posix(), kind, dirty))
    return tuple(repositories)


def _submodules(
    root_fd: int,
    roots: set[PurePosixPath],
    files: dict[PurePosixPath, os.stat_result],
    warnings: set[str],
) -> tuple[Submodule, ...]:
    declarations = {}
    for workspace in sorted(roots):
        marker = workspace / ".gitmodules"
        if marker not in files or not stat.S_ISREG(files[marker].st_mode):
            continue
        try:
            settings = ConfigFile.from_file(
                io.BytesIO(_read(root_fd, marker, 16_384)), expand_includes=False
            )
        except (OSError, ValueError):
            warnings.add(f"Could not read submodule declarations in {marker.as_posix()}.")
            continue
        for section in settings.sections():
            if len(section) != 2 or section[0].lower() != b"submodule":
                continue
            try:
                path = workspace / _safe_relative(os.fsdecode(settings.get(section, b"path")))
            except (KeyError, ValueError):
                warnings.add(f"Could not resolve a local submodule path in {marker.as_posix()}.")
                continue
            declarations[path] = marker
    return tuple(
        Submodule(path.as_posix(), marker.as_posix())
        for path, marker in sorted(declarations.items())
    )


def _owner(path: PurePosixPath, roots: set[PurePosixPath]) -> PurePosixPath:
    return next(
        (candidate for candidate in (path, *path.parents) if candidate in roots),
        PurePosixPath("."),
    )


def _components(
    evidence: tuple[Evidence, ...], repositories: tuple[Repository, ...]
) -> tuple[Component, ...]:
    directories: dict[PurePosixPath, list[str]] = defaultdict(list)
    for observation in evidence:
        if observation.kind in {"language-manifest", "helm", "compose", "container"}:
            directories[PurePosixPath(observation.path).parent].append(observation.path)
    roots = {PurePosixPath(repository.path) for repository in repositories}
    return tuple(
        Component(
            path.as_posix(),
            tuple(directories[path]),
            owner.as_posix() if (owner := _owner(path, roots)) in roots else None,
        )
        for path in sorted(directories)
    )


def _disagreements(
    evidence: tuple[Evidence, ...],
    providers: tuple[str, ...],
    components: tuple[Component, ...],
) -> tuple[Disagreement, ...]:
    disagreements = []
    if len(providers) > 1:
        provider_paths = tuple(item.path for item in evidence if item.kind.endswith("-artifact"))
        disagreements.append(
            Disagreement(
                "provider-selection",
                provider_paths,
                "Confirm which provider owns project requirements.",
            )
        )
    instructions: dict[PurePosixPath, list[str]] = defaultdict(list)
    for item in evidence:
        if item.kind == "instruction":
            instructions[PurePosixPath(item.path).parent].append(item.path)
    for paths in instructions.values():
        if len(paths) > 1:
            disagreements.append(
                Disagreement(
                    "instruction-precedence",
                    tuple(paths),
                    "Confirm instruction precedence for this directory.",
                )
            )
    by_path = {item.path: item for item in components}
    for component in components:
        path = PurePosixPath(component.path)
        for ancestor in path.parents:
            parent = by_path.get(ancestor.as_posix())
            if parent is not None and parent.repository == component.repository:
                disagreements.append(
                    Disagreement(
                        "component-boundary",
                        (*parent.evidence, *component.evidence),
                        "Confirm whether the nested component has independent ownership.",
                    )
                )
                break
    return tuple(disagreements)


def discover_project(root: Path) -> DiscoveryReport:
    """Inventory the explicitly supplied root and infer organization from local evidence."""
    root = _root_path(root)
    try:
        with _discovery_root(root) as root_fd:
            files, inventory_warnings = _inventory(root_fd)
            diagnostics: set[str] = set()
            repositories = _repositories(root_fd, files, inventory_warnings, diagnostics)
            roots = {PurePosixPath("."), *(PurePosixPath(item.path) for item in repositories)}
            overrides = {
                workspace: _spec_override(root_fd, root, workspace, files, inventory_warnings)
                for workspace in roots
            }
            submodules = _submodules(root_fd, roots, files, diagnostics)
    except OSError as exc:
        raise ValueError("discovery root must be an accessible directory without symlinks") from exc
    observations = []
    for path, info in sorted(files.items()):
        workspace = _owner(path.parent, roots)
        relative = path.relative_to(workspace)
        if relative.as_posix() in _NATIVE_MANIFESTS and (
            not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
        ):
            inventory_warnings.add(f"Could not safely inspect {path.as_posix()}.")
        if stat.S_ISLNK(info.st_mode) and relative.parts[0] in _PROVIDER_TREES:
            inventory_warnings.add(f"Could not safely inspect {path.as_posix()}.")
        if not stat.S_ISREG(info.st_mode):
            continue
        kind = _classify(relative, overrides[workspace])
        if kind is not None:
            confidence = "inferred" if kind in _CONFIDENCE_INFERRED else "observed"
            observations.append(Evidence(kind, path.as_posix(), confidence, workspace.as_posix()))
    evidence = tuple(observations)
    providers = tuple(
        sorted(
            {
                item.kind.removesuffix("-artifact")
                for item in evidence
                if item.kind.endswith("-artifact")
            }
        )
    )
    submodule_paths = {item.path for item in submodules}
    repositories = tuple(
        replace(item, kind="submodule") if item.path in submodule_paths else item
        for item in repositories
    )
    components = _components(evidence, repositories)
    disagreements = _disagreements(evidence, providers, components)
    return DiscoveryReport(
        str(root),
        providers,
        not inventory_warnings,
        repositories,
        submodules,
        components,
        evidence,
        disagreements,
        tuple(sorted(inventory_warnings | diagnostics)),
    )


def _selected_roots(roots: list[Path]) -> list[Path]:
    if not 1 <= len(roots) <= 64:
        raise ValueError("Select between one and 64 roots for discovery.")
    return sorted({_root_path(root) for root in roots})


def discover_vaults(roots: list[Path]) -> dict[str, object]:
    """List outermost Vault markers in selected scopes without opening their contents."""
    scopes = []
    for root in _selected_roots(roots):
        if ".obsidian" in (part.lower() for part in root.parts):
            raise ValueError("Select the directory containing the Vault settings.")
        try:
            with _discovery_root(root) as fd:
                markers, warnings = _inventory(fd, vaults_only=True)
        except OSError as exc:
            raise ValueError(
                "Vault scan requires an accessible directory without symlinks."
            ) from exc
        scopes.append(
            {
                "root": str(root),
                "candidates": sorted(marker.parent.as_posix() for marker in markers),
                "complete": not warnings,
                "warnings": sorted(warnings),
            }
        )
    return {"schema_version": 1, "roots": scopes}


def discover_roots(roots: list[Path]) -> dict[str, object]:
    """Inspect an explicitly supplied set and retain relative paths per workspace."""
    reports = [discover_project(root) for root in _selected_roots(roots)]
    if len(reports) == 1:
        return reports[0].to_dict()
    return {
        "schema_version": 1,
        "roots": [report.root for report in reports],
        "provider_inventory_complete": all(
            report.provider_inventory_complete for report in reports
        ),
        "workspaces": [report.to_dict() for report in reports],
    }
