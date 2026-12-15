"""Restrict npm v3 inventories to registry releases and a reviewed Linux dependency tree."""

import base64
import hashlib
import re
from pathlib import PurePosixPath
from typing import Any

from alveo.bootstrap.discovery import _read
from alveo.config.loader import decode_document

from .web_tools import Package

_NAME = r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*"
_PATH = re.compile(rf"node_modules/{_NAME}(?:/node_modules/{_NAME}){{0,9}}")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?")
_ROOT = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
_FLAGS = ("dev", "optional", "devOptional", "peer", "hasInstallScript")
_FIELDS = (
    "version",
    "resolved",
    "integrity",
    "dependencies",
    "optionalDependencies",
    "peerDependencies",
    "peerDependenciesMeta",
    "os",
    "cpu",
    "libc",
    *_FLAGS,
)


def _mapping(data: object) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError
    return data


def _deps(data: object) -> dict[str, str]:
    deps = _mapping(data)
    for name, spec in deps.items():
        if (
            len(name) > 214
            or not re.fullmatch(_NAME, name)
            or not isinstance(spec, str)
            or not re.fullmatch(r"[a-zA-Z0-9 ~^.*<>=|+-]{1,256}", spec)
        ):
            raise ValueError
    return deps


def _registry(path: str, package: dict[str, Any]) -> None:
    if (
        len(path) > 512
        or not _PATH.fullmatch(path)
        or any(k in package for k in ("link", "inBundle", "bundledDependencies"))
    ):
        raise ValueError
    name = path.split("node_modules/")[-1]
    version, sri = package.get("version"), package.get("integrity")
    if (
        package.get("name", name) != name
        or not isinstance(version, str)
        or len(version) > 128
        or not _VERSION.fullmatch(version)
        or not isinstance(sri, str)
        or not re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", sri)
        or package.get("resolved") != Package(name, version, sri[7:]).url
    ):
        raise ValueError
    for field in ("os", "cpu", "libc"):
        if field in package and (
            not isinstance(package[field], list)
            or not all(isinstance(s, str) and s.isalnum() for s in package[field])
        ):
            raise ValueError
    for field in ("dependencies", "optionalDependencies", "peerDependencies"):
        _deps(package.get(field, {}))
    if any(field in package and not isinstance(package[field], bool) for field in _FLAGS):
        raise ValueError
    for peer, metadata in _mapping(package.get("peerDependenciesMeta", {})).items():
        if not re.fullmatch(_NAME, peer) or set(_mapping(metadata)) != {"optional"}:
            raise ValueError
        if not isinstance(metadata["optional"], bool):
            raise ValueError


def _selected(packages: dict[str, Any], cpu: str) -> list[str]:
    """Resolve hoisted and nested edges, including platform-specific optional packages."""
    selected: set[str] = set()
    queue = [""]
    while queue:
        path = queue.pop()
        row = packages[path]
        peers = _mapping(row.get("peerDependenciesMeta", {}))
        for field in _ROOT:
            for name, spec in row.get(field, {}).items():
                optional = field == "optionalDependencies" or (
                    field == "peerDependencies"
                    and _mapping(peers.get(name, {})).get("optional") is True
                )
                parent = path
                while True:
                    key = f"{parent}/node_modules/{name}" if parent else f"node_modules/{name}"
                    if key in packages or not parent:
                        break
                    parent = parent.rpartition("/node_modules/")[0]
                dep = packages.get(key)
                if dep is None or any(
                    value not in dep.get(key, [value])
                    for key, value in (("os", "linux"), ("cpu", cpu), ("libc", "glibc"))
                ):
                    if optional:
                        continue
                    raise ValueError
                if _VERSION.fullmatch(spec) and dep["version"] != spec:
                    raise ValueError
                if key not in selected:
                    queue.append(key)
                    selected.add(key)
    return sorted(selected)


def inventory(
    manifest: bytes, lock: bytes, cpu: str
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    project = _mapping(decode_document(manifest, as_json=True))
    doc = _mapping(decode_document(lock, as_json=True))
    packages = _mapping(doc.get("packages"))
    root = _mapping(packages.get(""))
    if (
        type(doc.get("lockfileVersion")) is not int
        or doc["lockfileVersion"] != 3
        or "workspaces" in project
        or "workspaces" in root
        or not 2 <= len(packages) <= 1025
    ):
        raise ValueError
    # Construct a minimal project. Scripts, npm settings and unrelated metadata stay on the host.
    clean: dict[str, Any] = {"private": True, "type": "module"}
    for field in _ROOT:
        declared = _deps(project.get(field, {}))
        if declared != root.get(field, {}):
            raise ValueError
        if declared:
            clean[field] = declared
    overrides = _mapping(project.get("overrides", {}))
    if overrides:
        for name, value in overrides.items():
            if not re.fullmatch(_NAME, name):
                raise ValueError
            _deps(value if isinstance(value, dict) else {name: value})
        clean["overrides"] = overrides
    rows = {"": {k: clean[k] for k in _ROOT if k in clean}}
    for path, entry in packages.items():
        if path:
            row = _mapping(entry)
            _registry(path, row)
            rows[path] = {k: row[k] for k in _FIELDS if k in row}
    astro = rows.get("node_modules/astro")
    if not astro:
        raise ValueError
    declared_astro = [clean[k]["astro"] for k in _ROOT[:2] if "astro" in clean.get(k, {})]
    if declared_astro != [astro["version"]]:
        raise ValueError
    selected = _selected(rows, cpu)
    return clean, {"lockfileVersion": 3, "requires": True, "packages": rows}, selected


def archive(fd: int, integrity: str, remaining: int) -> bytes:
    digest = base64.b64decode(integrity[7:], validate=True)
    key = digest.hex()
    path = PurePosixPath("_cacache/content-v2/sha512", key[:2], key[2:4], key[4:])
    data = _read(fd, path, min(remaining, 64 * 1024 * 1024))
    if not data or hashlib.sha512(data).digest() != digest:
        raise ValueError
    return data
