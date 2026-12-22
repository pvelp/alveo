"""Plan journal creation and optional pinned engines without touching the checkout."""

import hashlib
import os
from pathlib import Path
from typing import Literal

from alveo.bootstrap.discovery import _directory
from alveo.bootstrap.project import _identity, _json_bytes
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.providers.runtimes import testbox, web_tools
from alveo.storage import StorageLocation, owner_storage_location

type Profile = Literal["unittest", "web", "react", "next"]


class ToolInspectionError(ValueError):
    """The journal is usable, but we cannot offer a verified environment."""


def default_store(root: Path) -> Path:
    return Path.home() / (".alveo-chat-" + hashlib.sha256(os.fsencode(root)).hexdigest()[:20])


def _inspection_notice(profile: Profile, location: StorageLocation | None) -> str:
    # Inventory checks both the cache and Docker. Isolate a cache failure locally
    # without retrying Docker or exposing provider exceptions and private paths.
    if profile != "unittest":
        try:
            packages = web_tools.packages(profile)
            if profile in web_tools.FRONTENDS:
                packages += web_tools.packages("browser")
        except (ValueError, OSError):
            return (
                "Check the supported architecture and pinned package manifest, then preview again."
            )
        try:
            if location:
                web_tools._cached(location, packages)
        except (ValueError, OSError):
            return (
                "The private tool cache could not be verified. "
                "Review the pinned archives before previewing again."
            )
    return "Check local Docker and the pinned image architecture, then preview again."


def _tools(profile: Profile | None, location: StorageLocation | None) -> dict[str, object]:
    if not profile:
        return {}
    git = Path("/usr/bin/git")
    try:
        usable = git.is_file() and os.access(git, os.X_OK)
    except OSError:
        usable = False
    if not usable:
        raise ToolInspectionError(
            "System Git is unavailable. Check Git and preview again "
            "or start without a code profile."
        )
    try:
        if profile == "unittest":
            return {"image": testbox._IMAGE, "pull": not web_tools._present(testbox._IMAGE)}
        return web_tools.inventory(profile, location)[0]
    except (ValueError, OSError):
        raise ToolInspectionError(_inspection_notice(profile, location)) from None


def environment(
    root: Path, store: Path, profile: Profile | None, approval: str | None = None
) -> dict[str, object]:
    if not store.is_absolute() or ".." in store.parts or not store.name:
        raise ValueError("Select an absolute private journal path.")
    root = root.resolve(strict=True)
    if store.is_relative_to(root) or root.is_relative_to(store):
        raise ValueError("Keep the journal separate from the project.")
    with _directory(None, store.parent.parts[1:]) as parent:
        parent_id = _identity(parent)
        location = owner_storage_location(store) if os.path.lexists(store) else None
        info = root.stat()
        if (info.st_dev, info.st_ino) in _ancestor_ids(store):
            raise ValueError("Keep the journal outside the project.")
        tools = _tools(profile, location)
        plan = {
            "store": str(store),
            "parent": parent_id,
            "identity": location[1] if location else None,
            "operation": "reuse" if location else "create",
            "profile": profile,
            "command": testbox.profile_identity(profile) if profile else None,
            "tools": tools,
        }
        digest = hashlib.sha256(
            _json_bytes([str(root), info.st_dev, info.st_ino, plan])
        ).hexdigest()
        if approval is None:
            return {**plan, "digest": digest, "prepared": False}
        if approval != digest:
            raise ValueError("The journal or tools changed. Preview startup again.")
        if not location:
            os.mkdir(store.name, mode=0o700, dir_fd=parent)
            os.fsync(parent)
            with _directory(parent, (store.name,)) as child:
                location = (store, _identity(child))
        if owner_storage_location(store) != location:
            raise ValueError("The private journal changed.")
    try:
        if profile == "unittest":
            if tools["pull"]:
                web_tools._pull(testbox._IMAGE)
        elif profile and (tools["pull"] or tools.get("browser_pull") or tools["download"]):
            actual = web_tools.provision(root, store, None, profile)
            if (
                any(actual.get(key) != value for key, value in tools.items())
                or actual.get("identity") != location[1]
            ):
                raise ToolInspectionError("The download plan changed. Preview startup again.")
            if actual["state"] == "preview":
                web_tools.provision(root, store, str(actual["digest"]), profile)
        # A ready Python inventory already performed the exact pinned image
        # inspection. Recheck after any writes and always reverify web archives.
        if profile and (profile != "unittest" or tools["pull"] or plan["operation"] == "create"):
            testbox.preflight(profile, store=store, expected=location)
    except ToolInspectionError:
        raise
    except (ValueError, OSError):
        raise ValueError(
            "Runner preparation could not be verified. Check the journal and local tools. "
            "For offline setup, preview again without a test runner."
        ) from None
    return {**plan, "digest": digest, "identity": location[1], "prepared": True}


def preparation(
    env: dict[str, object],
    stack: dict[str, object],
    notice: str | None,
) -> dict[str, object]:
    """Explain exactly what setup will prepare. A journal alone is never a runner."""
    tools = env["tools"]
    assert isinstance(tools, dict)
    downloads = len(tools.get("download", ())) + sum(
        bool(tools.get(key)) for key in ("pull", "browser_pull")
    )
    if env["profile"]:
        if env["prepared"]:
            state, detail = "ready", "Runner preflight passed. Project tests have not run."
        elif downloads:
            state = "download-required"
            detail = (
                "Review the pinned downloads before setup. "
                "To stay offline, preview again without a test runner."
            )
        else:
            state, detail = "reuse", "Local tools available. Setup will verify them."
    elif not notice:
        state, detail = "skipped", "No test tools requested."
    else:
        state = str(stack["state"])
        if state == "detected":
            state = (
                "unavailable"
                if stack["profile"] in ("unittest", "web", "react", "next")
                else "native-only"
            )
        detail = notice
    return {
        "state": state,
        "detail": detail,
        "recovery": {
            "unavailable": "continue-without-runner",
            "download-required": "review-pinned-downloads",
            "reuse": "verify-local",
        }.get(state),
        "offline_override": {"profile": None} if state == "download-required" else None,
        "profile": env["profile"],
        "prerequisites": ["Git", "local Docker"]
        if env["profile"] or state == "unavailable"
        else [],
        "downloads": downloads if not env["prepared"] else 0,
        "suggested_checks": stack["checks"],
        "runner_ready": state == "ready",
        "tests_run": False,
    }
