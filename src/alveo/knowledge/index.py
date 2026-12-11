"""Rebuildable owner-private FTS5 search over current canonical sources."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from alveo.bootstrap.discovery import _directory
from alveo.storage import StorageLocation, owner_storage_location
from alveo.storage._atomic import rename_no_replace

from .access import KnowledgeAccess, query_terms
from .provenance import ArtifactReader, ProvenanceError, ScopedRef
from .queries import CanonicalSnapshot

_MAX_SOURCES = 256
_MAX_TERMS = 32768
_MAX_INDEX_BYTES = 16 * 1024 * 1024
_APPLICATION_ID = 0x41464B49
_SCHEMA = 1
type Projection = tuple[tuple[str, frozenset[str]], ...]


def _hash(value: object) -> str:
    encoding = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoding).hexdigest()


def _ref_key(ref: ScopedRef) -> str:
    artifact = ref.artifact
    return _hash([artifact.kind, artifact.path, artifact.sha256])


def _token(key: bytes, term: str) -> str:
    return hmac.digest(key, term.encode(), "sha256").hex()


@contextmanager
def _private_directory(location: StorageLocation) -> Iterator[int]:
    with _directory(None, location[0].parts[1:]) as parent:
        info = os.fstat(parent)
        if (
            (info.st_dev, info.st_ino) != location[1]
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o077
        ):
            raise ProvenanceError("The private knowledge index directory changed.")
        yield parent


def _validate_file(info: os.stat_result) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
        or info.st_nlink != 1
        or info.st_size > _MAX_INDEX_BYTES
    ):
        raise ProvenanceError("The knowledge index must be a bounded private owner file.")


def _load(location: StorageLocation, name: str) -> bytes | None:
    with _private_directory(location) as parent:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            _validate_file(before)
            data = stream.read(_MAX_INDEX_BYTES + 1)
            after = os.fstat(stream.fileno())
            if len(data) != before.st_size or before.st_ctime_ns != after.st_ctime_ns:
                raise ProvenanceError("The knowledge index changed while reading. Retry.")
            return data


def _publish(
    location: StorageLocation, name: str, data: bytes, verify_current: Callable[[], None]
) -> bool:
    if len(data) > _MAX_INDEX_BYTES:
        raise ProvenanceError("The knowledge index exceeds the supported local size.")
    with _private_directory(location) as parent:
        staged = f".knowledge-{secrets.token_hex(16)}.sqlite3"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(staged, flags, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            verify_current()
            try:
                rename_no_replace(parent, staged, parent, name)
            except FileExistsError:
                return False
            os.fsync(parent)
            return True
        finally:
            try:
                os.unlink(staged, dir_fd=parent)
            except FileNotFoundError:
                pass


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    try:
        with closing(sqlite3.connect(":memory:", autocommit=True)) as connection:
            connection.execute("PRAGMA trusted_schema = OFF")
            yield connection
    except (AttributeError, sqlite3.Error):
        raise ProvenanceError(
            "The SQLite knowledge index is unavailable. Rebuild it with local FTS5 support."
        ) from None


def _serialize(generation: str, key: bytes, projection: Projection) -> bytes:
    with _connection() as db:
        db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
        db.execute(f"PRAGMA user_version = {_SCHEMA}")
        db.execute("CREATE TABLE binding (stamp TEXT NOT NULL, term_key BLOB NOT NULL)")
        db.execute("INSERT INTO binding VALUES (?, ?)", (generation, key))
        db.execute("CREATE TABLE refs (id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE)")
        db.execute("CREATE VIRTUAL TABLE terms USING fts5(tokens, content='', tokenize='ascii')")
        for row, (fingerprint, terms) in enumerate(projection, 1):
            db.execute("INSERT INTO refs VALUES (?, ?)", (row, fingerprint))
            projected = " ".join(sorted(_token(key, term) for term in terms))
            db.execute("INSERT INTO terms(rowid, tokens) VALUES (?, ?)", (row, projected))
        return db.serialize()


def _read_key(db: sqlite3.Connection, data: bytes, generation: str) -> bytes | None:
    db.deserialize(data)
    db.execute("PRAGMA query_only = ON")
    if db.execute("PRAGMA application_id").fetchone() != (_APPLICATION_ID,) or db.execute(
        "PRAGMA user_version"
    ).fetchone() != (_SCHEMA,):
        raise ProvenanceError("The knowledge index format changed. Rebuild it.")
    header = db.execute("SELECT stamp, term_key FROM binding LIMIT 2").fetchall()
    if len(header) != 1 or header[0][0] != generation:
        return None
    key = header[0][1]
    if not isinstance(key, bytes) or len(key) != 32:
        raise ProvenanceError("The knowledge index term key is invalid. Rebuild it.")
    return key


def _verify_existing(
    location: StorageLocation, name: str, generation: str, projection: Projection
) -> None:
    try:
        existing = _load(location, name)
        if existing is not None:
            with _connection() as db:
                key = _read_key(db, existing, generation)
            if key is not None and _serialize(generation, key, projection) == existing:
                return
    except (OSError, ProvenanceError):
        pass
    raise ProvenanceError("A private knowledge index file conflicts with this generation.")


class KnowledgeIndex:
    """Index a selected canonical context, exposing only live, authorized references."""

    def __init__(self, root: Path, directory: Path, *, reader: ArtifactReader | None = None):
        self._access = KnowledgeAccess(root, reader)
        self._directory = directory

    def _binding(self, snapshot: CanonicalSnapshot) -> str:
        access = self._access
        return _hash(
            [
                access.scope.tenant_id,
                access.scope.project_id,
                str(access.root),
                access.instance,
                access.registration_sha256,
                snapshot.provider,
                snapshot.feature,
                snapshot.version,
                "internal",
            ]
        )

    def _refs(self, snapshot: CanonicalSnapshot) -> dict[str, ScopedRef]:
        refs = {_ref_key(ref): ref for ref in self._access.refs(snapshot)}
        if len(refs) > _MAX_SOURCES:
            raise ProvenanceError("Select a smaller canonical context for the knowledge index.")
        return refs

    def _allowed(self, snapshot: CanonicalSnapshot) -> dict[str, ScopedRef]:
        return {
            fingerprint: ref
            for fingerprint, ref in self._refs(snapshot).items()
            if self._access.reader.allows(ref)
        }

    def _generation(self, snapshot: CanonicalSnapshot, allowed: dict[str, ScopedRef]) -> str:
        return _hash([_SCHEMA, self._binding(snapshot), sorted(allowed)])

    def rebuild(self, *, feature: str | None = None) -> dict[str, object]:
        access = self._access
        snapshot = access.snapshot(feature)
        location = owner_storage_location(self._directory)
        allowed = self._allowed(snapshot)
        generation = self._generation(snapshot, allowed)
        projection = []
        total = 0
        for fingerprint, ref in sorted(allowed.items()):
            terms = access.terms(ref)
            if not terms:
                continue
            total += len(terms)
            if total > _MAX_TERMS:
                raise ProvenanceError("Select a smaller canonical context for the knowledge index.")
            projection.append((fingerprint, terms))
        payload = tuple(projection)
        data = _serialize(generation, secrets.token_bytes(32), payload)
        name = f"knowledge-{generation}.sqlite3"

        def verify_current() -> None:
            refreshed = access.snapshot(feature)
            current = self._allowed(refreshed)
            if self._generation(refreshed, current) != generation or any(
                access.reader.status(allowed[fingerprint]) != "current"
                for fingerprint, _ in payload
            ):
                raise ProvenanceError(
                    "The canonical knowledge context or access changed. Rebuild it."
                )
            access.assert_current()

        if not _publish(location, name, data, verify_current):
            _verify_existing(location, name, generation, payload)
            verify_current()
        return {"schema_version": _SCHEMA, "status": "indexed", "indexed_sources": len(payload)}

    def search(
        self, term: str, *, feature: str | None = None, limit: int = 50
    ) -> dict[str, object]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ProvenanceError("Knowledge search requires a limit between 1 and 100.")
        wanted = query_terms(term)
        access = self._access
        items: list[dict[str, object]] = []
        if access.internal:
            snapshot = access.snapshot(feature)
            allowed = self._allowed(snapshot)
            if allowed:
                generation = self._generation(snapshot, allowed)
                location = owner_storage_location(self._directory)
                data = _load(location, f"knowledge-{generation}.sqlite3")
                if data is not None:
                    hits = self._matches(data, generation, wanted, tuple(sorted(allowed)))
                    items = self._visible(snapshot, hits, wanted, limit, allowed, feature=feature)
            access.assert_current()
        return {
            "schema_version": _SCHEMA,
            "view": "search",
            "status": "found" if items else "unknown",
            "scope": {"tenant_id": access.scope.tenant_id, "project_id": access.scope.project_id},
            "items": items[:limit],
            "truncated": len(items) > limit,
        }

    @staticmethod
    def _matches(
        data: bytes, generation: str, wanted: tuple[str, ...], allowed: tuple[str, ...]
    ) -> tuple[str, ...]:
        with _connection() as db:
            key = _read_key(db, data, generation)
            if key is None:
                return ()
            match = " AND ".join(f'"{_token(key, word)}"' for word in wanted)
            placeholders = ",".join("?" for _ in allowed)
            hits = db.execute(
                "SELECT refs.digest FROM terms JOIN refs ON refs.id = terms.rowid "
                f"WHERE terms MATCH ? AND refs.digest IN ({placeholders}) "
                "ORDER BY refs.digest LIMIT ?",
                (match, *allowed, _MAX_SOURCES + 1),
            ).fetchall()
            if len(hits) > _MAX_SOURCES:
                raise ProvenanceError("The knowledge index exceeds its source bound. Rebuild it.")
            return tuple(
                digest for (digest,) in hits if isinstance(digest, str) and len(digest) == 64
            )

    def _visible(
        self,
        snapshot: CanonicalSnapshot,
        hits: tuple[str, ...],
        wanted: tuple[str, ...],
        limit: int,
        allowed: dict[str, ScopedRef],
        *,
        feature: str | None,
    ) -> list[dict[str, object]]:
        access = self._access
        matched = []
        for fingerprint in hits:
            ref = allowed.get(fingerprint)
            if ref is None:
                continue
            terms = access.terms(ref)
            if terms is not None and all(word in terms for word in wanted):
                matched.append(ref)
        if not matched:
            return []
        refreshed = access.snapshot(feature)
        if self._binding(refreshed) != self._binding(snapshot):
            return []
        selected = self._refs(refreshed)
        items = []
        for ref in sorted(matched, key=lambda source: (source.artifact.path, source.artifact.kind)):
            if (
                _ref_key(ref) in selected
                and access.reader.status(ref) == "current"
                and access.reader.allows(ref)
            ):
                items.append(
                    {
                        **ref.to_dict(),
                        "id": ref.artifact.path,
                        "version": ref.artifact.sha256,
                        "status": "current",
                        "view": "search",
                        "provider_version": snapshot.version,
                    }
                )
                if len(items) > limit:
                    break
        return items
