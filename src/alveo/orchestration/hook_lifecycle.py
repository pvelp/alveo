"""Private lifecycle receipts for facts already established by a trusted producer."""

import hashlib
import json
from typing import Annotated

from pydantic import StringConstraints

from alveo.config.models import ConfigModel
from alveo.storage import EventInput, LocalEventStore, ProjectScope, StoredEvent

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]

SOURCES = {
    "team.proposal": ("local-hook-owner", None),
    "project.attached": ("local-hook-owner", None),
    "context.compacted": ("context-assembler", "run.planned"),
    "memory.before_write": ("learning-collector", "scheduler.task-state"),
    "release.verified": ("release-verifier", "quality.consistency-reviewed"),
}


class _Receipt(ConfigModel):
    registration_instance: Digest
    subject_sha256: Digest


def receipt(
    scope: ProjectScope, registration: str, kind: str, subject: str, cause: str | None = None
) -> EventInput:
    """Bind the registration and subject without copying paths, commands or record text."""
    actor, parent = SOURCES[kind]
    if (parent is None) != (cause is None):
        raise ValueError("Invalid lifecycle receipt source.")
    payload = _Receipt(registration_instance=registration, subject_sha256=subject)
    key = json.dumps([scope.tenant_id, scope.project_id, registration, kind, subject, cause])
    return EventInput(
        event_id="lifecycle-" + hashlib.sha256(key.encode()).hexdigest(),
        kind=kind,
        actor_id=actor,
        correlation_id="lifecycle-" + registration,
        causation_id=cause,
        payload=payload.model_dump(mode="json"),
    )


def current_receipt(store: LocalEventStore, registration: str, row: StoredEvent) -> bool:
    data = _Receipt.model_validate_json(row.payload_json)
    expected = receipt(
        row.scope, data.registration_instance, row.kind, data.subject_sha256, row.causation_id
    )
    if (
        expected.schema_version != row.schema_version
        or expected.event_id != row.event_id
        or expected.actor_id != row.actor_id
        or expected.correlation_id != row.correlation_id
    ):
        raise ValueError("Lifecycle receipt differs from the committed binding.")
    if data.registration_instance != registration:
        return False
    if row.causation_id:
        parent = store.get_event(row.scope, row.causation_id)
        if parent is None or parent.kind != SOURCES[row.kind][1] or parent.sequence >= row.sequence:
            raise ValueError("Lifecycle receipt has an invalid source.")
        if parent.kind == "run.planned":
            from alveo.orchestration.runs import _receipt

            plan = _receipt(store, parent)
            binding = plan.get("feature_binding")
            return (
                parent.schema_version == 1
                and plan.get("provider") == "spec-kit"
                and isinstance(binding, dict)
                and binding.get("registration_instance") == registration
            )
        if parent.kind == "scheduler.task-state":
            from alveo.learning.experience import _outcome

            task = _outcome(parent)
            return (
                parent.schema_version == 1
                and task is not None
                and task.package.frozen_inputs is not None
                and task.package.frozen_inputs.registration_instance == registration
            )
    return True


def _check_release_chain(
    store: LocalEventStore, candidate: StoredEvent, release: StoredEvent, procedure: str
) -> None:
    """Check committed history only. Signing authority is enforced at promotion time."""
    from alveo.learning.promotion import Record, State, transition

    # Private release is exactly the fourth transition. Later monitoring and
    # withdrawal cannot rewrite or authorize this historical observation.
    rows = store.read_events(release.scope, correlation_id=release.correlation_id, limit=4)
    if len(rows) != 4 or rows[-1] != release or rows[0].sequence <= candidate.sequence:
        raise ValueError("The private release has no complete approval chain.")
    previous = None
    state: State = "pending-review"
    policy = None
    domain = None
    actors = {candidate.actor_id}
    for event in rows:
        record = Record.model_validate_json(event.payload_json)
        command = record.command
        if domain is None:
            domain = command.domain
        allowed, result = transition(domain, command.action)
        if (
            command.domain != domain
            or event.schema_version != 1
            or event.kind != "learning.private-promotion"
            or event.event_id != record.revision
            or event.actor_id != command.actor
            or command.actor in actors
            or event.causation_id != (previous or candidate.event_id)
            or command.previous != previous
            or command.receipt != candidate.event_id
            or command.procedure_sha256 != procedure
            or (policy is not None and policy != command.authority_sha256)
            or state not in allowed
            or command.result != result
            or (command.evidence_sha256 is not None) != (command.action == "evaluate")
            or command.observation is not None
        ):
            raise ValueError("The private release differs from the approved promotion chain.")
        previous = record.revision
        policy = command.authority_sha256
        actors.add(command.actor)
        state = command.result


def skill_transition(store: LocalEventStore, registration: str, row: StoredEvent) -> str | None:
    """Classify a committed, registration-bound candidate or private promotion."""
    from alveo.learning.candidate import _KIND, _procedure_id, _Stored
    from alveo.learning.experience import _digest
    from alveo.learning.promotion import Record
    from alveo.learning.sanitize import Procedure

    candidate = row
    if row.kind == "learning.private-promotion":
        record = Record.model_validate_json(row.payload_json)
        cmd = record.command
        if cmd.action != "promote" or cmd.result != "released-private":
            return None
        source = store.get_event(row.scope, cmd.receipt)
        if (
            source is None
            or source.sequence >= row.sequence
            or row.schema_version != 1
            or row.event_id != record.revision
            or row.actor_id != cmd.actor
            or row.causation_id != cmd.previous
        ):
            raise ValueError("Invalid promotion event identity.")
        candidate = source
    if candidate.correlation_id != "learning-candidates-" + registration:
        return None
    data = _Stored.model_validate_json(candidate.payload_json)
    if (
        candidate.schema_version != 1
        or candidate.kind != _KIND
        or data.registration_instance != registration
        or candidate.event_id != data.identifier(candidate.actor_id)
        or not data.sources
        or candidate.causation_id != data.cause
    ):
        raise ValueError("Invalid candidate event identity.")
    if data.sources[0].event_id.startswith("chat-"):
        from alveo.orchestration.chat_accept import _RECEIPT

        parent = store.get_event(candidate.scope, data.cause)
        if (
            parent is None
            or parent.kind != _RECEIPT
            or parent.actor_id != "local-cli"
            or parent.schema_version != 1
            or parent.revision != 1
            or parent.sequence >= candidate.sequence
        ):
            raise ValueError("Invalid candidate application receipt.")
    if data.reasons or data.procedure_id is None:
        return None
    body = store.get_event(row.scope, data.procedure_id)
    if (
        body is None
        or body.event_id != _procedure_id(registration, data.input_sha256)
        or body.sequence >= candidate.sequence
        or body.kind != "learning.candidate-procedure"
        or body.correlation_id != "learning-procedures-" + registration
        or body.actor_id != "learning-sanitizer"
    ):
        raise ValueError("Invalid candidate procedure binding.")
    proc = Procedure.model_validate_json(body.payload_json)
    if _digest(proc.model_dump(mode="json")) != data.input_sha256:
        raise ValueError("The candidate procedure changed.")
    if proc.kind != "skill":
        return None
    if candidate is row:
        return "skill.proposed"
    if (
        row.correlation_id
        != "learning-promotion-" + _digest([registration, proc.kind, proc.id, proc.version])
        or cmd.procedure_sha256 != data.input_sha256
    ):
        raise ValueError("The promoted procedure differs from the original candidate.")
    _check_release_chain(store, candidate, row, data.input_sha256)
    return "skill.released"
