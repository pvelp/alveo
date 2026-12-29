"""Local durable execution events in explicitly provisioned owner storage."""

import json
import math
import os
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import cast

_DATABASE_NAME = "events.sqlite3"
_SQLITE_SIDECARS = ("-journal", "-wal", "-shm")
_APPLICATION_ID = 0x41464556
_DATABASE_VERSION = 1
_TIMEOUT = 5.0
_MAX_SEQUENCE = 2**63 - 1
_MAX_PAGE_SIZE = 1000
_CREATE_EVENT_TABLE = """
CREATE TABLE execution_event (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    event_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    causation_id TEXT,
    payload_json TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, sequence),
    UNIQUE (tenant_id, project_id, event_id)
) STRICT, WITHOUT ROWID
"""
_EVENT_LOOKUP_INDEXES = (
    "CREATE INDEX IF NOT EXISTS execution_event_kind_sequence "
    "ON execution_event (tenant_id, project_id, kind, sequence)",
    "CREATE INDEX IF NOT EXISTS execution_event_stream_kind_sequence "
    "ON execution_event (tenant_id, project_id, correlation_id, kind, sequence)",
)
_EVENT_COLUMNS = (
    "event_id, sequence, actor_id, kind, correlation_id, causation_id, "
    "payload_json, schema_version, revision, created_at"
)

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
type StorageLocation = tuple[Path, tuple[int, int]]
type _EventRow = tuple[str, int, str, str, str, str | None, str, int, int, str]


class StorageError(ValueError):
    """The local storage operation could not be completed safely."""


class StorageCompatibilityError(StorageError):
    """The SQLite library or database schema is unsupported."""


class IdempotencyConflict(StorageError):
    """An event ID was already used for a different event in this scope."""


class ConcurrentWrite(StorageError):
    """The project journal advanced after the caller inspected its state."""


class WriteDeadlineExceeded(StorageError):
    """The bounded write could not reach commit before its deadline."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectScope:
    tenant_id: str
    project_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class EventInput:
    """A trusted caller's append request. The event ID is the scoped idempotency key."""

    event_id: str
    actor_id: str
    kind: str
    correlation_id: str
    payload: dict[str, JsonValue]
    causation_id: str | None = None
    schema_version: int = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredEvent:
    scope: ProjectScope
    event_id: str
    sequence: int
    actor_id: str
    kind: str
    correlation_id: str
    causation_id: str | None
    payload_json: str
    schema_version: int
    revision: int
    created_at: str


class LocalEventStore:
    """Single-host event storage in a private directory reserved by the owner.

    The owner provisions a stable, host-local directory and keeps its ancestry
    and contents outside worker control. Directory and file checks catch
    accidental misconfiguration. SQLite opens its own files by path, so this
    boundary assumes directory entries stay under owner control through use.
    Trusted callers supply authorized scopes and payloads suitable for persistence.
    """

    def __init__(
        self,
        directory: Path,
        *,
        create: bool = True,
        expected_location: StorageLocation | None = None,
    ) -> None:
        _require_fixed_sqlite()
        self._directory, self._identity = owner_storage_location(directory)
        if expected_location is not None and self.location != expected_location:
            raise StorageError("The reviewed storage directory changed.")
        self._database = self._directory / _DATABASE_NAME
        self._check_paths()
        if not create:
            if not self._database.is_file():
                raise StorageError("No ALVEO event store exists in this directory.")
            return
        try:
            _create_private_file(self._database)
        except FileExistsError:
            pass

        with self._connect() as connection:
            with _transaction(connection, write=True):
                header = _schema_header(connection)
                if (
                    header == (0, 0)
                    and connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone() is None
                ):
                    connection.execute(_CREATE_EVENT_TABLE)
                    connection.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version = {_DATABASE_VERSION}")
                else:
                    _require_schema(header)
                for index in _EVENT_LOOKUP_INDEXES:
                    connection.execute(index)
            if connection.execute("PRAGMA journal_mode = WAL").fetchone() != ("wal",):
                raise StorageCompatibilityError("SQLite could not enable WAL for this directory.")

    @property
    def location(self) -> StorageLocation:
        return self._directory, self._identity

    def _check_paths(self) -> None:
        if _private_directory_identity(self._directory) != self._identity:
            raise StorageError("The owner storage directory was replaced.")
        for suffix in ("", *_SQLITE_SIDECARS):
            path = self._directory / (_DATABASE_NAME + suffix)
            try:
                details = path.lstat()
                # Darwin can return the just-unlinked inode during SQLite's last close.
                # Recheck the current sidecar once, then apply the same private-file rules.
                if suffix and details.st_nlink == 0:
                    details = path.lstat()
            except FileNotFoundError:
                continue
            if (
                not stat.S_ISREG(details.st_mode)
                or details.st_uid != os.geteuid()
                or details.st_mode & 0o077
                or details.st_nlink != 1
            ):
                raise StorageError(f"Unsafe owner storage file {path.name}.")

    @contextmanager
    def _connect(
        self, *, read_only: bool = False, timeout: float = _TIMEOUT
    ) -> Iterator[sqlite3.Connection]:
        _require_fixed_sqlite()
        self._check_paths()
        mode = "ro" if read_only else "rw"
        uri = f"{self._database.as_uri()}?mode={mode}"
        connection = sqlite3.connect(uri, uri=True, timeout=timeout, autocommit=True)
        with closing(connection):
            connection.execute("PRAGMA trusted_schema = OFF")
            if not read_only:
                connection.execute("PRAGMA synchronous = FULL")
            yield connection

    def append(
        self,
        scope: ProjectScope,
        event: EventInput,
        *,
        expected_sequence: int | None = None,
        timeout_seconds: float | None = None,
    ) -> StoredEvent:
        """Append at an optional expected head, or return an identical committed event."""
        deadline = None
        if timeout_seconds is not None:
            if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
                raise WriteDeadlineExceeded("The journal write deadline was exhausted.")
            deadline = monotonic() + timeout_seconds
        try:
            return self._append(scope, event, expected_sequence, deadline)
        except sqlite3.OperationalError as exc:
            code = getattr(exc, "sqlite_errorcode", None)
            if (
                deadline is not None
                and isinstance(code, int)
                and code & 0xFF in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
            ):
                raise WriteDeadlineExceeded(
                    "The bounded journal write could not acquire its lock."
                ) from exc
            raise

    def _append(
        self,
        scope: ProjectScope,
        event: EventInput,
        expected_sequence: int | None,
        deadline: float | None = None,
        *,
        following: EventInput | None = None,
    ) -> StoredEvent:
        keys = _scope_keys(scope)
        if expected_sequence is not None and (
            type(expected_sequence) is not int or not 0 <= expected_sequence <= _MAX_SEQUENCE
        ):
            raise StorageError("The expected sequence must be a nonnegative SQLite integer.")
        payload = _event_payload(event)
        with (
            self._connect(timeout=_remaining_timeout(deadline)) as connection,
            _transaction(connection, write=True, deadline=deadline),
        ):
            _require_schema(_schema_header(connection))
            existing = connection.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event "
                "WHERE tenant_id = ? AND project_id = ? AND event_id = ?",
                (*keys, event.event_id),
            ).fetchone()
            if existing is not None:
                # A single-event retry cannot establish that a pair was committed.
                if following is not None:
                    raise ConcurrentWrite(
                        "The project journal changed. Read the current state again."
                    )
                saved = _stored_event(scope, cast(_EventRow, existing))
                proposed = (event.actor_id, event.kind, event.correlation_id, event.causation_id)
                committed = (saved.actor_id, saved.kind, saved.correlation_id, saved.causation_id)
                if (
                    committed != proposed
                    or saved.schema_version != event.schema_version
                    or saved.payload_json != payload
                ):
                    raise IdempotencyConflict("The event ID already identifies different content.")
                return saved

            last_sequence = _head_sequence(connection, keys)
            if expected_sequence is not None and last_sequence != expected_sequence:
                raise ConcurrentWrite("The project journal changed. Read the current state again.")
            row = _insert_event(connection, keys, last_sequence, event, payload)
            if following is not None:
                row = _insert_event(
                    connection, keys, last_sequence + 1, following, _event_payload(following)
                )
            return _stored_event(scope, row)

    def head_sequence(self, scope: ProjectScope) -> int:
        """Return the committed head of the project's journal, or zero when it is empty."""
        keys = _scope_keys(scope)
        with self._connect(read_only=True) as connection, _transaction(connection):
            _require_schema(_schema_header(connection))
            return _head_sequence(connection, keys)

    @contextmanager
    def _kind_snapshot(
        self, scope: ProjectScope, kind: str
    ) -> Iterator[tuple[int, Iterator[StoredEvent]]]:
        """Stream a single kind alongside the full scoped head in one read transaction."""
        keys = _scope_keys(scope)
        _validate_identifiers((kind,))
        with self._connect(read_only=True) as connection, _transaction(connection):
            _require_schema(_schema_header(connection))
            head = _head_sequence(connection, keys)
            rows = connection.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event "
                "WHERE tenant_id = ? AND project_id = ? AND kind = ? ORDER BY sequence",
                (*keys, kind),
            )
            yield head, (_stored_event(scope, cast(_EventRow, row)) for row in rows)

    def get_event(self, scope: ProjectScope, event_id: str) -> StoredEvent | None:
        """Find a single event ID in exactly one scope."""
        keys = _scope_keys(scope)
        _validate_identifiers((event_id,))
        with self._connect(read_only=True) as connection, _transaction(connection):
            _require_schema(_schema_header(connection))
            row = connection.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event "
                "WHERE tenant_id = ? AND project_id = ? AND event_id = ?",
                (*keys, event_id),
            ).fetchone()
            return _stored_event(scope, cast(_EventRow, row)) if row is not None else None

    def latest_event(
        self, scope: ProjectScope, *, kind: str, correlation_id: str
    ) -> StoredEvent | None:
        """Find the newest committed event for one scoped journal stream and kind."""
        keys = _scope_keys(scope)
        _validate_identifiers((kind, correlation_id))
        with self._connect(read_only=True) as connection, _transaction(connection):
            _require_schema(_schema_header(connection))
            row = connection.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event "
                "WHERE tenant_id = ? AND project_id = ? AND kind = ? AND correlation_id = ? "
                "ORDER BY sequence DESC LIMIT 1",
                (*keys, kind, correlation_id),
            ).fetchone()
            return _stored_event(scope, cast(_EventRow, row)) if row is not None else None

    def read_events(
        self,
        scope: ProjectScope,
        *,
        after_sequence: int = 0,
        limit: int = 100,
        correlation_id: str | None = None,
        kinds: tuple[str, ...] | None = None,
    ) -> tuple[StoredEvent, ...]:
        """Return one bounded page in ascending order for exactly one scope."""
        keys = _scope_keys(scope)
        if type(after_sequence) is not int or not 0 <= after_sequence <= _MAX_SEQUENCE:
            raise StorageError("The event cursor must be a nonnegative SQLite integer.")
        if type(limit) is not int or not 1 <= limit <= _MAX_PAGE_SIZE:
            raise StorageError(f"The event page size must be between 1 and {_MAX_PAGE_SIZE}.")
        parameters: tuple[str | int, ...] = (*keys, after_sequence)
        correlation_filter = ""
        if correlation_id is not None:
            _validate_identifiers((correlation_id,))
            correlation_filter = "AND correlation_id = ? "
            parameters = (*parameters, correlation_id)
        kinds_filter = ""
        if kinds is not None:
            if not 1 <= len(kinds) <= 32 or len(set(kinds)) != len(kinds):
                raise StorageError("Select between one and 32 distinct event kinds.")
            _validate_identifiers(kinds)
            placeholders = ", ".join("?" for _ in kinds)
            kinds_filter = f"AND kind IN ({placeholders}) "
            parameters = (*parameters, *kinds)
        with self._connect(read_only=True) as connection, _transaction(connection):
            _require_schema(_schema_header(connection))
            rows = connection.execute(
                f"SELECT {_EVENT_COLUMNS} FROM execution_event "
                "WHERE tenant_id = ? AND project_id = ? AND sequence > ? "
                f"{correlation_filter}{kinds_filter}ORDER BY sequence LIMIT ?",
                (*parameters, limit),
            )
            return tuple(_stored_event(scope, cast(_EventRow, row)) for row in rows)

    def backup(self, filename: str) -> Path:
        """Snapshot all scopes for the owner and publish once inside the storage directory."""
        if (
            Path(filename).name != filename
            or not filename.endswith(".sqlite3")
            or filename == _DATABASE_NAME
        ):
            raise StorageError("A backup needs a distinct .sqlite3 filename in the store.")
        self._check_paths()
        destination = self._directory / filename
        _require_clear_backup_destination(destination)
        deadline = monotonic() + _TIMEOUT

        def check_deadline(status: int, _remaining: int, _total: int) -> None:
            nonlocal deadline
            if status == sqlite3.SQLITE_OK:
                deadline = monotonic() + _TIMEOUT
            elif status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and monotonic() > deadline:
                raise StorageError("The SQLite backup could not make progress before its timeout.")

        with TemporaryDirectory(prefix=".backup-", dir=self._directory) as staging:
            temporary = Path(staging) / "snapshot.sqlite3"
            _create_private_file(temporary)
            with (
                self._connect() as source,
                _transaction(source),
                closing(sqlite3.connect(temporary, timeout=_TIMEOUT, autocommit=True)) as target,
            ):
                _require_schema(_schema_header(source))
                source.backup(target, pages=128, progress=check_deadline, sleep=0.01)
                _require_schema(_schema_header(target))
                if target.execute("PRAGMA journal_mode = DELETE").fetchone() != ("delete",):
                    raise StorageError("The SQLite snapshot could not be made self-contained.")
            with temporary.open("rb") as stream:
                os.fsync(stream.fileno())
            self._check_paths()
            _require_clear_backup_destination(destination)
            os.link(temporary, destination)
            descriptor = os.open(self._directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        return destination


def _require_clear_backup_destination(destination: Path) -> None:
    for suffix in ("", *_SQLITE_SIDECARS):
        path = destination.with_name(destination.name + suffix)
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raise FileExistsError(path)


def supports_fixed_wal() -> bool:
    """Report whether linked SQLite is on an upstream release line with the WAL fix."""
    # https://www.sqlite.org/wal.html#the_wal_reset_bug
    return _fixed_wal_release(sqlite3.sqlite_version_info)


def _fixed_wal_release(version: tuple[int, ...]) -> bool:
    """Apply the same release policy to the local driver and recorded installation evidence."""
    return (
        version >= (3, 51, 3)
        or version[:2] == (3, 50)
        and version[2] >= 7
        or version[:2] == (3, 44)
        and version[2] >= 6
    )


def _require_fixed_sqlite() -> None:
    if not supports_fixed_wal():
        linked = ".".join(map(str, sqlite3.sqlite_version_info))
        raise StorageCompatibilityError(f"Linked SQLite {linked} lacks a verified WAL fix.")


def owner_storage_location(directory: Path) -> StorageLocation:
    """Resolve the current identity of a private owner directory without opening SQLite."""
    identity = _private_directory_identity(directory)
    resolved = directory.resolve(strict=True)
    if _private_directory_identity(resolved) != identity:
        raise StorageError("The owner storage directory was replaced.")
    return resolved, identity


def _private_directory_identity(directory: Path) -> tuple[int, int]:
    try:
        details = directory.lstat()
    except OSError as exc:
        raise StorageError("The owner must provision a private storage directory.") from exc
    if (
        not stat.S_ISDIR(details.st_mode)
        or details.st_uid != os.geteuid()
        or details.st_mode & 0o077
    ):
        raise StorageError("The storage directory must be private and owner-provisioned.")
    return details.st_dev, details.st_ino


def _create_private_file(path: Path) -> None:
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))


def _remaining_timeout(deadline: float | None) -> float:
    if deadline is None:
        return _TIMEOUT
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise WriteDeadlineExceeded("The journal write deadline was exhausted.")
    return min(_TIMEOUT, remaining)


@contextmanager
def _transaction(
    connection: sqlite3.Connection, *, write: bool = False, deadline: float | None = None
) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield
        _remaining_timeout(deadline)
        connection.execute("COMMIT")
    finally:
        if connection.in_transaction:
            connection.execute("ROLLBACK")


def _schema_header(connection: sqlite3.Connection) -> tuple[int, int]:
    app_id = cast(tuple[int], connection.execute("PRAGMA application_id").fetchone())[0]
    version = cast(tuple[int], connection.execute("PRAGMA user_version").fetchone())[0]
    return app_id, version


def _require_schema(header: tuple[int, int]) -> None:
    if header != (_APPLICATION_ID, _DATABASE_VERSION):
        raise StorageCompatibilityError("Unrecognized ALVEO storage schema.")


def _scope_keys(scope: ProjectScope) -> tuple[str, str]:
    keys = (scope.tenant_id, scope.project_id)
    _validate_identifiers(keys)
    return keys


def _head_sequence(connection: sqlite3.Connection, keys: tuple[str, str]) -> int:
    return cast(
        tuple[int],
        connection.execute(
            "SELECT coalesce(max(sequence), 0) FROM execution_event "
            "WHERE tenant_id = ? AND project_id = ?",
            keys,
        ).fetchone(),
    )[0]


def _validate_identifiers(values: tuple[str, ...]) -> None:
    if any(not isinstance(value, str) or not value or value != value.strip() for value in values):
        raise StorageError("Event and scope identifiers must be nonempty and unpadded.")


def _event_payload(event: EventInput) -> str:
    _validate_identifiers((event.event_id, event.actor_id, event.kind, event.correlation_id))
    if event.causation_id is not None:
        _validate_identifiers((event.causation_id,))
    if type(event.schema_version) is not int or event.schema_version not in (1, 2):
        raise StorageError("Unsupported event schema version.")
    return _encode_payload(event.payload)


def _insert_event(
    connection: sqlite3.Connection,
    keys: tuple[str, str],
    last_sequence: int,
    event: EventInput,
    payload: str,
) -> _EventRow:
    if last_sequence == _MAX_SEQUENCE:
        raise StorageError("The project sequence is exhausted.")
    row: _EventRow = (
        event.event_id,
        last_sequence + 1,
        event.actor_id,
        event.kind,
        event.correlation_id,
        event.causation_id,
        payload,
        event.schema_version,
        1,
        datetime.now(UTC).isoformat(),
    )
    connection.execute(
        f"INSERT INTO execution_event (tenant_id, project_id, {_EVENT_COLUMNS}) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (*keys, *row),
    )
    return row


def _encode_payload(payload: dict[str, JsonValue]) -> str:
    if not isinstance(payload, dict):
        raise StorageError("Event data must be a JSON object.")
    try:
        serialized = json.dumps(
            payload, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        )
        round_trip = json.loads(serialized)
    except (TypeError, ValueError, RecursionError) as exc:
        raise StorageError("Event data must be serializable as finite JSON.") from exc
    if round_trip != payload:
        raise StorageError("Event data cannot require implicit JSON conversions.")
    return serialized


def _stored_event(scope: ProjectScope, row: _EventRow) -> StoredEvent:
    (
        event_id,
        sequence,
        actor_id,
        kind,
        correlation_id,
        causation_id,
        payload,
        schema_version,
        revision,
        created_at,
    ) = row
    return StoredEvent(
        scope=scope,
        event_id=event_id,
        sequence=sequence,
        actor_id=actor_id,
        kind=kind,
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload_json=payload,
        schema_version=schema_version,
        revision=revision,
        created_at=created_at,
    )
