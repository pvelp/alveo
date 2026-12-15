"""Publish only the separately reviewed project Skill, without replacing user assets."""

import fcntl
import hashlib
import hmac
import os
from contextlib import ExitStack
from pathlib import Path

from alveo.bootstrap.agent import chat_skill
from alveo.bootstrap.discovery import _discovery_root, _root_path
from alveo.bootstrap.project import (
    BootstrapError,
    _identity,
    _json_bytes,
    _open_managed,
    _publish_registration,
    _read_managed_file,
    _require_managed_owner,
)

_DIRECTORIES = (".agents", "skills", "alveo")
_FILE = "SKILL.md"


def skill_connection(root: Path, approval: str | None) -> dict[str, object]:
    root = _root_path(root)
    content = chat_skill()
    with _discovery_root(root) as project, ExitStack() as stack:
        fcntl.flock(project, fcntl.LOCK_EX)
        parent = project
        identities = [_identity(project)]
        for name in _DIRECTORIES:
            directory = _open_managed(parent, name)
            if directory is None:
                break
            stack.callback(os.close, directory)
            _require_managed_owner(directory)
            identities.append(_identity(directory))
            parent = directory
        remaining = _DIRECTORIES[len(identities) - 1 :]
        existing = None
        if not remaining:
            if set(os.listdir(parent)) - {_FILE}:
                raise BootstrapError("The existing Skill directory contains other files.")
            existing, _ = _read_managed_file(parent, _FILE)
            if existing is not None and existing != content:
                raise BootstrapError(
                    "The existing ALVEO Skill differs. The file was preserved. "
                    "Compare .agents/skills/alveo/SKILL.md with alveo start --guide. "
                    "To continue with an existing chat team, use the original project and "
                    "private journal with alveo team resume --root ROOT --store STORE --json. "
                    "For Spec Kit, add --feature FEATURE for the selected feature."
                )
        plan = {
            "root": str(root),
            "path": "/".join((*_DIRECTORIES, _FILE)),
            "content": content.decode("utf-8"),
            "operation": "create" if existing is None else "unchanged",
        }
        digest = hashlib.sha256(_json_bytes([identities, plan])).hexdigest()
        changed = False
        if approval is not None:
            if not approval.isascii() or not hmac.compare_digest(digest, approval):
                raise BootstrapError("Approval does not match the current Skill preview.")
            if existing is None:
                for name in remaining:
                    os.mkdir(name, mode=0o700, dir_fd=parent)
                    os.fsync(parent)
                    child = _open_managed(parent, name)
                    if child is None:
                        raise BootstrapError("Skill directory changed during installation.")
                    stack.callback(os.close, child)
                    _require_managed_owner(child)
                    parent = child
                changed = _publish_registration(parent, content, name=_FILE)
        return {**plan, "digest": digest, "changed": changed}
