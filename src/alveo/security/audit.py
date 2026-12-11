"""Read redacted effect decisions from their atomically committed journal records."""

import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import astuple, dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import StringConstraints

from alveo.config.models import ConfigModel
from alveo.security.authority import AuthorityRole, AuthorityRoster
from alveo.security.policy import Principal, Resource
from alveo.storage import EventInput, LocalEventStore, ProjectScope, StoredEvent

type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Decision = Literal[
    "dispatch-authorized", "dispatch-denied", "unknown", "not-applied", "applied", "revoked"
]

_DECISIONS: dict[str, _Decision] = {
    "effect.dispatch-claimed": "dispatch-authorized",
    "effect.dispatch-unknown": "unknown",
    "effect.not-applied": "not-applied",
    "effect.consumed": "applied",
    "effect.retired-prepared": "revoked",
    "hooks.denied": "dispatch-denied",
}
_AUDITED_VERSION = 2
_RETENTION = timedelta(days=90)


class AuditError(ValueError):
    """Audit access or stored record integrity could not be verified."""


class _Redacted(ConfigModel):
    decision: _Decision
    resource_sha256: _Digest
    approval_sha256: _Digest
    effect_sha256: _Digest
    evidence_sha256: _Digest | None
    recorded_at: str


class _Stamp(_Redacted):
    registration_instance: _Digest | None
    integrity_sha256: _Digest


class AuditEntry(_Redacted):
    sequence: int
    actor_sha256: _Digest


@dataclass(frozen=True, slots=True)
class AuditPage:
    entries: tuple[AuditEntry, ...]
    after_sequence: int


def _digest(data: object) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    ).hexdigest()


def _identity(event: EventInput | StoredEvent) -> tuple[str, str, str, str, str | None]:
    return (event.event_id, event.actor_id, event.kind, event.correlation_id, event.causation_id)


def bind_effect_audit(
    scope: ProjectScope,
    event: EventInput,
    *,
    resource: Resource,
    approval_ref: str,
    evidence_ref: str | None,
    registration_instance: str | None,
    effect_key: str | None = None,
    recorded_at: datetime | None = None,
) -> EventInput:
    """Stamp the exact transition before SQLite commits it; persist no extra raw references."""
    decision = _DECISIONS.get(event.kind)
    if (
        decision is None
        or event.schema_version != 1
        or "audit" in event.payload
        or (resource.tenant_id, resource.project_id) != astuple(scope)
        or not approval_ref
    ):
        raise AuditError("The audit transition requires exact scoped effect evidence.")
    keys = astuple(scope)
    clock = datetime.now(UTC) if recorded_at is None else recorded_at
    if clock.utcoffset() is None:
        raise AuditError("The audit transition requires a timezone-aware clock.")
    fields = {
        "decision": decision,
        "resource_sha256": _digest([keys, "resource", astuple(resource)]),
        "approval_sha256": _digest([keys, "approval", approval_ref]),
        "effect_sha256": _digest([keys, "effect", effect_key or event.correlation_id]),
        "evidence_sha256": _digest([keys, "evidence", evidence_ref]) if evidence_ref else None,
        "registration_instance": registration_instance,
        "recorded_at": clock.astimezone(UTC).isoformat(),
    }
    stamp = _Stamp.model_validate(
        {
            **fields,
            "integrity_sha256": _digest([keys, _identity(event), event.payload, fields]),
        }
    )
    return replace(
        event,
        payload={**event.payload, "audit": stamp.model_dump(mode="json")},
        schema_version=_AUDITED_VERSION,
    )


def _verified_stamp(event: StoredEvent) -> _Stamp | None:
    try:
        body = json.loads(event.payload_json)
        if not isinstance(body, dict):
            raise ValueError("Invalid event payload")
        if event.schema_version == 1 and "audit" not in body:
            return None
        audit = _Stamp.model_validate(body.pop("audit", None))
        redacted = audit.model_dump(mode="json", exclude={"integrity_sha256"})
        expected = _digest([astuple(event.scope), _identity(event), body, redacted])
        if (
            event.schema_version != _AUDITED_VERSION
            or _DECISIONS.get(event.kind) != audit.decision
            or not hmac.compare_digest(audit.integrity_sha256, expected)
            or datetime.fromisoformat(audit.recorded_at).utcoffset() != timedelta()
        ):
            raise ValueError("Invalid event digest")
    except (ValueError, RecursionError):
        raise AuditError("The committed effect audit failed its integrity check.") from None
    return audit


def verify_effect_audit(event: StoredEvent) -> datetime | None:
    """Return the sealed clock or fail closed on damaged audit metadata."""
    stamp = _verified_stamp(event)
    return datetime.fromisoformat(stamp.recorded_at) if stamp is not None else None


class AuditJournal:
    """Bounded redacted view for an authenticated owner or independent project reviewer."""

    def __init__(
        self, store: LocalEventStore, *, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._store = store
        self._clock = clock

    def page(
        self,
        scope: ProjectScope,
        reader: Principal,
        roster: AuthorityRoster,
        *,
        registration_instance: str | None,
        after_sequence: int = 0,
        limit: int = 50,
    ) -> AuditPage:
        if (reader.tenant_id, reader.project_id) != astuple(scope) or not any(
            roster.has_role(reader, role)
            for role in (AuthorityRole.HUMAN_APPROVER, AuthorityRole.REVIEWER)
        ):
            raise AuditError("Project audit access requires an authenticated owner or reviewer.")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AuditError("The audit page limit must be between 1 and 100.")
        clock = self._clock()
        if clock.utcoffset() is None:
            raise AuditError("Audit retention requires a timezone-aware clock.")
        rows = self._store.read_events(
            scope, after_sequence=after_sequence, limit=limit, kinds=tuple(_DECISIONS)
        )
        entries = []
        for row in rows:
            stamp = _verified_stamp(row)
            if stamp is None or stamp.registration_instance != registration_instance:
                continue
            if clock - _RETENTION <= datetime.fromisoformat(stamp.recorded_at) <= clock:
                entries.append(
                    AuditEntry.model_validate(
                        {
                            **stamp.model_dump(
                                mode="json", exclude={"registration_instance", "integrity_sha256"}
                            ),
                            "sequence": row.sequence,
                            "actor_sha256": _digest([astuple(scope), "actor", row.actor_id]),
                        }
                    )
                )
        return AuditPage(tuple(entries), rows[-1].sequence if rows else after_sequence)
