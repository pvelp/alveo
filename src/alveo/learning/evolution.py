"""Private lifecycle observations attached to independently accepted local work."""

import hashlib
import json
from pathlib import Path
from typing import Literal

from alveo.bootstrap.project import _lock_project, registered_manifest
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel
from alveo.knowledge.provenance import ArtifactReader, ScopedRef
from alveo.learning.experience import ExperienceJournal, _capture_id, _digest, _event_digest
from alveo.learning.sanitize import SourceRef
from alveo.orchestration.runs import require_package_run
from alveo.orchestration.scheduler import TaskPhase, TaskState
from alveo.providers.specs.speckit import ArtifactRef
from alveo.security.intake import _read_file
from alveo.storage import EventInput, StoredEvent, owner_storage_location

from .imports import (
    NATIVE,
    CaptureGrant,
    Digest,
    InputRef,
    Provider,
    Trigger,
    project_receipt,
    validate_selection,
)

type Outcome = Literal[
    "pending-review", "disabled", "invalid-import", "unauthorized", "no-eligible-experience"
]


class EvolutionReceipt(ConfigModel):
    outcome: Outcome
    binding: Digest
    authorization_sha256: Digest | None = None
    consent_sha256: Digest | None = None
    upstream: Provider | None = None
    commit: str | None = None
    release: str | None = None
    trigger: Trigger | None = None
    upstream_attempt: int | None = None
    local_attempt: int | None = None
    feature_sha256: Digest | None = None
    stage_sha256: Digest | None = None
    accepted_sha256: Digest | None = None
    source_sha256: Digest | None = None
    origin_sha256: Digest | None = None
    completion_sha256: Digest | None = None

    @property
    def digest(self) -> str:
        return _digest(self.model_dump(mode="json"))

    @property
    def event_id(self) -> str:
        # A second grant cannot create a second observation for the same upstream
        # learning in an already reviewed local attempt.
        return "evolution-" + (
            _digest(
                [
                    self.binding,
                    self.upstream,
                    self.commit,
                    self.origin_sha256,
                ]
            )
            if self.origin_sha256
            else self.digest
        )


class EvolutionJournal:
    def __init__(self, root: Path, directory: Path):
        self.feed = ExperienceJournal(root, directory)

    def binding(self) -> str:
        feed = self.feed
        feed._check_registration()
        directory, identity = feed._store.location
        if owner_storage_location(directory) != (directory, identity):
            raise ValueError("The Evolution journal changed.")
        return _digest(
            [
                feed.scope.tenant_id,
                feed.scope.project_id,
                feed._instance,
                feed._consent_sha256,
                str(directory),
                identity,
            ]
        )

    def _grant(self, pin: str) -> CaptureGrant:
        raw = _read_file(
            self.feed._store.location[0] / "evolution-authority.json", 65536, trusted=True
        )
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError("The owner capture authority changed.")
        grant = CaptureGrant.model_validate(decode_document(raw, as_json=True))
        if grant.binding != self.binding() or not grant.retain_private_receipt:
            raise ValueError("The current owner did not authorize this scoped capture.")
        return grant

    def _enabled(self) -> bool:
        manifest, _, digest = registered_manifest(self.feed.root)
        if digest != self.feed._consent_sha256:
            raise ValueError("The registered project changed.")
        return bool(manifest.learning and manifest.learning.enabled)

    def _source(self, grant: CaptureGrant, pin: str) -> tuple[bytes, bytes, bytes | None]:
        refs = tuple(
            ref for ref in (grant.receipt, grant.corroboration, grant.completion) if ref is not None
        )
        if len({ref.path for ref in refs}) != len(refs):
            raise ValueError("Distinct private sources are required.")

        def scoped(ref: InputRef) -> ScopedRef:
            return ScopedRef(
                self.feed.scope, "internal", ArtifactRef("evolution-receipt", ref.path, ref.sha256)
            )

        selected = {scoped(ref) for ref in refs}

        def authorized(ref: ScopedRef) -> bool:
            return ref in selected and self._grant(pin) == grant and self._enabled()

        reader = ArtifactReader(self.feed.root, self.feed.scope, "internal", authorize=authorized)

        def read(ref: InputRef) -> bytes:
            data = reader.read_current(scoped(ref))
            if data is None or not 1 <= len(data) <= 262144:
                raise ValueError("The exact authorized capture source is unavailable.")
            return data

        return (
            read(grant.receipt),
            read(grant.corroboration),
            read(grant.completion) if grant.completion else None,
        )

    def _accepted(self, grant: CaptureGrant) -> tuple[StoredEvent, TaskState]:
        feed = self.feed
        head = feed._store.head_sequence(feed.scope)
        event, state = feed._load_source(grant.accepted_event, head=head)
        frozen = state.package.frozen_inputs
        if (
            state.phase != TaskPhase.ACCEPTED
            or not state.review_ref
            or frozen is None
            or _event_digest(event) != grant.accepted_sha256
            or (frozen.feature, frozen.task_id, state.generation)
            != (grant.feature, grant.task, grant.local_attempt)
        ):
            raise ValueError("The independent local work proof differs.")
        feed._confirm_source_history(event, state)
        require_package_run(feed._store, state.package)
        planned = feed._store.get_event(feed.scope, state.package.run_id)
        if (
            planned is None
            or json.loads(planned.payload_json)["lifecycle_binding"]["upstream_commit"] != NATIVE
        ):
            raise ValueError("The reviewed work did not use the pinned AI-DLC lifecycle.")
        validate_selection(grant)
        return event, state

    def _preview_locked(self, pin: str) -> EvolutionReceipt:
        feed = self.feed
        binding = self.binding()
        try:
            grant = self._grant(pin)
        except (OSError, ValueError, RecursionError):
            return EvolutionReceipt(outcome="unauthorized", binding=binding)
        minimal = EvolutionReceipt(
            outcome="disabled",
            binding=binding,
            authorization_sha256=_digest(grant.model_dump(mode="json")),
            consent_sha256=feed._consent_sha256,
        )
        if not self._enabled():
            return minimal
        try:
            event, state = self._accepted(grant)
            frozen = state.package.frozen_inputs
            assert frozen is not None
            receipt, other, completion = self._source(grant, pin)
            origin = project_receipt(grant, receipt, other, completion)
            result = EvolutionReceipt(
                outcome="no-eligible-experience"
                if grant.selection == "no-learning"
                else "pending-review",
                binding=binding,
                authorization_sha256=minimal.authorization_sha256,
                consent_sha256=feed._consent_sha256,
                upstream=grant.upstream,
                commit=grant.commit,
                release=grant.release,
                trigger=grant.trigger,
                upstream_attempt=grant.upstream_attempt,
                local_attempt=state.generation,
                feature_sha256=_digest([frozen.feature, frozen.task_id, frozen.task_sha256]),
                stage_sha256=_digest([grant.upstream, grant.origin.stage]),
                accepted_sha256=_event_digest(event),
                source_sha256=_digest([grant.receipt.sha256, grant.corroboration.sha256]),
                origin_sha256=origin,
                completion_sha256=grant.completion.sha256 if grant.completion else None,
            )
            existing = feed._store.get_event(feed.scope, result.event_id)
            if existing is not None:
                saved = EvolutionReceipt.model_validate_json(existing.payload_json)
                varying = {"trigger", "completion_sha256", "authorization_sha256"}
                if (
                    existing.actor_id != "local-evolution-owner"
                    or existing.kind != "evolution.capture"
                    or existing.correlation_id != "evolution-" + feed._instance
                    or existing.causation_id is not None
                    or saved.event_id != existing.event_id
                    or saved.model_dump(exclude=varying) != result.model_dump(exclude=varying)
                ):
                    raise ValueError("The original capture has a different attempt or evidence.")
                if (
                    saved.trigger == result.trigger
                    and saved.completion_sha256 == result.completion_sha256
                ):
                    result = saved
        except (OSError, ValueError, KeyError, RecursionError):
            result = minimal.model_copy(update={"outcome": "invalid-import"})
        if self._grant(pin) != grant or not self._enabled():
            raise ValueError("Capture authority changed during observation.")
        return result

    def preview(self, pin: str) -> EvolutionReceipt:
        with _lock_project(self.feed.root):
            return self._preview_locked(pin)

    def capture(self, pin: str, *, approve: str) -> EvolutionReceipt:
        feed = self.feed
        with _lock_project(feed.root):
            head = feed._store.head_sequence(feed.scope)
            result = self._preview_locked(pin)
            if result.outcome == "unauthorized" or result.digest != approve:
                raise ValueError(
                    "The reviewed private Evolution outcome is unavailable or changed."
                )
            previous = feed._store.get_event(feed.scope, result.event_id)
            checkpoint = (
                previous is not None
                and EvolutionReceipt.model_validate_json(previous.payload_json) != result
            )
            row = EventInput(
                event_id="evolution-checkpoint-" + result.digest if checkpoint else result.event_id,
                actor_id="local-evolution-owner",
                kind="evolution.lifecycle" if checkpoint else "evolution.capture",
                causation_id=result.event_id if checkpoint else None,
                correlation_id="evolution-" + feed._instance,
                payload=result.model_dump(mode="json", exclude_none=True),
            )
            if self._preview_locked(pin) != result:
                raise ValueError("The Evolution work or source proof changed.")
            feed._store.append(feed.scope, row, expected_sequence=head)
            return result

    def experience_ref(self, pin: str, reviewed_digest: str) -> SourceRef:
        """Link a retained import to an independently authorized, already recorded task outcome."""
        feed = self.feed
        with _lock_project(feed.root):
            result = self._preview_locked(pin)
            if result.outcome != "pending-review" or result.digest != reviewed_digest:
                raise ValueError("The private capture or its current authorization changed.")
            row = feed._store.get_event(feed.scope, result.event_id)
            if row is None:
                raise ValueError("The reviewed Evolution capture was not recorded.")
            saved = EvolutionReceipt.model_validate_json(row.payload_json)
            if saved != result:
                checkpoint = feed._store.get_event(
                    feed.scope, "evolution-checkpoint-" + result.digest
                )
                if (
                    checkpoint is None
                    or checkpoint.kind != "evolution.lifecycle"
                    or checkpoint.actor_id != "local-evolution-owner"
                    or checkpoint.causation_id != result.event_id
                    or checkpoint.correlation_id != "evolution-" + feed._instance
                    or EvolutionReceipt.model_validate_json(checkpoint.payload_json) != result
                ):
                    raise ValueError("The reviewed lifecycle checkpoint was not recorded.")
            grant = self._grant(pin)
            experience = feed._store.get_event(
                feed.scope, _capture_id(feed._instance, grant.accepted_event)
            )
            if experience is None:
                raise ValueError(
                    "Capture the independently accepted task outcome before using its reference."
                )
            record = feed._read_record(experience)
            if (
                record.source_sha256 != result.accepted_sha256
                or self._preview_locked(pin) != result
            ):
                raise ValueError("The current accepted evidence or source authority changed.")
            return SourceRef(event_id=record.source_event_id, source_sha256=record.source_sha256)
