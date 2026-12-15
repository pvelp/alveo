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
from alveo.orchestration.chat_team import fingerprint
from alveo.orchestration.delegation import _cancelled
from alveo.orchestration.runs import _digest, _journal_id, _Project, _project
from alveo.storage import (
    _DATABASE_NAME,
    EventInput,
    LocalEventStore,
    StorageLocation,
    owner_storage_location,
)

_KIND = "codex.project-chat"
_ACTOR = "local-cli"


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
        self._marker = f".chat-{project.scope.project_id}"
        self._active = False
        self.last: str | None = None
        self.records: list[dict[str, JsonValue]] = []
        self._journal: LocalEventStore | None = None
        self._head = 0
        with _project_root(directory) as fd:
            self._checkpoint = _read_managed_file(fd, self._marker, private=True)
        checkpoint = self._checkpoint[0]
        if os.path.lexists(directory / _DATABASE_NAME):
            self._journal = LocalEventStore(
                directory, create=False, expected_location=self._location
            )
            self._head = self._journal.head_sequence(project.scope)
            checkpoint = self._replay(self._journal, checkpoint)
        if checkpoint is not None:
            raise ValueError("Missing chat history. Reconcile the original host threads.")

    def _replay(self, journal: LocalEventStore, checkpoint: bytes | None) -> bytes | None:
        cursor = 0
        while cursor < self._head:
            page = journal.read_events(self.project.scope, after_sequence=cursor, kinds=(_KIND,))
            if not page:
                break
            for event in page:
                payload = json.loads(
                    event.payload_json,
                    object_pairs_hook=_json_mapping,
                    parse_constant=_reject_json_constant,
                )
                if (
                    event.sequence > self._head
                    or event.actor_id != _ACTOR
                    or event.correlation_id != self.binding
                    or event.causation_id != self.last
                    or event.schema_version != 1
                    or event.revision != 1
                    or not isinstance(payload, dict)
                    or event.event_id != _digest([self.binding, self.last, payload])
                ):
                    raise ValueError("Chat history does not match the current registration.")
                self.records.append(payload)
                self.last = event.event_id
                cursor = event.sequence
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
        if not self._active:
            raise ValueError("Read the chat history again before appending.")
        self._active = False
        if (
            _project(self._root, provider=None) != self.project
            or owner_storage_location(self._store) != self._location
            or fingerprint(self.project.root, self._store) != self._team
        ):
            raise ValueError("The project registration or chat journal changed.")
        event = EventInput(
            event_id=_digest([self.binding, self.last, payload]),
            actor_id=_ACTOR,
            kind=_KIND,
            correlation_id=self.binding,
            causation_id=self.last,
            payload=payload,
        )
        directory = self._location[0]
        with _project_root(directory) as fd:
            self._check_checkpoint(fd)
            journal = self._journal or LocalEventStore(directory, expected_location=self._location)
            journal.append(self.project.scope, event, expected_sequence=self._head)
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
        log = ChatLog(root, store, project)
        log._active = True
        try:
            yield log
        finally:
            log._active = False
