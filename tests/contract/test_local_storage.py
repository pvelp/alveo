import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StorageCompatibilityError,
    StorageError,
    supports_fixed_wal,
)

SCOPE = ProjectScope(tenant_id="team-1", project_id="app-1")
EVENT = EventInput(
    event_id="step-1",
    actor_id="coordinator-1",
    kind="step.started",
    correlation_id="run-1",
    payload={"job": "fixture", "attempt": 1},
)


def test_events_survive_reopening_in_scope_sequence_order(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    first = store.append(SCOPE, EVENT)
    second = store.append(SCOPE, replace(EVENT, event_id="step-2", causation_id=EVENT.event_id))

    reopened = LocalEventStore(tmp_path)
    assert reopened.read_events(SCOPE) == (first, second)
    assert reopened.read_events(SCOPE, after_sequence=1, limit=1) == (second,)
    assert reopened.read_events(SCOPE, after_sequence=2) == ()
    assert (first.sequence, second.sequence) == (1, 2)
    assert (first.schema_version, first.revision, first.scope) == (1, 1, SCOPE)
    assert first.created_at.endswith("+00:00")
    assert first.payload_json == '{"attempt":1,"job":"fixture"}'


def test_identical_delivery_reuses_the_committed_event(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    original = store.append(SCOPE, EVENT)
    reordered_payload = replace(EVENT, payload={"attempt": 1, "job": "fixture"})

    assert store.append(SCOPE, reordered_payload) == original
    assert store.read_events(SCOPE) == (original,)


def test_invalid_json_does_not_consume_an_event_id(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    invalid = cast(dict[str, JsonValue], {"job": {1: "not a JSON object key"}})

    with pytest.raises(StorageError, match="JSON"):
        store.append(SCOPE, replace(EVENT, payload=invalid))

    assert store.append(SCOPE, EVENT).sequence == 1


@pytest.mark.parametrize(
    "changed",
    [
        replace(EVENT, actor_id="user-1"),
        replace(EVENT, kind="step.finished"),
        replace(EVENT, correlation_id="run-2"),
        replace(EVENT, causation_id="step-0"),
        replace(EVENT, payload={"attempt": 2}),
    ],
)
def test_reused_event_id_cannot_change_a_committed_event(
    tmp_path: Path, changed: EventInput
) -> None:
    store = LocalEventStore(tmp_path)
    original = store.append(SCOPE, EVENT)

    with pytest.raises(IdempotencyConflict):
        store.append(SCOPE, changed)

    assert store.read_events(SCOPE) == (original,)
    assert store.append(SCOPE, replace(EVENT, event_id="step-2")).sequence == 2


@pytest.mark.parametrize(
    "other_scope",
    [replace(SCOPE, project_id="app-2"), replace(SCOPE, tenant_id="team-2")],
)
def test_tenant_and_project_scope_both_partition_ids_and_sequences(
    tmp_path: Path, other_scope: ProjectScope
) -> None:
    store = LocalEventStore(tmp_path)
    first = store.append(SCOPE, EVENT)
    second = store.append(other_scope, replace(EVENT, payload={"different": True}))

    assert first.sequence == second.sequence == 1
    assert store.read_events(SCOPE) == (first,)
    assert store.read_events(other_scope) == (second,)


def test_concurrent_connections_serialize_duplicate_and_distinct_appends(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    ids = ["shared"] * 8 + [f"job-{index}" for index in range(12)]

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda key: store.append(SCOPE, replace(EVENT, event_id=key)), ids))

    assert len(set(results[:8])) == 1
    assert [event.sequence for event in store.read_events(SCOPE)] == list(range(1, 14))


def test_conditional_append_rejects_a_stale_head_but_accepts_an_identical_retry(
    tmp_path: Path,
) -> None:
    store = LocalEventStore(tmp_path)
    assert store.head_sequence(SCOPE) == 0
    first = store.append(SCOPE, EVENT, expected_sequence=0)
    assert store.head_sequence(SCOPE) == 1
    assert store.append(SCOPE, EVENT, expected_sequence=0) == first

    next_event = replace(EVENT, event_id="step-2")
    with pytest.raises(ConcurrentWrite):
        store.append(SCOPE, next_event, expected_sequence=0)
    second = store.append(SCOPE, next_event, expected_sequence=1)
    other_scope = replace(SCOPE, tenant_id="another-tenant")
    assert store.head_sequence(other_scope) == 0
    assert store.append(other_scope, EVENT, expected_sequence=0).sequence == 1
    assert store.read_events(SCOPE) == (first, second)


@pytest.mark.parametrize("head", [True, -1, 2**63])
def test_invalid_expected_sequence_is_rejected(tmp_path: Path, head: int) -> None:
    store = LocalEventStore(tmp_path)
    with pytest.raises(StorageError, match="sequence"):
        store.append(SCOPE, EVENT, expected_sequence=head)
    assert store.head_sequence(SCOPE) == 0


def test_only_one_connection_can_append_at_the_same_head(tmp_path: Path) -> None:
    LocalEventStore(tmp_path)

    def try_append(event_id: str) -> str | None:
        store = LocalEventStore(tmp_path, create=False)
        try:
            committed = store.append(SCOPE, replace(EVENT, event_id=event_id), expected_sequence=0)
        except ConcurrentWrite:
            return None
        return committed.event_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(try_append, ("step-1", "step-2")))
    (committed,) = LocalEventStore(tmp_path).read_events(SCOPE)
    assert outcomes.count(None) == 1
    assert committed.event_id in outcomes


def test_correlation_filter_respects_scope_and_page_cursor(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    first = store.append(SCOPE, EVENT)
    store.append(SCOPE, replace(EVENT, event_id="step-2", correlation_id="run-2"))
    third = store.append(SCOPE, replace(EVENT, event_id="step-3"))
    store.append(replace(SCOPE, project_id="other-project"), EVENT)
    assert store.read_events(SCOPE, correlation_id="run-1", limit=1) == (first,)
    assert store.read_events(SCOPE, correlation_id="run-1", after_sequence=1) == (third,)
    assert store.read_events(SCOPE, correlation_id="missing") == ()


@pytest.mark.parametrize(
    "linked_version",
    [(3, 43, 9), (3, 44, 5), (3, 49, 99), (3, 50, 6), (3, 51, 2)],
)
def test_unfixed_linked_sqlite_refuses_storage_before_creating_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, linked_version: tuple[int, int, int]
) -> None:
    monkeypatch.setattr(sqlite3, "sqlite_version_info", linked_version)

    assert not supports_fixed_wal()
    with pytest.raises(StorageCompatibilityError, match="SQLite"):
        LocalEventStore(tmp_path)

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "linked_version",
    [(3, 44, 6), (3, 44, 9), (3, 50, 7), (3, 50, 9), (3, 51, 3), (3, 54, 1)],
)
def test_fixed_linked_sqlite_lines_enable_wal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, linked_version: tuple[int, int, int]
) -> None:
    monkeypatch.setattr(sqlite3, "sqlite_version_info", linked_version)
    assert supports_fixed_wal()
    assert list(tmp_path.iterdir()) == []
    LocalEventStore(tmp_path)

    with closing(sqlite3.connect(tmp_path / "events.sqlite3")) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_unknown_schema_is_rejected_without_reinitializing_data(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    original = store.append(SCOPE, EVENT)
    database = tmp_path / "events.sqlite3"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA user_version = 2")

    with pytest.raises(StorageCompatibilityError, match="schema"):
        LocalEventStore(tmp_path)
    with pytest.raises(StorageCompatibilityError, match="schema"):
        store.append(SCOPE, replace(EVENT, event_id="step-2"))

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (2,)
        connection.execute("PRAGMA user_version = 1")
    assert store.read_events(SCOPE) == (original,)


def test_unversioned_user_database_is_preserved(tmp_path: Path) -> None:
    database = tmp_path / "events.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE user_data (value TEXT)")
        connection.execute("INSERT INTO user_data VALUES ('preserve')")
    database.chmod(0o600)

    with pytest.raises(StorageCompatibilityError):
        LocalEventStore(tmp_path)

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT value FROM user_data").fetchall() == [("preserve",)]
        assert connection.execute("PRAGMA user_version").fetchone() == (0,)
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)


def test_interrupted_initialization_rolls_back_schema_and_version(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect = sqlite3.connect

    def interrupt_version_write(
        operation: int, argument: str | None, value: str | None, *_: str | None
    ) -> int:
        if operation == sqlite3.SQLITE_PRAGMA and argument == "user_version" and value == "1":
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    def connect_with_failure(
        database: str, *, uri: bool, timeout: float, autocommit: bool
    ) -> sqlite3.Connection:
        connection = connect(database, uri=uri, timeout=timeout, autocommit=autocommit)
        connection.set_authorizer(interrupt_version_write)
        return connection

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", connect_with_failure)
        with pytest.raises(sqlite3.DatabaseError, match="authorized"):
            LocalEventStore(tmp_path)

    with closing(connect(tmp_path / "events.sqlite3")) as connection:
        assert connection.execute("SELECT name FROM sqlite_schema").fetchall() == []
        assert connection.execute("PRAGMA application_id").fetchone() == (0,)
        assert connection.execute("PRAGMA user_version").fetchone() == (0,)

    assert LocalEventStore(tmp_path).append(SCOPE, EVENT).sequence == 1


@pytest.mark.parametrize("filename", ["events.sqlite3", "events.sqlite3-wal", "events.sqlite3-shm"])
def test_links_are_rejected_without_modifying_the_link_target(
    tmp_path: Path, filename: str
) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    outside = tmp_path / "keep"
    outside.write_bytes(b"preserve")
    (state / filename).symlink_to(outside)

    with pytest.raises(StorageError):
        LocalEventStore(state)

    assert outside.read_bytes() == b"preserve"


def test_storage_requires_an_owner_private_directory(tmp_path: Path) -> None:
    state = tmp_path / "state"
    state.mkdir(mode=0o755)
    state.chmod(0o755)

    with pytest.raises(StorageError, match="private"):
        LocalEventStore(state)

    assert list(state.iterdir()) == []


def test_backup_includes_committed_wal_and_preserves_versions(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    first = store.append(SCOPE, EVENT)
    database = tmp_path / "events.sqlite3"
    with closing(sqlite3.connect(database)) as reader:
        reader.execute("BEGIN")
        versions = tuple(
            reader.execute(pragma).fetchone()
            for pragma in ("PRAGMA application_id", "PRAGMA user_version")
        )
        reader.execute("SELECT count(*) FROM execution_event").fetchone()
        second = store.append(SCOPE, replace(EVENT, event_id="step-2"))
        assert (tmp_path / "events.sqlite3-wal").stat().st_size > 0
        backup = store.backup("snapshot.sqlite3")

    third = store.append(SCOPE, replace(EVENT, event_id="step-3"))
    assert third.sequence == 3
    assert backup == tmp_path.resolve() / "snapshot.sqlite3"
    assert backup.stat().st_mode & 0o077 == 0
    with closing(sqlite3.connect(backup)) as snapshot:
        assert snapshot.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert snapshot.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert (
            tuple(
                snapshot.execute(pragma).fetchone()
                for pragma in ("PRAGMA application_id", "PRAGMA user_version")
            )
            == versions
        )
        assert snapshot.execute(
            "SELECT event_id FROM execution_event ORDER BY sequence"
        ).fetchall() == [
            (first.event_id,),
            (second.event_id,),
        ]


def test_backup_cannot_replace_existing_file_or_leave_temporary_files(tmp_path: Path) -> None:
    store = LocalEventStore(tmp_path)
    existing = tmp_path / "existing.sqlite3"
    existing.write_bytes(b"keep")

    with pytest.raises(FileExistsError):
        store.backup(existing.name)

    assert existing.read_bytes() == b"keep"
    assert set(tmp_path.iterdir()) == {existing, tmp_path / "events.sqlite3"}


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
@pytest.mark.parametrize("dangling_link", [False, True])
def test_backup_rejects_an_orphan_recovery_file(
    tmp_path: Path,
    suffix: str,
    dangling_link: bool,
) -> None:
    store = LocalEventStore(tmp_path)
    destination = tmp_path / "snapshot.sqlite3"
    sidecar = destination.with_name(destination.name + suffix)
    missing = tmp_path / "missing"
    if dangling_link:
        sidecar.symlink_to(missing)
    else:
        sidecar.write_bytes(b"retain recovery data")

    with pytest.raises(FileExistsError, match=sidecar.name):
        store.backup(destination.name)

    assert set(tmp_path.iterdir()) == {sidecar, tmp_path / "events.sqlite3"}
    if dangling_link:
        assert sidecar.readlink() == missing
    else:
        assert sidecar.read_bytes() == b"retain recovery data"


def test_backup_rechecks_for_recovery_files_immediately_before_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = LocalEventStore(tmp_path)
    destination = tmp_path / "snapshot.sqlite3"
    sidecar = destination.with_name(destination.name + "-journal")
    fsync = os.fsync

    def competing_fsync(descriptor: int) -> None:
        fsync(descriptor)
        if not sidecar.exists():
            sidecar.write_bytes(b"recovery data from another owner process")

    monkeypatch.setattr(os, "fsync", competing_fsync)

    with pytest.raises(FileExistsError, match=sidecar.name):
        store.backup(destination.name)

    assert sidecar.read_bytes() == b"recovery data from another owner process"
    assert set(tmp_path.iterdir()) == {sidecar, tmp_path / "events.sqlite3"}


def test_backup_publication_preserves_a_file_created_after_the_existence_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = LocalEventStore(tmp_path)
    link = os.link
    destination = tmp_path / "snapshot.sqlite3"

    def competing_link(source: Path, target: Path) -> None:
        assert target == destination
        target.write_bytes(b"competing writer")
        link(source, target)

    monkeypatch.setattr(os, "link", competing_link)

    with pytest.raises(FileExistsError):
        store.backup(destination.name)

    assert destination.read_bytes() == b"competing writer"
    assert set(tmp_path.iterdir()) == {destination, tmp_path / "events.sqlite3"}


@pytest.mark.parametrize(
    "filename", ["../outside.sqlite3", "/tmp/outside.sqlite3", "events.sqlite3"]
)
def test_backup_cannot_target_another_directory_or_the_source_file(
    tmp_path: Path, filename: str
) -> None:
    store = LocalEventStore(tmp_path)

    with pytest.raises(StorageError):
        store.backup(filename)

    assert set(tmp_path.iterdir()) == {tmp_path / "events.sqlite3"}


@pytest.mark.parametrize("suffix", ["-wal", "-shm"])
@pytest.mark.parametrize(
    "replacement", ["gone", "private", "hardlink", "symlink", "public", "unstable"]
)
def test_concurrent_sqlite_sidecar_removal_rechecks_current_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str, replacement: str
) -> None:
    store = LocalEventStore(tmp_path)
    path = tmp_path / ("events.sqlite3" + suffix)
    # A concurrent last close can unlink a WAL entry during lstat on Darwin.
    path.touch(mode=0o600)
    with path.open("rb") as handle:
        path.unlink()
        removed = os.fstat(handle.fileno())
    assert removed.st_nlink == 0
    if replacement in ("private", "public", "hardlink"):
        path.touch(mode=0o600)
        if replacement == "public":
            path.chmod(0o644)
        if replacement == "hardlink":
            (tmp_path / "other").hardlink_to(path)
    if replacement == "symlink":
        path.symlink_to(tmp_path / "events.sqlite3")
    original = Path.lstat
    calls = 0

    def raced(current):
        nonlocal calls
        if current == path:
            calls += 1
            assert calls <= 2
            if calls == 1 or replacement == "unstable":
                return removed
        return original(current)

    monkeypatch.setattr(Path, "lstat", raced)
    if replacement in ("gone", "private"):
        store._check_paths()
    else:
        with pytest.raises(StorageError, match="Unsafe owner storage"):
            store._check_paths()
    assert calls == 2
