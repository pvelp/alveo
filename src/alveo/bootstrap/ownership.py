"""Preview and archive the product-owned registration during detach."""

import hashlib
import hmac
import os
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import Literal

from alveo.bootstrap.project import (
    _DIRECTORY,
    _PROJECT,
    BootstrapError,
    _decode_registration,
    _identity,
    _json_bytes,
    _lock_project,
    _open_managed,
    _project_root,
    _publish_registration,
    _read_managed_file,
    _registration_content,
    _require_managed_owner,
    _resolve_root,
    _stored_lock,
)
from alveo.config.models import ConfigModel
from alveo.storage._atomic import rename_no_replace


@dataclass(frozen=True)
class _Record:
    device: int
    inode: int
    changed_at_ns: int
    sha256: str

    def same_archived_file(self, record: "_Record | None") -> bool:
        return record is not None and (self.device, self.inode, self.sha256) == (
            record.device,
            record.inode,
            record.sha256,
        )


@dataclass(frozen=True)
class DetachPlan:
    """The exact registration generation and archive path approved by an owner."""

    root: Path
    root_identity: tuple[int, int]
    managed_identity: tuple[int, int] | None
    record: _Record | None

    @property
    def archive(self) -> str:
        if self.record is None:
            raise BootstrapError("No registration needs to be detached.")
        key = hashlib.sha256(_json_bytes(astuple(self.record))).hexdigest()
        return f"project.detached-{key}.json"

    def to_dict(self) -> dict[str, object]:
        changes = []
        if self.record is not None:
            changes.append(
                {
                    "operation": "archive",
                    "source": f"{_DIRECTORY}/{_PROJECT}",
                    "destination": f"{_DIRECTORY}/{self.archive}",
                    "sha256": self.record.sha256,
                }
            )
        result = {"root": str(self.root), "changes": changes}
        digest = hashlib.sha256(
            _json_bytes(
                {
                    **result,
                    "root_identity": self.root_identity,
                    "managed_identity": self.managed_identity,
                    "record": astuple(self.record) if self.record is not None else None,
                }
            )
        ).hexdigest()
        return {**result, "digest": digest}


def _read_record(directory: int, name: str) -> tuple[_Record | None, bytes]:
    data, version = _read_managed_file(directory, name, private=True)
    if data is None or version is None:
        return None, b""
    return _Record(*version, hashlib.sha256(data).hexdigest()), data


def compile_detach(root: Path) -> DetachPlan:
    """Build a read-only plan for an owned registration, preserving conflicting files."""
    root = _resolve_root(root)
    with _project_root(root) as root_fd:
        root_identity = _identity(root_fd)
        managed_fd = _open_managed(root_fd)
        if managed_fd is None:
            return DetachPlan(root, root_identity, None, None)
        try:
            _require_managed_owner(managed_fd)
            record, data = _read_record(managed_fd, _PROJECT)
            if record is not None:
                manifest, provider, observed = _decode_registration(data)
                if data != _registration_content(
                    manifest, provider, observed, lock=_stored_lock(data)
                ):
                    raise BootstrapError("The managed registration was modified and was preserved.")
            return DetachPlan(root, root_identity, _identity(managed_fd), record)
        finally:
            os.close(managed_fd)


def _archive(managed_fd: int, plan: DetachPlan, record: _Record) -> None:
    try:
        rename_no_replace(managed_fd, _PROJECT, managed_fd, plan.archive)
    except FileExistsError:
        raise BootstrapError(
            "The detach archive already exists. Both files were preserved."
        ) from None
    try:
        archived, _ = _read_record(managed_fd, plan.archive)
        if not record.same_archived_file(archived):
            raise BootstrapError("The registration changed during detach.")
    except (OSError, BootstrapError):
        try:
            rename_no_replace(managed_fd, plan.archive, managed_fd, _PROJECT)
        except OSError as exc:
            raise BootstrapError("Detach needs owner review. The archive was preserved.") from exc
        os.fsync(managed_fd)
        raise
    os.fsync(managed_fd)


def apply_detach(plan: DetachPlan, reviewed_digest: str) -> bool:
    """Archive an exactly reviewed registration and preserve user and provider data."""
    record = plan.record
    if record is None:
        return False
    if not reviewed_digest.isascii() or not hmac.compare_digest(
        str(plan.to_dict()["digest"]), reviewed_digest
    ):
        raise BootstrapError("Approval does not match the current detach plan.")
    with _lock_project(plan.root) as root_fd:
        if _identity(root_fd) != plan.root_identity:
            raise BootstrapError("Project root changed after detach preview.")
        managed_fd = _open_managed(root_fd)
        if managed_fd is None:
            raise BootstrapError("Managed directory changed after detach preview.")
        try:
            _require_managed_owner(managed_fd)
            if _identity(managed_fd) != plan.managed_identity:
                raise BootstrapError("Managed directory changed after detach preview.")
            current, _ = _read_record(managed_fd, _PROJECT)
            if current is None:
                saved, _ = _read_record(managed_fd, plan.archive)
                if record.same_archived_file(saved):
                    os.fsync(managed_fd)
                    return False
            if current != record:
                raise BootstrapError("Registration changed after detach preview.")
            _archive(managed_fd, plan, record)
            return True
        finally:
            os.close(managed_fd)


type InstructionPath = Literal["AGENTS.md", "CLAUDE.md"]
type InstructionAction = Literal["add", "remove"]
_BLOCK = """
<!-- ALVEO:BEGIN v1 -->
Check `alveo status` in the project root before starting work.
Respect the registered provider and obtain approval before changing project scope.
<!-- ALVEO:END v1 -->
"""


def _instruction_change(data: bytes, action: InstructionAction) -> tuple[int, str, str] | None:
    if b"\0" in data:
        raise BootstrapError("Instructions must be UTF-8 text.")
    data.decode("utf-8-sig")
    markers = data.count(b"<!-- ALVEO:")
    crlf = _BLOCK.replace("\n", "\r\n")
    if not markers:
        if action == "remove":
            return None
        return len(data), "", crlf if b"\r\n" in data else _BLOCK
    if markers == 2:
        for block in (crlf, _BLOCK):
            if block.encode() in data:
                if action == "add":
                    return None
                return data.index(block.encode()), block, ""
    raise BootstrapError("Expected an unambiguous managed block state. Instructions preserved.")


class InstructionEdit(ConfigModel):
    """A portable byte edit for a consenting editor. Never includes the surrounding text."""

    schema_version: Literal[1] = 1
    registration_instance: str
    path: InstructionPath
    action: InstructionAction
    byte_offset: int
    before: str
    after: str
    preimage_sha256: str
    postimage_sha256: str

    def apply_to(self, preimage: bytes) -> bytes:
        """Check the exact original bytes and reproduce only the approved block change."""
        if hashlib.sha256(preimage).hexdigest() != self.preimage_sha256:
            raise BootstrapError("The instruction preimage changed.")
        if _instruction_change(preimage, self.action) != (
            self.byte_offset,
            self.before,
            self.after,
        ):
            raise BootstrapError("Unexpected instruction edit.")
        end = self.byte_offset + len(self.before.encode())
        result = preimage[: self.byte_offset] + self.after.encode() + preimage[end:]
        if hashlib.sha256(result).hexdigest() != self.postimage_sha256:
            raise BootstrapError("The proposed instruction postimage changed.")
        return result


def instruction_handoff(
    root: Path,
    target: InstructionPath,
    action: InstructionAction,
    *,
    approved_digest: str | None = None,
) -> dict[str, object]:
    """Preview or publish an immutable edit. Editors retain ownership of instruction files."""
    if target not in ("AGENTS.md", "CLAUDE.md") or action not in ("add", "remove"):
        raise BootstrapError("Unsupported instruction target or action.")
    root = _resolve_root(root)
    with _lock_project(root) as root_fd:
        managed_fd = _open_managed(root_fd)
        if managed_fd is None:
            raise BootstrapError("An active registration is required.")
        try:
            _require_managed_owner(managed_fd)
            record, registration = _read_record(managed_fd, _PROJECT)
            if record is None:
                raise BootstrapError("An active registration is required.")
            _decode_registration(registration)
            data, version = _read_managed_file(root_fd, target)
            if data is None:
                raise BootstrapError("Select an existing project instruction file.")
            change = _instruction_change(data, action)
            if change is None:
                return {"root": str(root), "path": target, "status": "unchanged", "changed": False}
            offset, before, after = change
            postimage = data[:offset] + after.encode() + data[offset + len(before.encode()) :]
            instance = hashlib.sha256(_json_bytes(astuple(record)[:3])).hexdigest()
            edit = InstructionEdit(
                registration_instance=instance,
                path=target,
                action=action,
                byte_offset=offset,
                before=before,
                after=after,
                preimage_sha256=hashlib.sha256(data).hexdigest(),
                postimage_sha256=hashlib.sha256(postimage).hexdigest(),
            )
            payload = edit.model_dump()
            name = f"instructions-{hashlib.sha256(_json_bytes(payload)).hexdigest()}.json"
            preview: dict[str, object] = {
                "root": str(root),
                "edit": payload,
                "handoff": f"{_DIRECTORY}/{name}",
            }
            pin = (preview, _identity(root_fd), _identity(managed_fd), version, record.sha256)
            digest = hashlib.sha256(_json_bytes(pin)).hexdigest()
            preview["digest"] = digest
            if approved_digest is None:
                return preview
            if not approved_digest.isascii() or not hmac.compare_digest(digest, approved_digest):
                raise BootstrapError("Approval does not match the current instruction plan.")
            changed = _publish_registration(managed_fd, _json_bytes(payload), name=name)
            return {**preview, "changed": changed, "status": "awaiting-owner-application"}
        finally:
            os.close(managed_fd)
