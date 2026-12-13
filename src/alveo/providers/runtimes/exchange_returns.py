"""Authenticated local result receipts. Never apply returned files to a project."""

import hashlib
import json
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.learning.promotion import verify_signature
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import task_packet
from alveo.providers.runtimes.exchange import Digest, Exchange, Filename
from alveo.security.intake import _read_file
from alveo.security.secrets import validate_task_text
from alveo.storage import EventInput, StorageLocation, StoredEvent, owner_storage_location

type References = Annotated[tuple[StableId, ...], Field(max_length=32)]
_LIMIT = 64


class Change(ConfigModel):
    name: Filename
    sha256: Digest


class Result(ConfigModel):
    schema_version: SchemaV1
    package: Digest
    run_id: Digest
    previous: Digest
    actor: StableId
    state: Literal["in-progress", "blocked", "review", "done"]
    source_sha256: Digest
    base_revision: str | None
    changes: Annotated[tuple[Change, ...], Field(max_length=8)]
    satisfied: References
    unresolved: References
    blockers: References
    next_action: StableId
    submitted_at: int


class Signed(ConfigModel):
    body: Result
    signature: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{128}$")]

    def event(self, task: Exchange, previous: StoredEvent, last: Result | None) -> EventInput:
        body = self.body
        review = body.state == "done"
        task.policy.require(task.plan.scope, "review" if review else "return", task.pin)
        signer = task.policy.reviewer if review else task.policy.worker
        raw = json.dumps(
            body.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode()
        verify_signature(b"alveo-exchange-v1\x00" + raw, signer, bytes.fromhex(self.signature))
        earliest = last.submitted_at if last else task.packet.issued
        if (
            body.package != task.packet.digest
            or body.run_id != task.packet.run_id
            or body.actor != signer.actor
            or body.previous != previous.event_id
            or body.source_sha256 != task.packet.source_sha256
            or body.base_revision != task.base_revision
            or not earliest <= body.submitted_at <= task_packet._now()
        ):
            raise ValueError("The signed result is stale or belongs to another task.")
        if (last and last.state in ("review", "done") and not review) or (
            review and (not last or last.state != "review" or last.changes != body.changes)
        ):
            raise ValueError("Independent acceptance requires the exact pending work.")
        for value in (body.next_action, *body.unresolved, *body.blockers):
            validate_task_text(value)
        names = tuple(change.name for change in body.changes)
        if (
            not set(names) <= set(task.policy.outputs)
            or not set(body.satisfied).isdisjoint(body.unresolved)
            or not set(body.satisfied) <= set(task.criteria)
            or any(
                len(set(ids)) != len(ids)
                for ids in (names, body.satisfied, body.unresolved, body.blockers)
            )
            or body.state == "blocked"
            and not body.blockers
        ):
            raise ValueError("Invalid change, criterion or blocker references.")
        if body.state in ("review", "done") and (
            body.satisfied != task.criteria
            or names != task.policy.outputs
            or body.unresolved
            or body.blockers
        ):
            raise ValueError(
                "Resolve outstanding work and provide every declared output and criterion."
            )
        record = self.model_dump(mode="json")
        return EventInput(
            event_id=_digest(["exchange-return-v1", record]),
            kind="exchange.returned",
            actor_id=body.actor,
            correlation_id=body.package,
            causation_id=previous.event_id,
            payload=record,
        )


def _signed(raw: bytes) -> Signed:
    try:
        return Signed.model_validate_json(json.dumps(decode_document(raw, as_json=True)))
    except (ValueError, RecursionError):
        raise ValueError("Invalid signed exchange result.") from None


def _verify_files(folder: StorageLocation, record: Signed, raw: bytes) -> None:
    for change in record.body.changes:
        data = _read_file(folder[0] / change.name, 65536, trusted=True)
        if hashlib.sha256(data).hexdigest() != change.sha256:
            raise ValueError("The returned artifact differs from its signed hash.")
        validate_task_text(data.decode("utf-8"))
    if (
        owner_storage_location(folder[0]) != folder
        or _read_file(folder[0] / "result.json", 16384, trusted=True) != raw
    ):
        raise ValueError("The return directory or result changed during verification.")


def receive(
    task: Exchange,
    ready: StoredEvent,
    report: dict[str, object],
    folder: StorageLocation | None,
    current: Callable[[], None],
) -> dict[str, object]:
    scope = task.plan.scope
    head = task.store.head_sequence(scope)
    rows = task.store.read_events(
        scope, correlation_id=task.packet.digest, kinds=("exchange.returned",), limit=_LIMIT + 1
    )
    if len(rows) > _LIMIT:
        raise ValueError("Too many result receipts for this packet.")
    previous = ready
    latest = None
    for row in rows:
        signed = _signed(row.payload_json.encode())
        event = signed.event(task, previous, latest.body if latest else None)
        if (
            row.actor_id != event.actor_id
            or row.causation_id != event.causation_id
            or row.event_id != event.event_id
            or row.schema_version != 1
            or row.sequence <= previous.sequence
        ):
            raise ValueError("The signed exchange history is inconsistent.")
        previous, latest = row, signed
    if folder:
        raw = _read_file(folder[0] / "result.json", 16384, trusted=True)
        incoming = _signed(raw)
        if incoming != latest:
            if len(rows) >= _LIMIT:
                raise ValueError("The exchange has reached its receipt limit.")
            event = incoming.event(task, previous, latest.body if latest else None)
        _verify_files(folder, incoming, raw)
        current()
        _verify_files(folder, incoming, raw)
        if incoming != latest:
            previous = task.store.append(scope, event, expected_sequence=head)
            latest = incoming
    if latest:
        result = latest.body
        report.update(
            state=result.state,
            event_id=previous.event_id,
            accepted=result.state == "done",
            result=result.model_dump(mode="json"),
        )
    return report
