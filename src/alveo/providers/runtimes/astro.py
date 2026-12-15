"""Static Astro observation for an owner-selected, immutable set of local inputs."""

import hashlib
import json
import os
import platform
import re
import subprocess
from importlib.resources import files as resources
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any

from alveo.bootstrap.discovery import _directory, _discovery_root, _read, _root_path

from . import astro_lock, testbox, web_tools
from .code_contract import _distinct, _screen, code_path


def _entry() -> tuple[str, ...]:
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
        resources(__package__).joinpath("astro_build.cjs").read_text(encoding="utf-8"),
    )


def _sources(fd: int, names: tuple[str, ...]) -> dict[str, str]:
    _distinct(names)
    if "src/pages/index.astro" not in names:
        raise ValueError
    remaining = 256 * 1024
    sources = {}
    for name in sorted(names):
        path = PurePosixPath(name)
        if (
            not name.startswith("src/")
            or path.suffix not in {".astro", ".css", ".ts", ".js", ".mjs"}
            or "config" in path.stem.lower().split(".")
        ):
            raise ValueError
        # Apply the same portable path, dot-component and credential screening to Astro stems.
        code_path(
            name.removesuffix(".astro") + ".js" if name.endswith(".astro") else name, profile="web"
        )
        raw = _read(fd, path, remaining)
        remaining -= len(raw)
        sources[name] = raw.decode("utf-8")
        _screen(sources[name])
    return sources


def _snapshot(
    root: Path, cache: Path, names: tuple[str, ...], entry: tuple[str, ...]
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
            sources = _sources(project, names)
            missing, packages = [], []
            header = {
                "package": package,
                "lock": locked,
                "selected": selected,
                "sources": sources,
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
        "image": web_tools.IMAGE,
        "cpu": cpu,
        "packages": packages,
        "missing": missing,
        "package_sha256": hashlib.sha256(manifest).hexdigest(),
        "lock_sha256": hashlib.sha256(lock).hexdigest(),
        "files": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in sources.items()},
        "command_sha256": hashlib.sha256("\0".join(entry).encode()).hexdigest(),
        "locations": [[s.st_dev, s.st_ino] for s in (project_info, store_info)],
    }
    if missing:
        return {**plan, "state": "unavailable"}, b""
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return {**plan, "state": "preview", "digest": digest}, bytes(payload)


def check(root: Path, cache: Path, names: tuple[str, ...], approval: str | None) -> dict[str, Any]:
    """Preview locally. Recheck inputs around Docker create, start and cleanup."""
    entry = _entry()
    plan, payload = _snapshot(root, cache, names, entry)
    if approval is None:
        return plan
    if approval != plan.get("digest"):
        raise ValueError("The Astro plan changed or packages are unavailable. Preview again.")

    def current() -> None:
        if _snapshot(root, cache, names, _entry())[0] != plan:
            raise ValueError

    try:
        target = b"linux/arm64\n" if plan["cpu"] == "arm64" else b"linux/amd64\n"
        if web_tools._docker(
            "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", timeout=10
        ) != (0, target, b""):
            raise ValueError
        with TemporaryDirectory(dir="/tmp") as directory:
            result = testbox._container(Path(directory), payload, current, entry, 150)
        if result == b"failed\n":
            return {"state": "failed", "digest": approval}
        match = re.fullmatch(rb"passed ([1-9][0-9]{0,2})\n", result)
        if not match or int(match[1]) > 512:
            raise ValueError
        return {"state": "passed", "digest": approval, "pages": int(match[1])}
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        raise ValueError(
            "Unable to verify Docker, offline npm installation, inputs, build or cleanup. "
            "Check the pinned local image and preview again."
        ) from None
