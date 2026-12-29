"""Prepare inert candidate drafts with exact, separate, private experience provenance."""

import re
from collections.abc import Callable
from dataclasses import asdict
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from alveo.bootstrap.project import _lock_project, registered_manifest
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel
from alveo.learning.chat_lessons import ChatLesson, verified_lesson
from alveo.learning.experience import (
    ExperienceJournal,
    ExperienceRecord,
    _capture_id,
    _digest,
)
from alveo.learning.sanitize import (
    CandidateDraft,
    Procedure,
    Reason,
    SourceRef,
    Text,
    screen,
)
from alveo.orchestration.scheduler import _Record
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    Principal,
    Resource,
    evaluate,
)
from alveo.storage import EventInput

_KIND = "learning.candidate-reviewed-for-intake"
_LICENSES = frozenset({"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0"})
_BLOCK = frozenset(
    {
        "personal-data",
        "credential",
        "private-identifier",
        "harmful-instruction",
        "executable-dependency",
        "permission-escalation",
    }
)


class CandidateError(ValueError):
    """A safe-to-display candidate intake refusal."""


class SourceRights(ConfigModel):
    """Owner-provisioned determination for this exact private source, outside the proposal."""

    source_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    license: Text
    attribution: Text


class CandidateReceipt(ConfigModel):
    receipt_id: str
    status: Literal["pending-review", "blocked", "needs-generalization"]
    reasons: tuple[Reason, ...]
    procedure: Procedure | None
    promotion_eligible: Literal[False] = False


class _Stored(ConfigModel):
    reasons: tuple[Reason, ...]
    procedure_id: str | None
    sources: tuple[SourceRef, ...]
    registration_instance: str
    consent_sha256: str
    policy_revision_sha256: str
    input_sha256: str
    # Private provenance only. Omitting the absent pin preserves historical receipt IDs.
    teaching_sha256: str | None = Field(
        default=None, pattern=r"^[a-f0-9]{64}$", exclude_if=lambda value: value is None
    )

    @property
    def cause(self) -> str:
        """Bind journal writes and historical replay to the same original evidence."""
        if not self.sources:
            raise CandidateError("Missing candidate provenance.")
        if any(ref.event_id.startswith("chat-") for ref in self.sources):
            if len(self.sources) != 1:
                raise CandidateError("Select exactly one applied integration.")
            return self.sources[0].event_id.removeprefix("chat-")
        return _capture_id(self.registration_instance, self.sources[0].event_id)

    def identifier(self, actor_id: str) -> str:
        return "candidate-" + _digest([actor_id, self.model_dump(mode="json")])

    def receipt(self, actor_id: str, procedure: Procedure | None) -> CandidateReceipt:
        if self.reasons and (self.procedure_id is not None or procedure is not None):
            raise CandidateError("Blocked candidate content failed its integrity check.")
        if not self.reasons and (self.procedure_id is None or procedure is None):
            raise CandidateError("The reviewed candidate content is missing.")
        return CandidateReceipt(
            receipt_id=self.identifier(actor_id),
            status="blocked"
            if _BLOCK.intersection(self.reasons)
            else ("needs-generalization" if self.reasons else "pending-review"),
            reasons=self.reasons,
            procedure=procedure,
        )


def _procedure_id(instance: str, digest: str) -> str:
    return "candidate-procedure-" + _digest([instance, digest])


class CandidateJournal:
    """Owner-local intake. Trusted callers resolve current policy and rights independently."""

    def __init__(
        self,
        experience: ExperienceJournal,
        principal: Principal,
        policy: Callable[[], PolicyContext],
        rights: Callable[[], tuple[SourceRights, ...]],
    ) -> None:
        self._feed = experience
        self._principal = principal
        self._policy = policy
        self._rights = rights

    def _authority(self) -> tuple[str, Resource, PolicyContext]:
        feed = self._feed
        consent = feed._require_consent()
        resource = Resource(
            tenant_id=feed.scope.tenant_id,
            project_id=feed.scope.project_id,
            object_id="learning-candidates",
            version=feed._instance,
            audience="private-project",
        )
        policy = self._policy()
        decision = evaluate(
            self._principal,
            resource,
            Action(capability="learning", operation="prepare-candidate"),
            policy,
        )
        if decision.disposition != Disposition.ALLOW:
            raise CandidateError("Current policy does not permit private candidate preparation.")
        return consent, resource, policy

    def _recheck_authority(self, consent: str, policy_sha256: str) -> None:
        current_consent, _, current_policy = self._authority()
        if current_consent != consent or _digest(asdict(current_policy)) != policy_sha256:
            raise CandidateError("The candidate authority changed during preparation or review.")

    def _chat_source(self, refs: tuple[SourceRef, ...]) -> ChatLesson | None:
        if not any(ref.event_id.startswith("chat-") for ref in refs):
            return None
        if len(refs) != 1:
            raise CandidateError("Select exactly one applied integration.")
        return verified_lesson(self._feed, refs[0])

    def _sources(self, refs: tuple[SourceRef, ...]) -> tuple[ExperienceRecord, ...]:
        feed = self._feed
        records = []
        for ref in refs:
            if ref.event_id.startswith("chat-"):
                raise CandidateError("Discovery requires a scheduler source.")
            event = feed._store.get_event(feed.scope, _capture_id(feed._instance, ref.event_id))
            if event is None:
                raise CandidateError("A captured, independently accepted source is required.")
            record = feed._read_record(event)
            if ref.source_sha256 != record.source_sha256 or record.outcome != "accepted":
                raise CandidateError(
                    "The submitted source must match exact independently reviewed experience."
                )
            records.append(record)
        return tuple(records)

    def _private_terms(self, records: tuple[ExperienceRecord, ...]) -> set[str]:
        feed = self._feed
        manifest, _, _ = registered_manifest(feed.root)
        terms = {
            manifest.project.id,
            str(feed.root),
            feed.root.name,
            feed.scope.project_id,
            feed.scope.tenant_id,
            feed._instance,
            self._principal.actor_id,
            *manifest.environments,
        }
        terms.update(root for root in manifest.project.roots if root != ".")
        if manifest.team.template:
            terms.add(manifest.team.template)
        terms.update((manifest.specification.canonical_links or {}).values())
        runtimes = [
            manifest.runtime,
            *(environment.runtime for environment in manifest.environments.values()),
        ]
        for runtime in runtimes:
            if runtime is None:
                continue
            for override in runtime.overrides.values():
                if override.credential_ref is not None:
                    terms.add(override.credential_ref.id)
        for experience in records:
            source, state = feed._load_source(
                experience.source_event_id, head=experience.source_sequence
            )
            terms.update(
                (
                    source.event_id,
                    source.actor_id,
                    source.correlation_id,
                    _Record.model_validate_json(source.payload_json).coordinator.actor_id,
                    state.package.package_id,
                    state.package.run_id,
                    *state.package.resources,
                    *state.package.dependency_ids,
                )
            )
            terms.update(
                value
                for value in (
                    source.causation_id,
                    state.evidence_ref,
                    state.review_ref,
                    state.reason,
                    state.result_digest,
                    state.stale_admission_digest,
                )
                if value
            )
            if state.cleanup is not None:
                terms.update((state.cleanup.termination_ref, state.cleanup.reconciliation_ref))
            if state.lease is not None:
                terms.add(state.lease.worker.actor_id)
            if state.dispatch_reservation is not None:
                demand = state.dispatch_reservation.demand
                terms.add(demand.reservation_id)
                if demand.agent_id is not None:
                    terms.add(demand.agent_id)
            frozen = state.package.frozen_inputs
            if frozen is not None:
                terms.update((frozen.root, frozen.feature, frozen.task_id, frozen.journal_id))
                terms.update(ref.path for ref in frozen.refs)
        return terms

    def _licensed_digests(self, license: str, attribution: str) -> set[str]:
        rights = self._rights()
        if len(rights) > 1024:
            raise CandidateError("Source rights exceed the supported local policy bound.")
        if license not in _LICENSES or len({r.source_sha256 for r in rights}) != len(rights):
            return set()
        return {
            entry.source_sha256
            for entry in rights
            if (entry.license, entry.attribution) == (license, attribution)
        }

    def _licensed(self, refs: tuple[SourceRef, ...], license: str, attribution: str) -> bool:
        allowed = self._licensed_digests(license, attribution)
        return all(ref.source_sha256 in allowed for ref in refs)

    def _source_context(self, record: ExperienceRecord) -> tuple[str, str, str, str]:
        _, state = self._feed._load_source(record.source_event_id, head=record.source_sequence)
        frozen = state.package.frozen_inputs
        if frozen is None:
            raise CandidateError("The task lacks a frozen source binding.")
        skills = [ref.sha256 for ref in frozen.refs if ref.role == "skills"]
        policies = [ref.sha256 for ref in frozen.refs if ref.role == "policy"]
        if len(skills) != 1 or len(policies) != 1:
            raise CandidateError("The task requires exactly one Skill lock and one policy lock.")
        registry = frozen.registry.model_dump_json() if frozen.registry else ""
        return frozen.feature, skills[0], policies[0], registry

    def related_sources(self, baseline: CandidateDraft) -> set[SourceRef]:
        """Return accepted captures with matching rights and frozen procedure context."""
        consent, _, policy = self._authority()
        allowed = self._licensed_digests(baseline.license, baseline.attribution)
        if not all(ref.source_sha256 in allowed for ref in baseline.sources):
            raise CandidateError("The baseline source rights changed.")
        contexts = {self._source_context(record) for record in self._sources(baseline.sources)}
        related: set[SourceRef] = set()
        cursor = 0
        while True:
            records, cursor = self._feed.read_page(after_sequence=cursor, limit=200)
            for record in records:
                if (
                    record.outcome == "accepted"
                    and record.source_sha256 in allowed
                    and self._source_context(record) in contexts
                ):
                    related.add(
                        SourceRef(
                            event_id=record.source_event_id, source_sha256=record.source_sha256
                        )
                    )
            if len(records) < 200:
                break
        self._recheck_authority(consent, _digest(asdict(policy)))
        return related

    def preview(self, document: bytes, *, teaching_sha256: str | None = None) -> CandidateReceipt:
        """Resolve current inputs and decisions without writing a procedure or receipt."""
        return self._prepare(document, record=False, expected=None, teaching_sha256=teaching_sha256)

    def submit(
        self, document: bytes, *, expected: str | None = None, teaching_sha256: str | None = None
    ) -> CandidateReceipt:
        """Commit a private intake decision, optionally against an exact reviewed preview."""
        if teaching_sha256 is not None and expected is None:
            raise CandidateError("Review the private teaching receipt before submission.")
        return self._prepare(
            document, record=True, expected=expected, teaching_sha256=teaching_sha256
        )

    def _prepare(
        self, document: bytes, *, record: bool, expected: str | None, teaching_sha256: str | None
    ) -> CandidateReceipt:
        if not isinstance(document, bytes) or len(document) > 65536:
            raise CandidateError("Select one bounded candidate JSON document.")
        try:
            draft = CandidateDraft.model_validate(decode_document(document, as_json=True))
        except (ValueError, RecursionError):
            raise CandidateError("Invalid candidate fields or version.") from None
        feed = self._feed
        with _lock_project(feed.root):
            consent, resource, policy = self._authority()
            policy_sha256 = _digest(asdict(policy))
            refs = tuple(
                sorted(set(draft.sources), key=lambda ref: (ref.event_id, ref.source_sha256))
            )
            if len({ref.event_id for ref in refs}) != len(refs):
                raise CandidateError("One source event cannot identify competing evidence.")
            lesson = self._chat_source(refs)
            if lesson and draft != lesson.draft(draft.license, draft.attribution):
                raise CandidateError("Use the exact procedure derived from this integration.")
            records = () if lesson else self._sources(refs)
            private = self._private_terms(records)
            try:
                reasons, procedure = screen(draft, private, teaching=teaching_sha256 is not None)
            except ValueError:
                raise CandidateError("Invalid procedural text.") from None
            for permission in draft.permissions:
                decision = evaluate(
                    self._principal,
                    resource,
                    Action(capability=permission.capability, operation=permission.operation),
                    policy,
                )
                reasons.add(
                    "permission-review"
                    if decision.disposition == Disposition.ALLOW
                    else "permission-escalation"
                )
            if not self._licensed(refs, draft.license, draft.attribution):
                reasons.add("license-review")
            digest = _digest(
                draft.model_dump(mode="json", exclude={"sources"})
                if reasons
                else procedure.model_dump(mode="json")
            )
            procedure_id = None if reasons else _procedure_id(feed._instance, digest)
            saved = _Stored(
                reasons=tuple(sorted(reasons)),
                procedure_id=procedure_id,
                sources=refs,
                registration_instance=feed._instance,
                consent_sha256=consent,
                policy_revision_sha256=policy_sha256,
                input_sha256=digest,
                teaching_sha256=teaching_sha256,
            )
            receipt = saved.receipt(self._principal.actor_id, None if reasons else procedure)
            self._recheck_authority(consent, policy_sha256)
            if not record:
                return receipt
            if expected is not None and expected != receipt.receipt_id:
                raise CandidateError("The reviewed candidate, authority or provenance changed.")
            if procedure_id is not None:
                # The content-addressed body is inert. A subsequent receipt commits its
                # provenance. Repeating an interrupted request reuses the same body.
                feed._store.append(
                    feed.scope,
                    EventInput(
                        event_id=procedure_id,
                        actor_id="learning-sanitizer",
                        kind="learning.candidate-procedure",
                        correlation_id="learning-procedures-" + feed._instance,
                        payload=procedure.model_dump(mode="json"),
                    ),
                )
            self._recheck_authority(consent, policy_sha256)
            feed._store.append(
                feed.scope,
                EventInput(
                    event_id=receipt.receipt_id,
                    actor_id=self._principal.actor_id,
                    kind=_KIND,
                    correlation_id="learning-candidates-" + feed._instance,
                    causation_id=saved.cause,
                    payload=saved.model_dump(mode="json"),
                ),
            )
            return receipt

    def inspect(self, receipt_id: str) -> CandidateReceipt:
        with _lock_project(self._feed.root):
            return self._inspect_locked(receipt_id)

    def _inspect_locked(self, receipt_id: str) -> CandidateReceipt:
        if not re.fullmatch(r"candidate-[a-f0-9]{64}", receipt_id):
            raise CandidateError("Select an exact candidate receipt.")
        feed = self._feed
        consent, _, policy = self._authority()
        policy_sha256 = _digest(asdict(policy))
        row = feed._store.get_event(feed.scope, receipt_id)
        if (
            row is None
            or row.kind != _KIND
            or row.correlation_id != "learning-candidates-" + feed._instance
        ):
            raise CandidateError("The candidate receipt is unavailable in this registration.")
        try:
            saved = _Stored.model_validate_json(row.payload_json)
        except ValueError:
            raise CandidateError("Invalid private candidate receipt.") from None
        if (
            saved.registration_instance != feed._instance
            or saved.consent_sha256 != consent
            or saved.policy_revision_sha256 != policy_sha256
            or saved.identifier(row.actor_id) != receipt_id
            or not saved.sources
            or row.causation_id != saved.cause
        ):
            raise CandidateError("The saved candidate binding requires a fresh review.")
        lesson = self._chat_source(saved.sources)
        records = () if lesson else self._sources(saved.sources)
        procedure = None
        if saved.procedure_id is not None:
            body = feed._store.get_event(feed.scope, saved.procedure_id)
            if (
                body is None
                or body.event_id != _procedure_id(feed._instance, saved.input_sha256)
                or body.kind != "learning.candidate-procedure"
                or body.actor_id != "learning-sanitizer"
                or body.correlation_id != "learning-procedures-" + feed._instance
                or body.causation_id is not None
                or body.sequence >= row.sequence
            ):
                raise CandidateError("The candidate procedure failed its integrity check.")
            try:
                procedure = Procedure.model_validate_json(body.payload_json)
            except ValueError:
                raise CandidateError(
                    "The candidate procedure failed its integrity check."
                ) from None
            if _digest(procedure.model_dump(mode="json")) != saved.input_sha256:
                raise CandidateError("The candidate procedure failed its integrity check.")
            if lesson:
                draft = lesson.draft(procedure.license, procedure.attribution)
                reasons, expected = screen(draft, self._private_terms(()))
                if reasons or expected != procedure:
                    raise CandidateError("The chat procedure requires a fresh review.")
            if saved.teaching_sha256 is not None:
                draft = CandidateDraft(**procedure.model_dump(), sources=saved.sources)
                reasons, expected = screen(draft, self._private_terms(records), teaching=True)
                if reasons or expected != procedure:
                    raise CandidateError("The teaching recipe requires a fresh review.")
            if not self._licensed(saved.sources, procedure.license, procedure.attribution):
                raise CandidateError("The source rights changed. A fresh review is required.")
        self._recheck_authority(consent, policy_sha256)
        return saved.receipt(row.actor_id, procedure)
