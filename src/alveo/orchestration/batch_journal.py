"""Private, registration-scoped OpenBot claims and verified proposal references."""

import os
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import TypeAdapter

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.project import _lock_project, _publish_registration, _read_managed_file
from alveo.bootstrap.workspace import _ancestor_ids
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.advisor import Digest
from alveo.orchestration.bridge_protocol import MessageClaim, TeamClaim, View, ViewReceipt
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


type _Change = (
    _Dispatch
    | _Binding
    | _Reservation
    | _Delivery
    | _Result
    | _Revision
    | TeamClaim
    | ViewReceipt
    | MessageClaim
)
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

    checkpoint: str | None = None
    receipts: dict[tuple[str, str], bool] = field(default_factory=dict)
    host: tuple[str, str, str] | None = None
    views: dict[str, View] = field(default_factory=dict)
    latest: dict[str, str] = field(default_factory=dict)

    def apply(self, change: _Change) -> None:
        """Use the same transition checks for new writes and committed history."""
        if isinstance(change, (_Binding, _Reservation, _Revision)) and self.pending:
            raise ValueError("Reconcile pending OpenBot deliveries before binding or sending.")
        if isinstance(change, TeamClaim):
            host = (change.binding, change.project, change.coordinator)
            if self.pending or (self.host and host != self.host):
                raise ValueError("Check current work and the original host.")
            self.host = host
            for view in change.additions:
                _identifier(view.agent)
                validate_task_text(view.name)
                if view.agent in self.views or len(self.views) >= 32:
                    raise ValueError("Select distinct employees within the view limit.")
                self.views[view.agent] = view
            self._verify_views()
            return
        if isinstance(change, ViewReceipt):
            prior = self.views.get(change.agent)
            if not prior or prior.token != change.token or prior.thread is not None:
                raise ValueError("Reconcile the original view.")
            self.views[change.agent] = prior.model_copy(update={"thread": change.thread})
            self._verify_views()
            return
        if isinstance(change, MessageClaim):
            linked = self.views.get(change.agent)
            if not linked or linked.thread != change.thread:
                raise ValueError("Use the employee's bound view.")
            self.apply(
                _Reservation(
                    batch=change.request,
                    items={change.key: change.request},
                    recipients={change.key: change.recipient},
                    limit=1,
                )
            )
            self.entries[change.key] = replace(self.entries[change.key], started=True)
            self.latest[change.agent] = change.key
            return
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
            receipt = (change.session, change.delivery_id)
            # Older batch-only journals did not enforce unique delivery IDs.
            portable = key in self.latest.values()
            if receipt in self.receipts and (portable or self.receipts[receipt]):
                raise ValueError("Check the original delivery. The receipt was reused.")
            self.receipts[receipt] = portable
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

    def _verify_views(self) -> None:
        assert self.host
        threads = [self.host[2], *(v.thread for v in self.views.values() if v.thread)]
        if len(set(threads)) != len(threads):
            raise ValueError("A chat cannot represent two employees.")


class BatchJournal:
    """Trusted callers review recipients, disclosure and feedback before claiming a send."""

    def __init__(self, root: Path, store: Path, *, bridge: bool = False) -> None:
        self._project = _project(root, provider=None) if bridge else _project(root)
        self._location = owner_storage_location(store)
        directory, identity = self._location
        info = self._project.root.stat()
        if (info.st_dev, info.st_ino) in _ancestor_ids(directory) | {identity}:
            raise ValueError("Keep the private batch journal outside the project.")
        self._folder = directory / "batch-replies"
        self._stream = _digest([_KIND, self._project.registration_instance])

        self._marker = f".bridge-head-{self._stream}"

    def _checkpoint(self, expected: str | None, following: str | None = None) -> None:
        # A partial restore must not turn a sent message back into an unused approval.
        with _store_dir(self._location[0], self._location) as fd:
            prior = _read_managed_file(fd, self._marker, private=True)
            if prior[0] != (expected.encode() if expected else None):
                raise ValueError("Check the original bridge journal and checkpoint.")
            if following is None:
                return
            if expected is None:
                _publish_registration(fd, following.encode(), name=self._marker)
                return
            staged = f".bridge-{uuid4().hex}.tmp"
            _publish_registration(fd, following.encode(), name=staged)
            if _read_managed_file(fd, self._marker, private=True) != prior:
                raise ValueError("The bridge checkpoint changed.")
            os.replace(staged, self._marker, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)

    def _snapshot(self) -> tuple[_State, int]:
        directory = self._location[0]
        if (
            _project(self._project.root, provider=None) != self._project
            or owner_storage_location(directory) != self._location
        ):
            raise ValueError("The project registration or batch journal changed.")
        state = _State()
        if not os.path.lexists(directory / _DATABASE_NAME):
            self._checkpoint(None)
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
                    cursor = head
                    break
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
                if isinstance(change, (TeamClaim, ViewReceipt, MessageClaim)):
                    state.checkpoint = event.event_id
                state.previous = event.event_id
                cursor = event.sequence
        self._checkpoint(state.checkpoint)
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
            self.append_locked(change, data)

    def append_locked(self, change: _Change, data: bytes | None = None) -> None:
        """Caller holds the registration lock, including the native chat observation."""
        state, head = self._snapshot()
        if isinstance(change, _Revision) and change.key in state.answers:
            read_packet(self._folder, state.answers[change.key])
        state.apply(change)
        store = LocalEventStore(self._location[0], expected_location=self._location)
        if isinstance(change, _Result) and change.answer_sha256 and data is not None:
            self._folder.mkdir(mode=0o700, exist_ok=True)
            publish_packet(self._folder, change.answer_sha256, data)
        event = self._event(state.previous, change)
        store.append(self._project.scope, event, expected_sequence=head)
        if isinstance(change, (TeamClaim, ViewReceipt, MessageClaim)):
            self._checkpoint(state.checkpoint, event.event_id)

    def roster_snapshot(self) -> _State:
        """Read employee identities and deliveries at one journal head."""
        return self._snapshot()[0]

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
