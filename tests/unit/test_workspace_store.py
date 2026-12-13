import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from alveo.storage import StorageError, owner_storage_location


def test_private_binding_round_trip_and_retry(tmp_path: Path) -> None:
    from alveo.bootstrap._workspace_store import read_binding, write_binding

    location = owner_storage_location(tmp_path)
    assert read_binding(tmp_path, "work") is None
    assert list(tmp_path.iterdir()) == []
    write_binding(tmp_path, "work", None, b"initial", expected_location=location)
    (target,) = tmp_path.iterdir()
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    initial_inode = target.stat().st_ino
    write_binding(tmp_path, "work", None, b"initial", expected_location=location)
    assert target.stat().st_ino == initial_inode
    write_binding(tmp_path, "work", b"initial", b"updated", expected_location=location)
    assert read_binding(tmp_path, "work") == b"updated"
    assert read_binding(tmp_path, "personal") is None
    with pytest.raises(StorageError):
        write_binding(tmp_path, "work", b"initial", b"stale", expected_location=location)
    assert read_binding(tmp_path, "work") == b"updated"


def test_competing_creators_preserve_winner(tmp_path: Path) -> None:
    from alveo.bootstrap._workspace_store import read_binding, write_binding

    location = owner_storage_location(tmp_path)
    ready = Barrier(2)

    def publish(payload: bytes) -> bytes | None:
        ready.wait(timeout=10)
        try:
            write_binding(tmp_path, "shared", None, payload, expected_location=location)
        except StorageError:
            return None
        return payload

    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(publish, [b"team-a", b"team-b"]))
    assert outcomes.count(None) == 1
    assert read_binding(tmp_path, "shared") == next(value for value in outcomes if value)


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "permissions", "foreign", "tampered"])
def test_unsafe_binding_refused_on_read_and_write(tmp_path: Path, kind: str) -> None:
    from alveo.bootstrap._workspace_store import read_binding, write_binding

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    location = owner_storage_location(store)
    write_binding(store, "shop", None, b"original", expected_location=location)
    (target,) = store.iterdir()
    if kind == "permissions":
        target.chmod(0o644)
    elif kind == "tampered":
        target.write_bytes(target.read_bytes().replace(b"original", b"modified"))
    elif kind == "foreign":
        target.write_bytes(b"other owner file")
    else:
        external = tmp_path / "protected"
        target.rename(external)
        if kind == "symlink":
            target.symlink_to(external)
        else:
            os.link(external, target)
    before = target.read_bytes()
    with pytest.raises(StorageError):
        read_binding(store, "shop")
    with pytest.raises(StorageError):
        write_binding(store, "shop", b"original", b"after", expected_location=location)
    assert target.read_bytes() == before


def test_reviewed_store_replacement_and_symlink_ancestor_are_refused(tmp_path: Path) -> None:
    from alveo.bootstrap._workspace_store import read_binding, write_binding

    parent = tmp_path / "real"
    parent.mkdir()
    store = parent / "store"
    store.mkdir(mode=0o700)
    location = owner_storage_location(store)
    store.rename(parent / "old")
    store.mkdir(mode=0o700)
    with pytest.raises(StorageError):
        write_binding(store, "alpha", None, b"data", expected_location=location)
    alias = tmp_path / "alias"
    alias.symlink_to(parent, target_is_directory=True)
    with pytest.raises(StorageError):
        read_binding(alias / "store", "alpha")
    assert list(store.iterdir()) == []


def test_invalid_id_and_oversized_input_create_no_files(tmp_path: Path) -> None:
    from alveo.bootstrap._workspace_store import write_binding

    location = owner_storage_location(tmp_path)
    for identifier, payload in (("../invalid", b"data"), ("ok", bytes(1024 * 1024 + 1))):
        with pytest.raises(StorageError):
            write_binding(tmp_path, identifier, None, payload, expected_location=location)
    assert list(tmp_path.iterdir()) == []


def test_stale_competing_updates_preserve_the_successful_update(tmp_path: Path) -> None:
    from alveo.bootstrap._workspace_store import read_binding, write_binding

    location = owner_storage_location(tmp_path)
    write_binding(tmp_path, "shared", None, b"old", expected_location=location)
    ready = Barrier(2)

    def update(payload: bytes) -> bytes | None:
        ready.wait(timeout=10)
        try:
            write_binding(tmp_path, "shared", b"old", payload, expected_location=location)
        except StorageError:
            return None
        return payload

    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(update, [b"new-a", b"new-b"]))
    assert outcomes.count(None) == 1
    assert read_binding(tmp_path, "shared") == next(value for value in outcomes if value)


@pytest.mark.parametrize("published", [False, True])
def test_retry_after_interrupted_publication_preserves_a_complete_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, published: bool
) -> None:
    from alveo.bootstrap._workspace_store import read_binding, write_binding

    location = owner_storage_location(tmp_path)
    write_binding(tmp_path, "work", None, b"old", expected_location=location)
    sync = os.fsync

    def interrupt(fd: int) -> None:
        if stat.S_ISDIR(os.fstat(fd).st_mode) == published:
            raise OSError("simulated interrupted sync")
        sync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", interrupt)
        with pytest.raises(StorageError):
            write_binding(tmp_path, "work", b"old", b"new", expected_location=location)
    assert read_binding(tmp_path, "work") == (b"new" if published else b"old")
    write_binding(tmp_path, "work", b"old", b"new", expected_location=location)
    assert read_binding(tmp_path, "work") == b"new"
    assert len(list(tmp_path.iterdir())) == 1


def test_preserves_owner_edit_during_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alveo.bootstrap._workspace_store import write_binding

    location = owner_storage_location(tmp_path)
    write_binding(tmp_path, "work", None, b"old", expected_location=location)
    (target,) = tmp_path.iterdir()
    sync = os.fsync

    def edit_after_sync(fd: int) -> None:
        sync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            target.write_bytes(b"owner edit")

    monkeypatch.setattr(os, "fsync", edit_after_sync)
    with pytest.raises(StorageError):
        write_binding(tmp_path, "work", b"old", b"new", expected_location=location)
    assert target.read_bytes() == b"owner edit"


def test_rechecks_reviewed_directory_after_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from alveo.bootstrap._workspace_store import write_binding

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    location = owner_storage_location(store)
    archived = tmp_path / "archived"
    sync = os.fsync

    def replace_after_sync(fd: int) -> None:
        sync(fd)
        if stat.S_ISREG(os.fstat(fd).st_mode):
            store.rename(archived)
            store.mkdir(mode=0o700)

    monkeypatch.setattr(os, "fsync", replace_after_sync)
    with pytest.raises(StorageError):
        write_binding(store, "work", None, b"new", expected_location=location)
    assert list(store.iterdir()) == []
    assert list(archived.iterdir()) == []


def test_retry_refuses_a_store_replaced_during_revalidation(tmp_path: Path) -> None:
    from alveo.bootstrap._workspace_store import write_binding

    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    location = owner_storage_location(store)
    write_binding(store, "work", None, b"saved", expected_location=location)

    def replace() -> None:
        store.rename(tmp_path / "archived")
        store.mkdir(mode=0o700)

    with pytest.raises(StorageError):
        write_binding(
            store, "work", None, b"saved", expected_location=location, verify_current=replace
        )
    assert list(store.iterdir()) == []
