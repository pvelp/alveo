"""Rebuild an owner-only list of Workspace identities from private bindings."""

import os
from pathlib import Path
from typing import Literal, TypedDict

from alveo.bootstrap._workspace_store import _store_dir, lock_workspace_snapshot
from alveo.bootstrap.workspace import export_workspace, show_workspace
from alveo.storage import owner_storage_location

_MAX_ENTRIES = 4096
_MAX_BINDINGS = 128


class WorkspaceStatus(TypedDict):
    workspace_id: str
    status: Literal["current", "needs-review"]


class WorkspaceList(TypedDict):
    complete: bool
    workspaces: list[WorkspaceStatus]


def _candidates(fd: int) -> tuple[list[str], bool]:
    candidates: list[str] = []
    complete = True
    with os.scandir(fd) as entries:
        for index, entry in enumerate(entries):
            if index >= _MAX_ENTRIES:
                return candidates, False
            # Case-insensitive hosts can still resolve a binding after a case-only rename.
            name = entry.name.casefold()
            if not name.startswith("workspace-") or not name.endswith(".binding"):
                continue
            if len(candidates) >= _MAX_BINDINGS:
                return candidates, False
            if entry.name != name or not entry.is_file(follow_symlinks=False):
                complete = False
                continue
            candidates.append(name.removeprefix("workspace-").removesuffix(".binding"))
    return candidates, complete


def _status(store: Path, identifier: str) -> WorkspaceStatus:
    try:
        show_workspace(store, identifier)
    except (OSError, ValueError):
        # An offline root can still have a valid declaration. Verify its envelope,
        # canonical bytes, ID and store before disclosing anything from the filename.
        export_workspace(store, identifier)
        return {"workspace_id": identifier, "status": "needs-review"}
    return {"workspace_id": identifier, "status": "current"}


def list_workspaces(store: Path) -> WorkspaceList:
    """Check all visible bindings without creating state or selecting a default."""
    rows: list[WorkspaceStatus] = []
    try:
        with lock_workspace_snapshot(store) as location, _store_dir(store) as fd:
            initial = os.fstat(fd)
            if (initial.st_dev, initial.st_ino) != location[1]:
                return {"complete": False, "workspaces": []}
            candidates, complete = _candidates(fd)
            for identifier in sorted(candidates):
                try:
                    rows.append(_status(store, identifier))
                except (OSError, ValueError):
                    complete = False
            if (
                initial.st_ctime_ns != os.fstat(fd).st_ctime_ns
                or owner_storage_location(store) != location
            ):
                return {"complete": False, "workspaces": []}
    except (OSError, ValueError):
        return {"complete": False, "workspaces": []}
    return {"complete": complete, "workspaces": rows}
