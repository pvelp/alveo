"""Private, registration-scoped OpenBot claims and verified proposal references."""

import os
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from alveo.bootstrap.project import _lock_project
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest
from alveo.orchestration.runs import _digest, _project
from alveo.providers.runtimes._packet_store import publish_packet, read_packet
from alveo.providers.runtimes.desktop import _identifier
from alveo.security.secrets import validate_task_text
from alveo.storage import _DATABASE_NAME, EventInput, LocalEventStore, owner_storage_location

_KIND = "openbot.batch"
_ACTOR = "local-cli"


@dataclass(frozen=True, slots=True)
class Entry:
    batch: str
    attempt: int
    request: str
    status: Literal["pending", "review", "invalid"]
    answer: str | None
    recipient: str
    delivery_id: str | None = None
    session: str | None = None
    started: bool = False


class _Binding(ConfigModel):
    role: StableId
    agent_id: str
    name: str


class _Reservation(ConfigModel):
    batch: Digest
    items: dict[Digest, Digest]
    recipients: dict[Digest, Digest]
    limit: int


class _Delivery(ConfigModel):
    key: Digest
    request: Digest
    delivery_id: str
    session: Digest


class _Result(ConfigModel):
    key: Digest
    request: Digest
    answer_sha256: Digest | None


class _Revision(ConfigModel):
    key: Digest
    previous: Digest
    request: Digest


class _Dispatch(ConfigModel):
    key: Digest
    request: Digest
    action: Literal["start", "withdraw"]


type _Change = _Dispatch | _Binding | _Reservation | _Delivery | _Result | _Revision
_CHANGE = TypeAdapter(_Change)


@dataclass
class _State:
    previous: str | None = None
    bindings: dict[str, tuple[str, str]] = field(default_factory=dict)
    entries: dict[str, Entry] = field(default_factory=dict)
    answers: dict[str, str] = field(default_factory=dict)
    attempts: dict[str, set[str]] = field(default_factory=dict)
    remaining: dict[str, int] = field(default_factory=dict)
    pending: set[str] = field(default_factory=set)

    def apply(self, change: _Change) -> None:
        """Use the same transition checks for new writes and committed history."""
        if isinstance(change, (_Binding, _Reservation, _Revision)) and self.pending:
            raise ValueError("Reconcile pending OpenBot deliveries before binding or sending.")
        if isinstance(change, _Binding):
            _identifier(change.agent_id)
            validate_task_text(change.name)
            if not change.name.isprintable() or len(change.name) > 80:
                raise ValueError("Invalid OpenBot agent name.")
            self.bindings[change.role] = (change.agent_id, change.name)
            return
        if isinstance(change, _Reservation):
            if not change.items or change.items.keys() != change.recipients.keys():
                raise ValueError("Every batch needs tasks with exact recipients.")
            if len(set(change.recipients.values())) != len(change.items):
                raise ValueError("Each OpenBot task in a batch needs a distinct recipient.")
            if change.batch in self.remaining or self.entries.keys() & change.items.keys():
                raise ValueError("This batch or task has already been reserved.")
            if change.limit < len(change.items):
                raise ValueError("The call budget cannot cover the initial batch.")
            self.remaining[change.batch] = change.limit - len(change.items)
            self.pending.update(change.items)
            for key, request in change.items.items():
                self.attempts[key] = {request}
                self.entries[key] = Entry(
                    change.batch, 1, request, "pending", None, change.recipients[key]
                )
            return

        key = change.key
        entry = self.entries.get(key)
        if entry is None:
            raise ValueError("No OpenBot reservation exists for this task.")
        if isinstance(change, _Revision):
            if change.previous != entry.request or change.request in self.attempts[key]:
                raise ValueError("Review the current attempt before requesting a new correction.")
            if not self.remaining[entry.batch]:
                raise ValueError("The original batch call budget is exhausted.")
            self.remaining[entry.batch] -= 1
            self.pending.add(key)
            self.attempts[key].add(change.request)
            self.answers.pop(key, None)
            self.entries[key] = Entry(
                entry.batch, entry.attempt + 1, change.request, "pending", None, entry.recipient
            )
            return
        if entry.status != "pending" or change.request != entry.request:
            raise ValueError("This is not the pending OpenBot attempt.")
        if isinstance(change, _Dispatch):
            if entry.started or entry.delivery_id is not None:
                raise ValueError("This attempt may already be in progress.")
            if change.action == "start":
                self.entries[key] = replace(entry, started=True)
            elif entry.attempt == 1:
                self.pending.remove(key)
                del self.entries[key]
                del self.attempts[key]
            else:
                self.pending.remove(key)
                self.entries[key] = replace(entry, status="invalid")
            return
        if isinstance(change, _Delivery):
            if entry.delivery_id is not None:
                raise ValueError("This attempt already has a delivery.")
            self.entries[key] = replace(
                entry, delivery_id=_identifier(change.delivery_id), session=change.session
            )
            return
        self.pending.remove(key)
        if change.answer_sha256 is None:
            self.entries[key] = replace(entry, status="invalid")
        else:
            self.answers[key] = change.answer_sha256
            self.entries[key] = replace(entry, status="review")


class BatchJournal:
    """Trusted callers review recipients, disclosure and feedback before claiming a send."""

    def __init__(self, root: Path, store: Path) -> None:
        self._project = _project(root)
        self._location = owner_storage_location(store)
        directory, identity = self._location
        info = self._project.root.stat()
        if (info.st_dev, info.st_ino) in _ancestor_ids(directory) | {identity}:
            raise ValueError("Keep the private batch journal outside the project.")
        self._folder = directory / "batch-replies"
        self._stream = _digest([_KIND, self._project.registration_instance])

    def _snapshot(self) -> tuple[_State, int]:
        directory = self._location[0]
        if (
            _project(self._project.root) != self._project
            or owner_storage_location(directory) != self._location
        ):
            raise ValueError("The project registration or batch journal changed.")
        state = _State()
        if not os.path.lexists(directory / _DATABASE_NAME):
            return state, 0
        store = LocalEventStore(directory, create=False, expected_location=self._location)
        scope = self._project.scope
        head = store.head_sequence(scope)
        cursor = 0
        while cursor < head:
            page = store.read_events(scope, after_sequence=cursor, correlation_id=self._stream)
            if not page:
                break
            for event in page:
                if event.sequence > head:
                    return state, head
                change = _CHANGE.validate_json(event.payload_json)
                if (
                    event.kind != _KIND
                    or event.actor_id != _ACTOR
                    or event.schema_version != 1
                    or event.causation_id != state.previous
                    or event.event_id != self._event(state.previous, change).event_id
                ):
                    raise ValueError("The OpenBot batch journal cannot be verified.")
                state.apply(change)
                state.previous = event.event_id
                cursor = event.sequence
        return state, head

    def _event(self, previous: str | None, change: _Change) -> EventInput:
        payload = change.model_dump(mode="json")
        return EventInput(
            event_id=_digest([self._stream, previous, payload]),
            actor_id=_ACTOR,
            kind=_KIND,
            correlation_id=self._stream,
            causation_id=previous,
            payload=payload,
        )

    def _write(self, change: _Change, data: bytes | None = None) -> None:
        with _lock_project(self._project.root):
            state, head = self._snapshot()
            if isinstance(change, _Revision) and change.key in state.answers:
                read_packet(self._folder, state.answers[change.key])
            state.apply(change)
            store = LocalEventStore(self._location[0], expected_location=self._location)
            if isinstance(change, _Result) and change.answer_sha256 and data is not None:
                self._folder.mkdir(mode=0o700, exist_ok=True)
                publish_packet(self._folder, change.answer_sha256, data)
            store.append(
                self._project.scope, self._event(state.previous, change), expected_sequence=head
            )

    def bindings(self) -> dict[str, tuple[str, str]]:
        return self._snapshot()[0].bindings

    def bind(self, role: str, agent_id: str, name: str) -> None:
        self._write(_Binding(role=role, agent_id=agent_id, name=name))

    def reserve(
        self, batch: str, items: dict[str, str], limit: int, *, recipients: dict[str, str]
    ) -> None:
        self._write(_Reservation(batch=batch, items=items, recipients=recipients, limit=limit))

    def record(self, key: str) -> Entry | None:
        state, _ = self._snapshot()
        entry = state.entries.get(key)
        if entry and key in state.answers:
            return replace(entry, answer=read_packet(self._folder, state.answers[key]).decode())
        return entry

    def start(self, key: str, request: str) -> None:
        self._write(_Dispatch(key=key, request=request, action="start"))

    def withdraw(self, key: str, request: str) -> None:
        self._write(_Dispatch(key=key, request=request, action="withdraw"))

    def delivered(self, key: str, request: str, delivery_id: str, session: str) -> None:
        self._write(_Delivery(key=key, request=request, delivery_id=delivery_id, session=session))

    def finish(self, key: str, request: str, answer: str | None) -> None:
        if answer is None:
            self._write(_Result(key=key, request=request, answer_sha256=None))
            return
        validate_task_text(answer)
        data = answer.encode()
        self._write(_Result(key=key, request=request, answer_sha256=sha256(data).hexdigest()), data)

    def revise(self, key: str, previous: str, request: str) -> None:
        self._write(_Revision(key=key, previous=previous, request=request))
