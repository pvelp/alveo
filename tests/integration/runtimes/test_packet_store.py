"""Private task files in an operator-selected, exclusively managed local directory."""

import fcntl
import hashlib
import os
import stat
from pathlib import Path

import pytest

from alveo.storage import StorageError, owner_storage_location

_DATA = b"# Prepare an outline\n"
_DIGEST = hashlib.sha256(_DATA).hexdigest()
_NAME = f"task-{_DIGEST}.md"


def test_private_publish_retry_and_exact_cleanup(tmp_path: Path) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet

    target = tmp_path / _NAME
    assert publish_packet(tmp_path, _DIGEST, _DATA)
    assert list(tmp_path.iterdir()) == [target]
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    inode = target.stat().st_ino
    assert not publish_packet(tmp_path, _DIGEST, _DATA)
    assert target.stat().st_ino == inode
    with pytest.raises(StorageError):
        remove_packet(tmp_path, _DIGEST, b"wrong")
    assert read_packet(tmp_path, _DIGEST) == _DATA
    other = tmp_path / "journal"
    other.write_bytes(b"untouched")
    assert remove_packet(tmp_path, _DIGEST, _DATA)
    assert not remove_packet(tmp_path, _DIGEST, _DATA)
    with pytest.raises(StorageError):
        read_packet(tmp_path, _DIGEST)
    assert list(tmp_path.iterdir()) == [other]
    assert other.read_bytes() == b"untouched"


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "public", "user-edit", "oversize", "fifo"])
def test_unsafe_packet_is_preserved(tmp_path: Path, kind: str) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet

    target = tmp_path / _NAME
    if kind == "fifo":
        os.mkfifo(target, 0o600)
    elif kind in {"symlink", "hardlink"}:
        other = tmp_path / "other"
        other.write_bytes(_DATA)
        other.chmod(0o600)
        if kind == "symlink":
            target.symlink_to(other)
        else:
            target.hardlink_to(other)
    else:
        content = {"oversize": bytes(262145), "user-edit": b"edited"}.get(kind, _DATA)
        target.write_bytes(content)
        target.chmod(0o644 if kind == "public" else 0o600)
    before = target.lstat()
    with pytest.raises(StorageError):
        publish_packet(tmp_path, _DIGEST, _DATA)
    with pytest.raises(StorageError):
        read_packet(tmp_path, _DIGEST)
    with pytest.raises(StorageError):
        remove_packet(tmp_path, _DIGEST, _DATA)
    assert target.lstat().st_ino == before.st_ino
    assert target.lstat().st_ctime_ns == before.st_ctime_ns


def test_rejects_bad_names_hashes_and_excess_bytes(tmp_path: Path) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet

    for digest in ("../file", _DIGEST.upper(), _DIGEST + "\n", "a" * 63):
        with pytest.raises(StorageError):
            read_packet(tmp_path, digest)
        with pytest.raises(StorageError):
            remove_packet(tmp_path, digest, _DATA)
    with pytest.raises(StorageError):
        publish_packet(tmp_path, _DIGEST, b"wrong")
    oversize = bytes(262145)
    with pytest.raises(StorageError):
        publish_packet(tmp_path, hashlib.sha256(oversize).hexdigest(), oversize)
    assert list(tmp_path.iterdir()) == []
    exact = bytes(262144)
    assert publish_packet(tmp_path, hashlib.sha256(exact).hexdigest(), exact)


def test_refuses_alias_traversal_and_changed_store(tmp_path: Path) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(tmp_path, target_is_directory=True)
    for path in (alias / "store", store / ".." / "store", tmp_path / "missing"):
        with pytest.raises(StorageError):
            publish_packet(path, _DIGEST, _DATA)
    expected = owner_storage_location(store)
    store.rename(tmp_path / "archived")
    store.mkdir(mode=0o755)
    store.chmod(0o755)
    with pytest.raises(StorageError):
        publish_packet(store, _DIGEST, _DATA)
    store.chmod(0o700)
    assert publish_packet(store, _DIGEST, _DATA)
    with pytest.raises(StorageError):
        publish_packet(store, _DIGEST, _DATA, expected_location=expected)
    with pytest.raises(StorageError):
        read_packet(store, _DIGEST, expected_location=expected)
    with pytest.raises(StorageError):
        remove_packet(store, _DIGEST, _DATA, expected_location=expected)
    assert (store / _NAME).read_bytes() == _DATA


def test_writer_contention_refuses_effects(tmp_path: Path) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet, read_packet, remove_packet

    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        with pytest.raises(StorageError):
            publish_packet(tmp_path, _DIGEST, _DATA)
        with pytest.raises(StorageError):
            remove_packet(tmp_path, _DIGEST, _DATA)
        with pytest.raises(StorageError):
            read_packet(tmp_path, _DIGEST)
        assert not list(tmp_path.iterdir())
    finally:
        os.close(fd)


@pytest.mark.parametrize("race", ["concurrent-create", "store-replacement", "sync-error"])
def test_interrupted_publication_never_clobbers_owner_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, race: str
) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    archived = tmp_path / "archived"
    target = store / _NAME
    fsync = os.fsync

    def interrupt(fd: int) -> None:
        fsync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            if race == "sync-error":
                raise OSError("interrupted")
            if race == "store-replacement":
                store.rename(archived)
                store.mkdir(mode=0o700)
            target.write_bytes(b"owner work")

    monkeypatch.setattr(os, "fsync", interrupt)
    with pytest.raises(StorageError):
        publish_packet(store, _DIGEST, _DATA)
    if race == "store-replacement":
        assert not list(archived.iterdir())
    if race == "sync-error":
        assert not list(store.iterdir())
    else:
        assert list(store.iterdir()) == [target]
        assert target.read_bytes() == b"owner work"


def test_digest_only_cleanup_after_source_loss(tmp_path: Path) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet, remove_packet

    location = owner_storage_location(tmp_path)
    assert publish_packet(tmp_path, _DIGEST, _DATA)
    assert remove_packet(tmp_path, _DIGEST, expected_location=location)
    assert not remove_packet(tmp_path, _DIGEST, expected_location=location)
    assert publish_packet(tmp_path, _DIGEST, _DATA)
    target = tmp_path / _NAME
    target.write_bytes(b"edited")
    with pytest.raises(StorageError):
        remove_packet(tmp_path, _DIGEST, expected_location=location)
    assert target.read_bytes() == b"edited"


def test_preserves_owner_edit_to_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from alveo.providers.runtimes._packet_store import publish_packet

    fsync = os.fsync

    def change_file(fd: int) -> None:
        fsync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            (stage,) = tmp_path.iterdir()
            stage.write_bytes(b"owner work")

    monkeypatch.setattr(os, "fsync", change_file)
    with pytest.raises(StorageError):
        publish_packet(tmp_path, _DIGEST, _DATA)
    (edited,) = tmp_path.iterdir()
    assert edited.name != _NAME
    assert edited.read_bytes() == b"owner work"
