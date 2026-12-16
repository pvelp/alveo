"""Static Astro observation for an owner-selected, immutable set of local inputs."""

import hashlib
import json
import os
import platform
import re
import subprocess
from collections.abc import Callable
from importlib.resources import files as resources
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any

from alveo.bootstrap.discovery import _directory, _discovery_root, _read, _root_path

from . import astro_collections, astro_lock, testbox, web_tools
from .astro_collections import CollectionCheck
from .code_contract import ASTRO_INDEX, _distinct, _scope, _screen, code_path


def _entry(collections: bool = False) -> tuple[str, ...]:
    pins = astro_collections.PINS if collections else []
    return (
        *testbox._CONFINEMENT,
        "--memory=2048m",
        "--memory-swap=2048m",
        "--pids-limit=128",
        "--ulimit=core=0:0",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=384m,mode=1777",
        # The Linux compiler and bundler load native libraries from this temporary tree.
        "--tmpfs=/opt/alveo:rw,exec,nosuid,nodev,size=640m,mode=0700,uid=65534,gid=65534",
        "--workdir=/tmp",
        "--entrypoint=/usr/local/bin/node",
        web_tools.IMAGE,
        "-e",
        '"use strict";\nconst parserPins = '
        + json.dumps(pins)
        + ";\n"
        + resources(__package__).joinpath("astro_build.cjs").read_text(encoding="utf-8"),
    )


def _sources(
    names: tuple[str, ...], collections: bool, read: Callable[[PurePosixPath, int], bytes]
) -> dict[str, str]:
    if ASTRO_INDEX not in names:
        raise ValueError
    if collections:
        _scope(names, profile="astro")
    else:
        _distinct(names)
    remaining = 256 * 1024
    sources = {}
    for name in sorted(names):
        path = PurePosixPath(name)
        if not collections:
            if (
                not name.startswith("src/")
                or path.suffix not in {".astro", ".css", ".ts", ".js", ".mjs"}
                or "config" in path.stem.lower().split(".")
            ):
                raise ValueError
            code_path(name + ".js" if name.endswith(".astro") else name, profile="web")
        elif "node_modules" in path.parts:
            raise ValueError
        raw = read(path, remaining)
        remaining -= len(raw)
        if remaining < 0:
            raise ValueError
        sources[name] = raw.decode("utf-8")
        _screen(sources[name])
    return sources


def _snapshot(
    root: Path,
    cache: Path,
    names: tuple[str, ...],
    entry: tuple[str, ...],
    checks: CollectionCheck | None = None,
    store_path: Path | None = None,
    *,
    empty: bool = False,
    postimage: dict[str, str] | None = None,
) -> tuple[dict[str, Any], bytes]:
    cpu = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "x64", "amd64": "x64"}.get(
        platform.machine().lower()
    )
    if not cpu:
        raise ValueError("Select an arm64 or x64 Docker host.")
    try:
        root = _root_path(root)
        cache = cache.absolute()
        if cache.anchor != "/" or ".." in cache.parts or cache.is_relative_to(root):
            raise ValueError
        with _discovery_root(root) as project, _directory(None, cache.parts[1:]) as store:
            project_info, store_info = os.fstat(project), os.fstat(store)
            manifest = _read(project, PurePosixPath("package.json"), 128 * 1024)
            lock = _read(project, PurePosixPath("package-lock.json"), 1024 * 1024)
            package, locked, selected = astro_lock.inventory(manifest, lock, cpu)
            # The assignment owns the source hashes for each revision. Its separate
            # inventory digest stays fixed across proposals, repair and integration.
            if postimage is None:
                sources = _sources(
                    names, checks is not None, lambda path, size: _read(project, path, size)
                )
            else:
                if not isinstance(checks, CollectionCheck):
                    raise ValueError
                checks = CollectionCheck.model_validate(checks.model_dump())
                sources = postimage
            metadata: dict[str, Any] = {}
            extra: dict[str, Any] = {}
            if checks is not None:
                if store_path is None:
                    raise ValueError
                identity, archives = astro_collections.parser(store_path, root)
                metadata = {
                    "collection": checks.model_dump(mode="json"),
                    "builds": ["populated", "empty"],
                    "parser": astro_collections.PINS,
                    "parser_location": identity,
                }
                directories = sorted(
                    {str(PurePosixPath(n).parent) for n in sources if n.endswith(".md")}
                )
                extra = {
                    "parser": archives,
                    "collection": {
                        **metadata["collection"],
                        "directories": directories,
                        "variant": "empty" if empty else "populated",
                    },
                }
            missing, packages = [], []
            header = {
                "package": package,
                "lock": locked,
                "selected": selected,
                "sources": {k: v for k, v in sources.items() if not (empty and k.endswith(".md"))},
                **extra,
                "cpu": cpu,
            }
            payload = bytearray(json.dumps(header, sort_keys=True).encode() + b"\n")
            for path in selected:
                row = locked["packages"][path]
                name = path.split("node_modules/")[-1]
                packages.append(
                    {
                        "path": path,
                        "name": name,
                        "version": row["version"],
                        "integrity": row["integrity"],
                        "url": row["resolved"],
                    }
                )
                try:
                    data = astro_lock.archive(
                        store, row["integrity"], 128 * 1024 * 1024 - len(payload)
                    )
                except FileNotFoundError:
                    missing.append(path)
                    continue
                payload.extend(len(data).to_bytes(4, "big"))
                payload.extend(data)
    except (OSError, ValueError, RecursionError, TypeError):
        raise ValueError(
            "Check the npm v3 lock, exact Astro version, local cache integrity and selected "
            "sources including src/pages/index.astro."
        ) from None
    plan = {
        **metadata,
        "image": web_tools.IMAGE,
        "cpu": cpu,
        "packages": packages,
        "missing": missing,
        "package_sha256": hashlib.sha256(manifest).hexdigest(),
        "lock_sha256": hashlib.sha256(lock).hexdigest(),
        "files": (
            {k: hashlib.sha256(v.encode()).hexdigest() for k, v in sources.items()}
            if postimage is None
            else {}
        ),
        "command_sha256": hashlib.sha256("\0".join(entry).encode()).hexdigest(),
        "locations": [[s.st_dev, s.st_ino] for s in (project_info, store_info)],
    }
    if missing:
        return {**plan, "state": "unavailable"}, b""
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return {**plan, "state": "preview", "digest": digest}, bytes(payload)


def reviewed_inputs(
    root: Path, cache: Path, store: Path, checks: CollectionCheck
) -> dict[str, Any]:
    """Verify the complete local tool inventory without reading project source files."""
    plan, _ = _snapshot(root, cache, (), _entry(True), checks, store, postimage={})
    if plan["missing"]:
        raise ValueError("The reviewed Astro inventory is incomplete.")
    return plan


def run_snapshot(
    root: Path,
    cache: Path,
    store: Path,
    checks: CollectionCheck,
    digest: str,
    sources: dict[str, str],
    current: Callable[[], None],
) -> dict[str, object]:
    """Test only the coordinator's selected bytes against the approved inventory."""
    if not isinstance(digest, str) or not isinstance(sources, dict) or not callable(current):
        raise ValueError("Check the Astro approval and proposed sources.")

    def read(path: PurePosixPath, remaining: int) -> bytes:
        text = sources[str(path)]
        if not isinstance(text, str) or len(text) > remaining:
            raise ValueError
        return text.encode()

    try:
        postimage = _sources(tuple(sources), True, read)
    except (ValueError, KeyError, TypeError):
        raise ValueError("Check the selected Astro sources and Markdown fixtures.") from None

    def guard() -> None:
        current()
        if postimage != sources:
            raise ValueError

    result = _observe(root, cache, (), digest, checks, store, postimage, guard)
    if result["state"] == "passed":
        return {"status": "passed", "tests": 2}
    return {"status": "failed", "tests": int(result["variant"] == "empty")}


def check(
    root: Path,
    cache: Path,
    names: tuple[str, ...],
    approval: str | None,
    *,
    checks: CollectionCheck | None = None,
    store: Path | None = None,
) -> dict[str, Any]:
    """Preview locally. Recheck inputs around Docker create, start and cleanup."""
    if (checks is None) != (store is None):
        raise ValueError("Select collection assertions and the web store together.")
    return _observe(root, cache, names, approval, checks, store)


def _observe(
    root: Path,
    cache: Path,
    names: tuple[str, ...],
    approval: str | None,
    checks: CollectionCheck | None,
    store: Path | None,
    postimage: dict[str, str] | None = None,
    guard: Callable[[], None] | None = None,
) -> dict[str, Any]:
    entry = _entry(checks is not None)

    def snapshot(*, empty: bool = False) -> tuple[dict[str, Any], bytes]:
        fresh = _entry(checks is not None)
        return _snapshot(root, cache, names, fresh, checks, store, empty=empty, postimage=postimage)

    plan, payload = _snapshot(root, cache, names, entry, checks, store, postimage=postimage)
    if approval is None:
        return plan
    if approval != plan.get("digest"):
        raise ValueError("The Astro plan changed or packages are unavailable. Preview again.")

    def current() -> None:
        if guard:
            guard()
        if snapshot()[0] != plan:
            raise ValueError

    def build(data: bytes) -> int:
        with TemporaryDirectory(dir="/tmp") as directory:
            result = testbox._container(Path(directory), data, current, entry, 150)
        if not isinstance(result, bytes):
            raise ValueError
        if result == b"failed\n":
            return 0
        match = re.fullmatch(rb"passed ([1-9][0-9]{0,2})\n", result)
        if not match or int(match[1]) > 512:
            raise ValueError
        return int(match[1])

    try:
        if guard:
            guard()
        target = b"linux/arm64\n" if plan["cpu"] == "arm64" else b"linux/amd64\n"
        if web_tools._docker(
            "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", timeout=10
        ) != (0, target, b""):
            raise ValueError
        pages = build(payload)
        if not pages:
            return {
                "state": "failed",
                "digest": approval,
                **({"variant": "populated"} if checks else {}),
            }
        result: dict[str, Any] = {"state": "passed", "digest": approval, "pages": pages}
        if checks is not None:
            del payload
            fresh, blank = snapshot(empty=True)
            if fresh != plan:
                raise ValueError
            empty_pages = build(blank)
            if not empty_pages:
                return {"state": "failed", "digest": approval, "variant": "empty"}
            result["empty_pages"] = empty_pages
        return result
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        raise ValueError(
            "Unable to verify Docker, offline npm installation, inputs, build or cleanup. "
            "Check the pinned local image and preview again."
        ) from None
