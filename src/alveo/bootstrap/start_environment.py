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


def default_store(root: Path) -> Path:
    return Path.home() / (".alveo-chat-" + hashlib.sha256(os.fsencode(root)).hexdigest()[:20])


def _tools(profile: Profile | None, location: StorageLocation | None) -> dict[str, object]:
    if not profile:
        return {}
    if not Path("/usr/bin/git").is_file():
        raise ValueError("Install Git or start without a code profile.")
    try:
        if profile == "unittest":
            return {"image": testbox._IMAGE, "pull": not web_tools._present(testbox._IMAGE)}
        return web_tools.inventory(profile, location)[0]
    except (ValueError, OSError) as exc:
        raise ValueError(f"Check local Docker and the approved tool store. {exc}") from None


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
    if profile == "unittest":
        if tools["pull"]:
            web_tools._pull(testbox._IMAGE)
    elif profile:
        actual = web_tools.provision(root, store, None, profile)
        if (
            any(actual.get(key) != value for key, value in tools.items())
            or actual.get("identity") != location[1]
        ):
            raise ValueError("The download plan changed. Preview startup again.")
        if actual["state"] == "preview":
            web_tools.provision(root, store, str(actual["digest"]), profile)
    if profile:
        testbox.preflight(profile, store=store, expected=location)
    return {**plan, "digest": digest, "identity": location[1], "prepared": True}
