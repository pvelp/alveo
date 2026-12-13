"""Private, content-addressed Markdown packets for cooperating local clients."""

import fcntl
import hashlib
import os
import re
import secrets
import stat
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from alveo.bootstrap._workspace_store import _store_dir
from alveo.storage import StorageError, StorageLocation, owner_storage_location
from alveo.storage._atomic import rename_no_replace

_MAX_BYTES = 256 * 1024


def _name(digest: str) -> str:
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise StorageError("Select a valid task packet digest.")
    return f"task-{digest}.md"


def _verify(data: bytes, digest: str) -> None:
    if (
        not isinstance(data, bytes)
        or len(data) > _MAX_BYTES
        or hashlib.sha256(data).hexdigest() != digest
    ):
        raise StorageError("Task packet exceeds its limit or differs from the reviewed bytes.")


def _check_store(store: Path, location: StorageLocation) -> None:
    if owner_storage_location(store) != location:
        raise StorageError("The reviewed task packet store changed.")


@contextmanager
def _locked(
    store: Path, expected: StorageLocation | None, *, write: bool
) -> Iterator[tuple[int, StorageLocation]]:
    location = expected if expected is not None else owner_storage_location(store)
    with _store_dir(store) as fd:
        try:
            fcntl.flock(fd, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            raise StorageError("Task packet store is busy. Retry the operation.") from None
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != location[1]:
            raise StorageError("The reviewed task packet store changed.")
        _check_store(store, location)
        yield fd, location
        _check_store(store, location)


def _read(fd: int, name: str, digest: str) -> tuple[bytes, os.stat_result] | None:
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
            or info.st_size > _MAX_BYTES
        ):
            raise StorageError("Expected a bounded, private task packet file.")
        data = stream.read(_MAX_BYTES + 1)
        _verify(data, digest)
        if len(data) != info.st_size or os.fstat(child).st_ctime_ns != info.st_ctime_ns:
            raise StorageError("Task packet changed while reading.")
        _check_entry(fd, name, info)
        return data, info


def _check_entry(fd: int, name: str, info: os.stat_result) -> None:
    current = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if (
        not os.path.samestat(info, current)
        or current.st_ctime_ns != info.st_ctime_ns
        or current.st_size != info.st_size
    ):
        raise StorageError("Task packet changed. Preserve it for review.")


def read_packet(
    store: Path, digest: str, *, expected_location: StorageLocation | None = None
) -> bytes:
    """Return one verified packet, refusing missing or altered files."""
    name = _name(digest)
    with _locked(store, expected_location, write=False) as (fd, _):
        current = _read(fd, name, digest)
        if current is None:
            raise StorageError("The selected task packet is missing.")
        return current[0]


def publish_packet(
    store: Path,
    digest: str,
    data: bytes,
    *,
    expected_location: StorageLocation | None = None,
    verify_current: Callable[[], None] | None = None,
    exclusive: bool = False,
) -> bool:
    """Publish without replacement. Return False for an exact retry."""
    name = _name(digest)
    _verify(data, digest)
    with _locked(store, expected_location, write=True) as (fd, location):
        current = _read(fd, name, digest)
        if current is not None:
            if current[0] != data:
                raise StorageError("Task packet name conflicts with another file.")
            os.fsync(fd)
            if verify_current is not None:
                verify_current()
            return False
        stage = f".task-{secrets.token_hex(16)}.tmp"
        writer = os.open(
            stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd
        )
        with os.fdopen(writer, "wb") as stream:
            info = None
            try:
                stream.write(data)
                stream.flush()
                info = os.fstat(writer)
                os.fsync(writer)
                if verify_current is not None:
                    verify_current()
                _check_store(store, location)
                _check_entry(fd, stage, info)
                if exclusive and set(os.listdir(fd)) != {stage}:
                    raise StorageError("The selected outbox contains other files.")
                rename_no_replace(fd, stage, fd, name)
            except BaseException:
                with suppress(FileNotFoundError, StorageError):
                    _check_entry(fd, stage, info or os.fstat(writer))
                    os.unlink(stage, dir_fd=fd)
                raise
            os.fsync(fd)
            return True


def remove_packet(
    store: Path,
    digest: str,
    data: bytes | None = None,
    *,
    expected_location: StorageLocation | None = None,
) -> bool:
    """Verify the authorized digest even when original sources are no longer available."""
    name = _name(digest)
    if data is not None:
        _verify(data, digest)
    with _locked(store, expected_location, write=True) as (fd, location):
        current = _read(fd, name, digest)
        if current is None:
            os.fsync(fd)
            return False
        if data is not None and current[0] != data:
            raise StorageError("Task packet differs from the reviewed bytes.")
        _check_store(store, location)
        _check_entry(fd, name, current[1])
        os.unlink(name, dir_fd=fd)
        os.fsync(fd)
        return True
