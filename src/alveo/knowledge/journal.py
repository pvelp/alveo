"""Owner-local draft provenance, stale work and pending change proposals."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints

from alveo.bootstrap.project import _lock_project, registration_status
from alveo.config.models import ConfigModel, StableId, _check_version
from alveo.providers.specs.speckit import ArtifactRef, read_speckit_context
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
)

from .provenance import ArtifactReader, Audience, Claim, DerivedArtifact, ProvenanceError, ScopedRef
from .reconcile import propose_change, reconcile

if TYPE_CHECKING:
    from alveo.quality.drift import DriftJournal


_STREAM = "knowledge-provenance-v1"
_PROPOSALS = "knowledge-proposals-v1"
_DRAFT = "knowledge.draft-recorded"
_STALE = "knowledge.stale-queued"
_PROPOSED = "knowledge.proposal-queued"
_ACTOR = "local-knowledge-owner"
_MAX_RETRIES = 8

type _Schema = Annotated[Literal[1], BeforeValidator(_check_version)]
type _Text = Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class ReferenceInput(ConfigModel):
    kind: StableId
    path: _Text
    sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]

    def ref(self, scope: ProjectScope, audience: Audience) -> ScopedRef:
        return ScopedRef(scope, audience, ArtifactRef(self.kind, self.path, self.sha256))


class ClaimInput(ConfigModel):
    id: StableId
    statement: _Text
    requirements: Annotated[tuple[_Text, ...], Field(min_length=1, max_length=16, strict=False)]
    sources: Annotated[tuple[ReferenceInput, ...], Field(min_length=1, max_length=32, strict=False)]
    release_fact_id: StableId | None = None

    def claim(self, scope: ProjectScope, audience: Audience) -> Claim:
        return Claim(
            self.id,
            self.statement,
            self.requirements,
            tuple(source.ref(scope, audience) for source in self.sources),
            self.release_fact_id,
        )


class DraftInput(ConfigModel):
    schema_version: _Schema
    id: StableId
    audience: Audience
    output: ReferenceInput
    sources: Annotated[tuple[ReferenceInput, ...], Field(max_length=32, strict=False)]
    claims: Annotated[tuple[ClaimInput, ...], Field(max_length=32, strict=False)]

    def artifact(self, scope: ProjectScope, recorded_at: str) -> DerivedArtifact:
        return DerivedArtifact(
            self.id,
            self.output.ref(scope, self.audience),
            "draft",
            datetime.fromisoformat(recorded_at),
            tuple(source.ref(scope, self.audience) for source in self.sources),
            tuple(claim.claim(scope, self.audience) for claim in self.claims),
        )


class ProposalInput(ConfigModel):
    schema_version: _Schema
    id: StableId
    feature: _Text
    target: ReferenceInput
    requested_change: _Text


class _QueueItem(ConfigModel):
    id: StableId
    changed_count: Annotated[int, Field(ge=0)]
    unavailable_count: Annotated[int, Field(ge=0)]
    spec_changed: bool = Field(default=False, exclude_if=lambda value: not value)

    def to_dict(self, artifact: DerivedArtifact) -> dict[str, object]:
        return {
            "id": self.id,
            "state": "stale",
            "output": artifact.output.to_dict(),
            "changed_count": self.changed_count,
            "unavailable_count": self.unavailable_count,
            "regeneration_required": True,
            "review_required": True,
        }


class _Queued(ConfigModel):
    schema_version: _Schema
    items: Annotated[tuple[_QueueItem, ...], Field(min_length=1, strict=False)]


@dataclass(frozen=True, slots=True)
class _Snapshot:
    head: int
    drafts: dict[str, DerivedArtifact]
    queued: dict[str, _QueueItem]


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def registered_owner_scope(root: Path) -> tuple[Path, ProjectScope, dict[str, object]]:
    registration = registration_status(root)
    if registration.get("status") != "registered":
        raise ProvenanceError("Knowledge commands require a registered project.")
    canonical = Path(str(registration["root"]))
    scope = ProjectScope(
        tenant_id="local-knowledge",
        project_id=_digest(
            [str(canonical), registration["project_id"], registration["registration_instance"]]
        ),
    )
    return canonical, scope, registration


class KnowledgeJournal:
    """Coordinate derived work within an owner-registered project and private store."""

    def __init__(self, root: Path, directory: Path, *, create: bool = False) -> None:
        self.root, self.scope, registration = registered_owner_scope(root)
        self._registration = registration["registration_sha256"]
        self._instance = registration["registration_instance"]
        self._store = LocalEventStore(directory, create=create)
        self._reader = ArtifactReader(self.root, self.scope, "internal", authorize=lambda _: True)

    def _check_registration(self) -> None:
        current = registration_status(self.root)
        if (
            current.get("registration_sha256") != self._registration
            or current.get("registration_instance") != self._instance
        ):
            raise ProvenanceError(
                "The project registration changed. Retry against its current scope."
            )

    def _append(
        self,
        event_id: str,
        kind: str,
        payload: dict[str, JsonValue],
        *,
        correlation: str = _STREAM,
        sequence: int | None = None,
    ) -> StoredEvent:
        with _lock_project(self.root):
            self._check_registration()
            return self._store.append(
                self.scope,
                EventInput(
                    event_id=event_id,
                    actor_id=_ACTOR,
                    kind=kind,
                    correlation_id=correlation,
                    payload=payload,
                ),
                expected_sequence=sequence,
            )

    def _snapshot(self) -> _Snapshot:
        self._check_registration()
        snapshot = _Snapshot(self._store.head_sequence(self.scope), {}, {})
        cursor = 0
        while cursor < snapshot.head:
            page = self._store.read_events(
                self.scope, after_sequence=cursor, correlation_id=_STREAM
            )
            if not page:
                break
            for event in page:
                if event.sequence > snapshot.head:
                    break
                if event.actor_id != _ACTOR:
                    raise ProvenanceError("The knowledge journal contains an unexpected actor.")
                if event.kind == _DRAFT:
                    artifact = DraftInput.model_validate_json(event.payload_json).artifact(
                        self.scope, event.created_at
                    )
                    if artifact.id in snapshot.drafts:
                        raise ProvenanceError(
                            "The knowledge journal has duplicate draft identifiers."
                        )
                    snapshot.drafts[artifact.id] = artifact
                elif event.kind == _STALE:
                    queued = _Queued.model_validate_json(event.payload_json)
                    for item in queued.items:
                        if item.id not in snapshot.drafts or item.id in snapshot.queued:
                            raise ProvenanceError(
                                "The knowledge journal has an invalid stale transition."
                            )
                        snapshot.queued[item.id] = item
                else:
                    raise ProvenanceError("The knowledge journal contains an unexpected event.")
            cursor = page[-1].sequence
        self._check_registration()
        return snapshot

    def record(self, draft: DraftInput) -> dict[str, object]:
        event_id = "knowledge-draft-" + _digest([self._instance, draft.id])
        previous = self._store.get_event(self.scope, event_id)
        if previous is None:
            measured = draft.artifact(self.scope, "1970-01-01T00:00:00+00:00")
            if any(
                self._reader.status(ref) != "current"
                for ref in (measured.output, *measured.dependencies)
            ):
                raise ProvenanceError("A draft requires current output and source references.")
            if any(
                source.artifact.path == measured.output.artifact.path
                for source in measured.dependencies
            ):
                raise ProvenanceError("A draft cannot depend on its own output.")
        stored = self._append(event_id, _DRAFT, draft.model_dump(mode="json"))
        return {"id": draft.id, "state": "draft", "event_id": stored.event_id}

    def _pending(self, snapshot: _Snapshot) -> tuple[_QueueItem, ...]:
        stale = reconcile(
            self._reader,
            (artifact for key, artifact in snapshot.drafts.items() if key not in snapshot.queued),
        )
        return tuple(
            _QueueItem(
                id=item.artifact.id,
                changed_count=item.changed_count,
                unavailable_count=item.unavailable_count,
                spec_changed=item.spec_changed,
            )
            for item in stale
        )

    def check(self) -> list[dict[str, object]]:
        """Check the stale-work gate without writing a queue event."""
        snapshot = self._snapshot()
        rows = [
            item.to_dict(snapshot.drafts[item.id])
            for item in (*snapshot.queued.values(), *self._pending(snapshot))
        ]
        self._check_registration()
        return rows

    def check_drift(
        self, drift: "DriftJournal", requirement: str, revision: str
    ) -> list[dict[str, object]]:
        """Project the current canonical disagreement onto local draft dependencies."""
        self._check_registration()
        if drift.root != self.root or drift.location != self._store.location:
            raise ProvenanceError(
                "The quality and knowledge journals require the same workspace and store."
            )
        drafts = self._snapshot().drafts.values()
        rows = [
            {
                "id": row.id,
                "state": row.state,
                "output": row.output.to_dict(),
                "regeneration_required": True,
                "review_required": True,
            }
            for row in drift.affected_documents(requirement, revision, self._reader, drafts)
        ]
        self._check_registration()
        return rows

    def reconcile(self) -> list[dict[str, object]]:
        for _ in range(_MAX_RETRIES):
            snapshot = self._snapshot()
            items = self._pending(snapshot)
            if not items:
                self._check_registration()
                return []
            record = _Queued(schema_version=1, items=items)
            payload = record.model_dump(mode="json")
            try:
                self._append(
                    "knowledge-stale-" + _digest([self._instance, snapshot.head, payload]),
                    _STALE,
                    payload,
                    sequence=snapshot.head,
                )
            except ConcurrentWrite:
                continue
            return [item.to_dict(snapshot.drafts[item.id]) for item in record.items]
        raise ProvenanceError("The knowledge journal kept changing. Retry reconciliation.")

    def queue(self) -> list[dict[str, object]]:
        snapshot = self._snapshot()
        return [item.to_dict(snapshot.drafts[item.id]) for item in snapshot.queued.values()]

    def proposals(self) -> list[dict[str, object]]:
        self._check_registration()
        rows: list[dict[str, object]] = []
        cursor = 0
        head = self._store.head_sequence(self.scope)
        while cursor < head:
            page = self._store.read_events(
                self.scope, after_sequence=cursor, correlation_id=_PROPOSALS
            )
            if not page:
                break
            for event in page:
                if event.sequence > head:
                    break
                if event.kind != _PROPOSED or event.actor_id != _ACTOR:
                    raise ProvenanceError(
                        "The knowledge journal contains an invalid proposal event."
                    )
                request = ProposalInput.model_validate_json(event.payload_json)
                target = request.target.ref(self.scope, "internal")
                rows.append(
                    {
                        "id": request.id,
                        "status": "pending-owner-review",
                        "target": target.to_dict(),
                        "target_status": self._reader.status(target),
                        "feature": request.feature,
                        "requested_change": request.requested_change,
                    }
                )
            cursor = page[-1].sequence
        self._check_registration()
        return rows

    def propose(self, request: ProposalInput) -> dict[str, object]:
        event_id = "knowledge-proposal-" + _digest([self._instance, request.id])
        if self._store.get_event(self.scope, event_id) is None:
            target = request.target.ref(self.scope, "internal")
            canonical = read_speckit_context(self.root, request.feature)
            if target.artifact not in canonical.artifacts:
                raise ProvenanceError(
                    "The proposal target is not a current canonical feature artifact."
                )
            propose_change(self._reader, request.id, target, request.requested_change)
        event = self._append(
            event_id,
            _PROPOSED,
            request.model_dump(mode="json"),
            correlation=_PROPOSALS,
        )
        return {"id": request.id, "status": "pending-owner-review", "event_id": event.event_id}
