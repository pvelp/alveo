"""Compile one explicit behavior to a reviewable test and a fixed Chromium scenario."""

import hashlib
import json
import os
import secrets
import subprocess
from collections.abc import Callable
from pathlib import Path

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.discovery import _directory, _discovery_root, _root_path
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.storage import StorageLocation, owner_storage_location
from alveo.storage._atomic import rename_no_replace

from . import scenarios, testbox, web_tools
from ._proposal import decode_object
from .code_contract import _screen, read_sources

_CASE = "scenario.pw.json"
_SHOTS = {
    "desktop.png": (1280, 800),
    "desktop-reduced.png": (1280, 800),
    "phone.png": (390, 844),
    "phone-reduced.png": (390, 844),
}


def _describe(step: dict[str, str]) -> str:
    if "url" in step:
        return f"URL is {step['url']}"
    if "visible" in step:
        return f"{step['visible']} is visible"
    if "text" in step:
        return f"{step['text']} contains {step['value']}"
    if "fill" in step:
        return f"Fill {step['fill']} with {step['value']}"
    if "press" in step:
        return f"Press {step['value']} on {step['press']}"
    if "scroll" in step:
        return f"Scroll to {step['scroll']}"
    return f"Click {step['click']}"


def _behavior(raw: bytes) -> list[dict[str, str]]:
    try:
        if len(raw) > 24_000:
            raise ValueError
        case = decode_object(raw.decode())
        actions = case.get("actions", [])
        if case.keys() - {"path", "actions", "expect"} or not isinstance(actions, list):
            raise ValueError
        draft = [{"goto": case.get("path")}, *actions, case.get("expect")]
        steps = scenarios.parse({_CASE: json.dumps(draft, ensure_ascii=False)})[_CASE]
        if not {"url", "visible", "text"}.intersection(steps[-1]) or any(
            not {"fill", "press", "scroll", "click"}.intersection(step) for step in steps[1:-1]
        ):
            raise ValueError
        for step in steps:
            for value in step.values():
                _screen(value)
        return steps
    except (ValueError, RecursionError):
        raise ValueError(
            "Check the behavior path, optional actions and final expectation."
        ) from None


def _snapshot(
    root: Path, paths: tuple[str, ...], profile: str, store: Path
) -> tuple[StorageLocation, tuple[int, int], dict[str, str]]:
    location = owner_storage_location(store)
    with _discovery_root(root) as fd:
        info = os.fstat(fd)
        identity = info.st_dev, info.st_ino
        store_ancestry = _ancestor_ids(location[0]) | {location[1]}
        if identity in store_ancestry or location[1] in _ancestor_ids(root):
            raise ValueError("Keep the private store separate from the project.")
        files = read_sources(fd, paths, (), profile=profile)
    return location, identity, files


def _frames(raw: bytes) -> dict[str, bytes]:
    """Accept only four size-framed, viewport-sized PNGs from the fixed browser."""
    frames = {}
    for name, (width, height) in _SHOTS.items():
        size = int.from_bytes(raw[:4], "big")
        image, raw = raw[4 : 4 + size], raw[4 + size :]
        if (
            size > 5 * width * height
            or len(image) != size
            or not image.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            or image[16:24] != width.to_bytes(4, "big") + height.to_bytes(4, "big")
            or not image.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")
        ):
            raise ValueError
        frames[name] = image
    if raw:
        raise ValueError
    return frames


def _publish(
    location: StorageLocation,
    target: str,
    frames: dict[str, bytes],
    current: Callable[[], None],
) -> None:
    """Publish a complete private set atomically. Never replace an earlier observation."""
    with _store_dir(location[0], location) as fd:
        staged = ".visual-" + secrets.token_hex(16)
        os.mkdir(staged, 0o700, dir_fd=fd)
        with _directory(fd, (staged,)) as parent:
            written = []
            try:
                for name, data in frames.items():
                    child = os.open(
                        name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=parent
                    )
                    written.append(name)
                    with os.fdopen(child, "wb") as stream:
                        stream.write(data)
                        stream.flush()
                        os.fsync(stream.fileno())
                os.fsync(parent)
                current()
                rename_no_replace(fd, staged, fd, target)
            except BaseException:
                for name in written:
                    os.unlink(name, dir_fd=parent)
                os.rmdir(staged, dir_fd=fd)
                raise
            os.fsync(fd)


def check(
    raw: bytes,
    root: Path,
    paths: tuple[str, ...],
    profile: str,
    store: Path | None,
    screenshots: bool,
    approval: str | None,
) -> dict[str, object]:
    if profile not in ("web", *web_tools.FRONTENDS):
        raise ValueError("Choose web, react or next.")
    steps = _behavior(raw)
    draft: dict[str, object] = {
        "test": {
            "given": "Open " + steps[0]["goto"],
            "when": [_describe(step) for step in steps[1:-1]],
            "then": _describe(steps[-1]),
        },
        _CASE: steps,
    }
    if not paths and store is None and not screenshots and approval is None:
        return {"state": "draft", **draft}
    if not paths or store is None:
        raise ValueError("Supply --file and --store to preview a browser run.")
    if any(name.endswith(".pw.json") for name in paths):
        raise ValueError("Supply the expected behavior on stdin and select only site sources.")
    root = _root_path(root)
    location, identity, files = _snapshot(root, paths, profile, store)
    if profile == "web":
        assets = {name: content.encode() for name, content in files.items()}
        testbox._validate_assets(assets)
    plan = {
        **draft,
        "profile": profile,
        "root": str(root),
        "identity": identity,
        "store": str(location[0]),
        "store_identity": location[1],
        "files": {name: hashlib.sha256(data.encode()).hexdigest() for name, data in files.items()},
        "screenshots": screenshots,
        "browser": web_tools.BROWSER,
        "command_sha256": hashlib.sha256(
            "\0".join(testbox._frontend_command("browser", capture=screenshots)).encode()
        ).hexdigest(),
    }
    if profile != "web":
        plan["build"] = testbox.profile_identity(profile)
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    if approval is None:
        return {"state": "preview", "digest": digest, **plan}
    if approval != digest:
        raise ValueError(
            "Stale approval. Review the current behavior, sources and capture setting."
        )

    def current() -> None:
        if _snapshot(root, paths, profile, store) != (location, identity, files):
            raise ValueError("The reviewed site or private store changed.")

    directory = "visual-" + digest
    if screenshots and os.path.lexists(location[0] / directory):
        raise ValueError(
            "Private screenshots already exist. Preserve or move them before retrying."
        )
    try:
        if profile != "web":
            testbox.preflight(profile, store=store, expected=location)
            output = testbox._phase(
                profile, {"profile": profile, "files": files}, store, current, location
            )
            if output.strip() == b"failed":
                return {"state": "failed", "tests": 0}
            assets = testbox._assets(output)
        elif not web_tools._present(web_tools.BROWSER):
            raise ValueError
        result = testbox.run_browser(
            assets,
            {_CASE: steps},
            store=store,
            current=current,
            expected=location,
            save=(lambda data: _publish(location, directory, _frames(data), current))
            if screenshots
            else None,
        )
        current()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        raise ValueError(
            "Cannot verify the offline check. Review pinned tools, sources and private store."
        ) from None
    report = {"state": result["status"], "tests": result["tests"]}
    if screenshots and result["status"] == "passed":
        report["directory"] = str(location[0] / directory)
    return report
