"""Private, registration-bound event history for local project chats."""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pydantic import JsonValue

from alveo.bootstrap.project import (
    _lock_project,
    _project_root,
    _publish_registration,
    _read_managed_file,
)
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.orchestration.chat_session import VerifiedRows, check_binding, stage
from alveo.orchestration.chat_team import fingerprint
from alveo.orchestration.delegation import _cancelled
from alveo.orchestration.runs import _digest, _journal_id, _Project, _project
from alveo.storage import (
    _DATABASE_NAME,
    EventInput,
    LocalEventStore,
    StorageLocation,
    StoredEvent,
    owner_storage_location,
)

_KIND = "codex.project-chat"
_ACTOR = "local-cli"
_MAX_VERIFIED_ROWS = 512
_MAX_VERIFIED_CHARS = 16_384


def host_record(payload: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """Only the first task in a grouped reply owns the host turn."""
    if payload.get("kind") == "group-report":
        reports = payload.get("reports")
        if isinstance(reports, list) and reports and isinstance(reports[0], dict):
            return reports[0]
    return payload


class ChatLog:
    """One locked snapshot. The coordinator validates each operation's payload."""

    def __init__(self, root: Path, store: Path, project: _Project) -> None:
        self.project = project
        self._root = root
        self._store = store
        self._location = owner_storage_location(store)
        directory, identity = self._location
        info = project.root.stat()
        if (info.st_dev, info.st_ino) in _ancestor_ids(directory) | {identity}:
            raise ValueError("Keep the private chat journal outside the project.")
        self._team = fingerprint(project.root, store)
        self.binding = _digest(
            [
                _KIND,
                project.scope.project_id,
                project.registration_digest,
                project.registration_instance,
                _journal_id(self._location),
                *([self._team] if self._team is not None else []),
            ]
        )
        verified = check_binding(self.binding, info.st_dev, info.st_ino)
        self._marker = f".chat-{project.scope.project_id}"
        self._active = False
        self.last: str | None = None
        self.records: list[dict[str, JsonValue]] = []
        self.record_sequences: list[int] = []
        self.record_times: dict[int, str] = {}
        self.running_since: dict[str, str] = {}
        self.integrations: dict[str, tuple[int, str]] = {}
        self._journal: LocalEventStore | None = None
        self._head = 0
        with _project_root(directory) as fd:
            self._checkpoint = _read_managed_file(fd, self._marker, private=True)
        checkpoint = self._checkpoint[0]
        if os.path.lexists(directory / _DATABASE_NAME):
            self._journal = LocalEventStore(
                directory, create=False, expected_location=self._location
            )
            with self._journal._kind_snapshot(project.scope, _KIND) as (head, events):
                self._head = head
                checkpoint = self._replay(events, checkpoint, verified)
        if checkpoint is not None:
            raise ValueError("Missing chat history. Reconcile the original host threads.")

    def _replay(
        self, events: Iterator[StoredEvent], checkpoint: bytes | None, verified: VerifiedRows | None
    ) -> bytes | None:
        strict = json.JSONDecoder(
            object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        for event in events:
            if (
                event.sequence > self._head
                or event.actor_id != _ACTOR
                or event.correlation_id != self.binding
                or event.causation_id != self.last
                or event.schema_version != 1
                or event.revision != 1
            ):
                raise ValueError("Chat history does not match the current registration.")
            if verified is not None and verified.get(event.sequence) == event:
                # The exact JSON already passed strict decoding and the chain digest.
                # Decode again to give this snapshot its own mutable containers.
                payload = json.loads(event.payload_json)
            else:
                payload = strict.decode(event.payload_json)
                if not isinstance(payload, dict) or event.event_id != _digest(
                    [self.binding, self.last, payload]
                ):
                    raise ValueError("Chat history does not match the current registration.")
                if (
                    verified is not None
                    and len(verified) < _MAX_VERIFIED_ROWS
                    and len(event.payload_json) <= _MAX_VERIFIED_CHARS
                ):
                    verified[event.sequence] = event
            if payload.get("stage") == "integrate" and payload.get("state") == "passed":
                self.integrations[str(payload.get("key"))] = (event.sequence, event.event_id)
            self.records.append(payload)
            self.record_sequences.append(event.sequence)
            self.record_times[event.sequence] = event.created_at
            record = host_record(payload)
            if record.get("kind") in ("report", "reminder", "reference"):
                token = str(record.get("token"))
                if record.get("state") == "running":
                    self.running_since.setdefault(token, event.created_at)
                else:
                    self.running_since.pop(token, None)
            self.last = event.event_id
            # A crash can leave a committed event ahead of the last acknowledgement.
            if checkpoint == event.event_id.encode():
                checkpoint = None
        return checkpoint

    def _check_checkpoint(self, fd: int) -> None:
        if _read_managed_file(fd, self._marker, private=True) != self._checkpoint:
            raise ValueError("The chat journal checkpoint changed.")

    @property
    def location(self) -> StorageLocation:
        return self._location

    def cancelled(self, parent: str) -> bool:
        return _cancelled(self._journal, self.project.scope, parent)

    def append(self, payload: dict[str, JsonValue]) -> None:
        """Commit one screened operation before returning it to the host."""
        self._commit(payload, None)

    def append_pair(self, payload: dict[str, JsonValue], receipt: dict[str, JsonValue]) -> None:
        """Commit a reservation and its local receipt at one reviewed journal head."""
        if not isinstance(receipt, dict):
            raise ValueError("A paired chat write requires a receipt object.")
        self._commit(payload, receipt)

    def _event(self, payload: dict[str, JsonValue], cause: str | None) -> EventInput:
        return EventInput(
            event_id=_digest([self.binding, cause, payload]),
            actor_id=_ACTOR,
            kind=_KIND,
            correlation_id=self.binding,
            causation_id=cause,
            payload=payload,
        )

    def _commit(self, payload: dict[str, JsonValue], receipt: dict[str, JsonValue] | None) -> None:
        if not self._active:
            raise ValueError("Read the chat history again before appending.")
        self._active = False
        if (
            _project(self._root, provider=None) != self.project
            or owner_storage_location(self._store) != self._location
            or fingerprint(self.project.root, self._store) != self._team
        ):
            raise ValueError("The project registration or chat journal changed.")
        event = self._event(payload, self.last)
        directory = self._location[0]
        with _project_root(directory) as fd:
            self._check_checkpoint(fd)
            journal = self._journal or LocalEventStore(directory, expected_location=self._location)
            with stage("journal_append"):
                if receipt is None:
                    journal.append(self.project.scope, event, expected_sequence=self._head)
                else:
                    following = self._event(receipt, event.event_id)
                    journal._append(
                        self.project.scope, event, expected_sequence=self._head, following=following
                    )
                    event = following
            self._check_checkpoint(fd)
            if self._checkpoint[0] is None:
                _publish_registration(fd, event.event_id.encode(), name=self._marker)
                return
            staged = f".chat-{uuid4().hex}.tmp"
            _publish_registration(fd, event.event_id.encode(), name=staged)
            self._check_checkpoint(fd)
            os.replace(staged, self._marker, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)


@contextmanager
def chat_history(root: Path, store: Path) -> Iterator[ChatLog]:
    """Serialize a read and optional conditional append under the project lock."""
    project = _project(root, provider=None)
    if project.kind != "software":
        raise ValueError("Project chats require a registered software project.")
    with _lock_project(project.root):
        if _project(root, provider=None) != project:
            raise ValueError("The project registration changed.")
        with stage("history"):
            log = ChatLog(root, store, project)
        log._active = True
        try:
            yield log
        finally:
            log._active = False
