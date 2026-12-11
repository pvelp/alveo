"""Preview and archive the product-owned registration during detach."""

import hashlib
import hmac
import os
from dataclasses import astuple, dataclass
from pathlib import Path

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
    _read_managed_file,
    _registration_content,
    _require_managed_owner,
    _resolve_root,
)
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
                if data != _registration_content(manifest, provider, observed):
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
