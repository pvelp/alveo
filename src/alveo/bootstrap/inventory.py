"""Owner-local, bounded inventory. Findings are observations, never read grants."""

import hashlib
import io
import os
import re
import stat
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from dulwich.config import ConfigFile

from alveo.bootstrap._workspace_store import lock_workspace_snapshot
from alveo.bootstrap.discovery import (
    _MAX_DEPTH,
    _SKIP_DIRECTORIES,
    _classify,
    _directory,
    _discovery_root,
    _read,
)
from alveo.bootstrap.workspace import _Binding, _observe_source, _selected, _verify_selection
from alveo.config.loader import _read_manifest, decode_document
from alveo.learning.sanitize import credential_shaped_text

_SENSITIVE = re.compile(
    r"(?i)(?:token|secret|passwd|password|credential|private[-_ ]?key|id_rsa|api[-_ ]?key"
    r"|\.env|\.netrc|\.pem|\.key|\.p12|\.kdbx|\.pfx|\.npmrc|authorization)"
)
_PRIVATE = _SKIP_DIRECTORIES | {".alveo", ".agentfactory", ".obsidian", ".git"}
_LABEL = re.compile(r"[a-zA-Z0-9._/-]{1,128}")
_LINK = re.compile(r"\[\[([^\]\n]{1,512})\]\]|\]\(([^)\n]{1,512})\)")


def _sensitive(name: str) -> bool:
    return not name.isprintable() or bool(_SENSITIVE.search(name)) or credential_shaped_text(name)


def _label(value: str) -> str | None:
    return value if _LABEL.fullmatch(value) and not _sensitive(value) else None


@contextmanager
def selected_root(
    store: Path, workspace: str, project: str, root: str
) -> Iterator[tuple[_Binding, int]]:
    with lock_workspace_snapshot(store) as location:
        current, binding = _selected(store, workspace)
        manifest = binding.manifest
        owner = manifest.projects.get(project)
        if (
            current != location
            or owner is None
            or root not in (*owner.sources, *owner.repositories)
            or manifest.policy_revision != "local-v1"
            or manifest.organization is not None
        ):
            raise ValueError("An approved local project, root and owner policy are required.")
        source = binding.bindings[root]
        path = Path(source.path)
        with _discovery_root(path) as fd:
            if _observe_source(fd, path, manifest.roots[root], source) != source:
                raise ValueError("Selected root changed.")
            yield binding, fd
            with _discovery_root(path) as fresh:
                if _observe_source(fresh, path, manifest.roots[root], source) != source:
                    raise ValueError("Selected root changed.")
            _verify_selection(store, location, binding)


def _repository(fd: int, marker: PurePosixPath) -> dict[str, object]:
    result: dict[str, object] = {"path": str(marker.parent), "branch": None, "remote_host": None}
    try:
        head = _read(fd, marker / "HEAD", 4096).decode().strip()
        if head.startswith("ref: refs/heads/"):
            result["branch"] = _label(head.removeprefix("ref: refs/heads/"))
        config = ConfigFile.from_file(
            io.BytesIO(_read(fd, marker / "config", 65536)), expand_includes=False
        )
        url = config.get((b"remote", b"origin"), b"url").decode()
        if "://" not in url:
            url = "ssh://" + url.split(":", 1)[0]
        parsed = urlsplit(url)
        if parsed.scheme in {"http", "https", "ssh", "git"}:
            result["remote_host"] = _label(parsed.hostname or "")
    except (OSError, ValueError, KeyError):
        pass
    return result


def _plugins(fd: int) -> list[str] | None:
    try:
        with _directory(fd, (".obsidian", "plugins")) as plugins:
            names = []
            with os.scandir(plugins) as entries:
                for index, child in enumerate(entries):
                    if index >= 128:
                        return None
                    if child.is_dir(follow_symlinks=False) and _label(child.name):
                        names.append(child.name)
            return sorted(names)
    except FileNotFoundError:
        return []
    except OSError:
        return None


def _kind(path: PurePosixPath) -> str:
    if path.name.casefold() == "skill.md":
        return "skill"
    if path.suffix.casefold() == ".base":
        return "base"
    if "templates" in (part.casefold() for part in path.parts):
        return "template"
    return _classify(path, None) or ("note" if path.suffix.lower() == ".md" else "attachment")


def inspect_document(fd: int, path: PurePosixPath) -> tuple[bytes, str]:
    if (
        any(
            part in {"..", "."}
            or part.startswith(".")
            or part.casefold() in _PRIVATE
            or _sensitive(part)
            for part in path.parts
        )
        or path.is_absolute()
        or path.suffix.lower() not in {".md", ".markdown", ".txt"}
    ):
        raise ValueError("Select a visible local document.")
    content = _read(fd, path, 262144)
    text = content.decode("utf-8")
    if credential_shaped_text(text):
        raise ValueError("Sensitive document.")
    return content, text


def links(path: PurePosixPath, text: str, names: set[str]) -> tuple[int, int]:
    broken = unknown = 0
    for match in _LINK.finditer(text):
        target = (match[1] or match[2]).split("|", 1)[0].split("#", 1)[0].strip()
        if not target:
            continue
        if ":" in target or ".." in PurePosixPath(target).parts or target.startswith("/"):
            unknown += 1
            continue
        if match[1] and not PurePosixPath(target).suffix:
            target += ".md"
        if str(path.parent / target) not in names and not (match[1] and target in names):
            broken += 1
    return broken, unknown


def _scan(
    fd: int, blocked: set[tuple[int, int]]
) -> tuple[dict[str, dict[str, object]], list[dict[str, object]], int, int]:
    items: dict[str, dict[str, object]] = {}
    repos: list[dict[str, object]] = []
    pending: list[tuple[str, ...]] = [()]
    sensitive = unknown = 0
    remaining = 4096
    while pending:
        parts = pending.pop()
        try:
            with _directory(fd, parts) as directory, os.scandir(directory) as entries:
                for entry in entries:
                    if not remaining:
                        return items, repos, sensitive, unknown + 1
                    remaining -= 1
                    name = entry.name
                    path = PurePosixPath(*parts, name)
                    if _sensitive(name):
                        sensitive += 1
                        continue
                    info = entry.stat(follow_symlinks=False)
                    if name == ".git" and len(repos) < 32:
                        repos.append(_repository(fd, path))
                    elif name.casefold() in _PRIVATE or (info.st_dev, info.st_ino) in blocked:
                        unknown += 1
                    elif stat.S_ISDIR(info.st_mode):
                        if len(parts) < _MAX_DEPTH and info.st_dev == os.fstat(fd).st_dev:
                            pending.append(path.parts)
                        else:
                            unknown += 1
                    elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                        items[str(path)] = {
                            "size": info.st_size,
                            "modified_ns": info.st_mtime_ns,
                            "kind": _kind(path),
                            "state": "metadata",
                        }
                    else:
                        items[str(path)] = {"state": "linked"}
                        unknown += 1
        except OSError:
            unknown += 1
    return items, sorted(repos, key=lambda item: str(item["path"])), sensitive, unknown


def inventory(
    store: Path, workspace: str, project: str, root: str, reads: list[str], previous: Path | None
) -> dict[str, object]:
    if len(reads) > 64:
        raise ValueError("Select at most 64 documents.")
    with selected_root(store, workspace, project, root) as (binding, fd):
        owners = sorted(
            key
            for key, p in binding.manifest.projects.items()
            if root in (*p.sources, *p.repositories)
        )
        conflicts = ["shared-root"] if len(owners) > 1 else []
        if conflicts and reads:
            raise ValueError("Resolve ownership before content inspection.")
        scope = {
            "workspace": workspace,
            "project": project,
            "root": root,
            "binding": hashlib.sha256(binding.bytes()).hexdigest(),
        }
        blocked = {(s.device, s.inode) for s in binding.bindings.values()}
        items, repos, sensitive, excluded = _scan(fd, blocked)
        exact: dict[str, list[str]] = defaultdict(list)
        similar: dict[frozenset[str], list[str]] = {}
        unknown = 0
        names = set(items)
        for name in sorted(set(reads)):
            if name not in items or items[name]["state"] != "metadata":
                unknown += 1
                continue
            path = PurePosixPath(name)
            item = items[name]
            try:
                content, text = inspect_document(fd, path)
            except OSError:
                item["state"] = "unavailable"
                unknown += 1
                continue
            except ValueError:
                item["state"] = "sensitive"
                unknown += 1
                continue
            digest = hashlib.sha256(content).hexdigest()
            broken, unresolved = links(
                path, text, {key for key, v in items.items() if v["state"] != "linked"}
            )
            labels = re.findall(
                r"(?im)^classification:\s*(public|private|internal|restricted)\s*$", text
            )
            if any(label.lower() in {"restricted", "internal"} for label in labels):
                conflicts.append("classification-review")
            item.update(
                state="observed",
                sha256=digest,
                broken_links=broken,
                unknown_links=unresolved,
                frontmatter=text.startswith("---\n"),
                classification=sorted(set(labels)),
            )
            exact[digest].append(name)
            tokens = frozenset(re.findall(r"\w+", text.casefold()[:8192]))
            group = next(
                (other for other in similar if len(tokens & other) >= 0.8 * len(tokens | other)),
                tokens,
            )
            similar.setdefault(group, []).append(name)
        plugins = _plugins(fd) if binding.manifest.roots[root] == "vault" else []
        delta = {}
        if previous is not None:
            prior = decode_document(_read_manifest(previous), as_json=True)
            if not isinstance(prior, dict):
                raise ValueError("Invalid previous report.")
            before = prior.get("items")
            if prior.get("scope") != scope or not isinstance(before, dict):
                raise ValueError("Prior inventory scope changed.")
            if any(
                not isinstance(key, str)
                or not key
                or PurePosixPath(key).is_absolute()
                or ".." in PurePosixPath(key).parts
                or _sensitive(key)
                or "\\" in key
                or ":" in key
                or any(part.casefold() in _PRIVATE for part in PurePosixPath(key).parts)
                for key in before
            ):
                raise ValueError("Invalid previous inventory key.")
            delta = {
                "new": sorted(names - before.keys()),
                "missing": sorted(before.keys() - names),
                "changed": sorted(k for k in names & before.keys() if items[k] != before[k]),
            }
        return {
            "schema_version": 1,
            "scope": scope,
            "owners": owners,
            "policy_conflicts": sorted(set(conflicts)),
            "employees": sorted(
                a.employee for a in binding.manifest.projects[project].assignments.values()
            ),
            "items": items,
            "plugins": plugins,
            "repositories": repos,
            "sensitive_names": sensitive,
            "excluded_or_unknown": excluded,
            "unknown_reads": unknown,
            "duplicates": [v for v in exact.values() if len(v) > 1],
            "possible_duplicates": [
                v for k, v in similar.items() if k and len({items[n]["sha256"] for n in v}) > 1
            ],
            "delta": delta,
        }
