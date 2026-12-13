"""Private, local Workspace registrations for a cooperating owner CLI."""

import fcntl
import hashlib
import os
import secrets
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from alveo.bootstrap.discovery import _directory
from alveo.config.models import StableId
from alveo.storage import StorageError, StorageLocation, owner_storage_location
from alveo.storage._atomic import rename_no_replace

_ID = TypeAdapter(StableId)
_MAX_BYTES = 1024 * 1024


def _name(workspace_id: str) -> str:
    try:
        _ID.validate_python(workspace_id, strict=True)
    except ValidationError:
        raise StorageError("Select a valid Workspace ID.") from None
    return f"workspace-{workspace_id}.binding"


def _encode(workspace_id: str, data: bytes) -> bytes:
    digest = hashlib.sha256(data).hexdigest()
    header = f"ALVEO-WORKSPACE/1 {workspace_id} {digest}\n".encode("ascii")
    return header + data


@contextmanager
def _store_dir(store: Path, expected: StorageLocation | None = None) -> Iterator[int]:
    """Pin the selected directory. Every writer uses the same inode as its lock."""
    absolute = store.absolute()
    if absolute.anchor != "/" or ".." in absolute.parts:
        raise StorageError("Select a private local Workspace store.")
    try:
        location = owner_storage_location(absolute)
        if expected is not None and location != expected:
            raise StorageError("The reviewed Workspace store changed.")
        with _directory(None, absolute.parts[1:]) as fd:
            if expected is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            info = os.fstat(fd)
            if (
                (info.st_dev, info.st_ino) != location[1]
                or info.st_uid != os.geteuid()
                or info.st_mode & 0o077
            ):
                raise StorageError("The private Workspace store changed.")
            yield fd
    except OSError:
        raise StorageError("Cannot safely access the private Workspace store.") from None


def _read(fd: int, name: str, workspace_id: str) -> bytes | None:
    try:
        child = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
    except FileNotFoundError:
        return None
    with os.fdopen(child, "rb") as stream:
        info = os.fstat(child)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or info.st_size > _MAX_BYTES + 256
        ):
            raise StorageError("Expected a bounded, private Workspace binding file.")
        raw = stream.read(_MAX_BYTES + 257)
        if info.st_ctime_ns != os.fstat(child).st_ctime_ns or len(raw) != info.st_size:
            raise StorageError("Workspace binding changed while reading. Retry.")
    _, separator, data = raw.partition(b"\n")
    if not separator or len(data) > _MAX_BYTES or raw != _encode(workspace_id, data):
        raise StorageError("Unrecognized or damaged Workspace binding. Preserve it for review.")
    return data


@contextmanager
def lock_workspace_snapshot(store: Path) -> Iterator[StorageLocation]:
    """Serialize a reviewed journal append with binding replacement without lock inversion."""
    location = owner_storage_location(store)
    with _store_dir(store) as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            raise StorageError("Workspace update in progress. Retry the run preview.") from None
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != location[1]:
            raise StorageError("The reviewed Workspace store changed.")
        yield location


def read_binding(store: Path, workspace_id: str) -> bytes | None:
    """Load verified bytes without creating store contents or selecting another Workspace."""
    name = _name(workspace_id)
    with _store_dir(store) as fd:
        return _read(fd, name, workspace_id)


def write_binding(
    store: Path,
    workspace_id: str,
    expected: bytes | None,
    desired: bytes,
    *,
    expected_location: StorageLocation,
    verify_current: Callable[[], None] | None = None,
) -> None:
    """Publish a reviewed binding in an owner-provisioned, exclusively managed store."""
    name = _name(workspace_id)
    if len(desired) > _MAX_BYTES:
        raise StorageError("The Workspace binding exceeds its size limit.")

    def revalidate() -> None:
        if verify_current is not None:
            verify_current()
        if owner_storage_location(store) != expected_location:
            raise StorageError("The reviewed Workspace store changed.")

    with _store_dir(store, expected_location) as fd:
        current = _read(fd, name, workspace_id)
        if current == desired:
            revalidate()
            os.fsync(fd)
            return
        if current != expected:
            raise StorageError("Workspace binding changed after preview. Review the current map.")
        staged = f".workspace-{secrets.token_hex(16)}.tmp"
        writer = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
        try:
            with os.fdopen(writer, "wb") as stream:
                stream.write(_encode(workspace_id, desired))
                stream.flush()
                os.fsync(stream.fileno())
            revalidate()
            if current is None:
                rename_no_replace(fd, staged, fd, name)
            else:
                if _read(fd, name, workspace_id) != expected:
                    raise StorageError("Workspace binding changed during apply.")
                os.replace(staged, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(staged, dir_fd=fd)
