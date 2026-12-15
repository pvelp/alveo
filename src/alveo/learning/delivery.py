"""Private evidence for a lesson tied to one independently verified delivery."""

from dataclasses import dataclass

from alveo.learning.candidate import CandidateJournal
from alveo.learning.experience import ExperienceJournal
from alveo.learning.sanitize import CandidateDraft, SourceRef
from alveo.orchestration.runs import RunPlanningError, require_package_run
from alveo.orchestration.scheduler import TaskPhase
from alveo.security.verification import _decode_receipt, _source_digest, _source_state


@dataclass(frozen=True)
class Delivery:
    reference: SourceRef
    task: str
    verification: str

    def provenance(self) -> dict[str, str]:
        return {**self.reference.model_dump(mode="json"), "verification": self.verification}


def _verified(feed: ExperienceJournal, ref: SourceRef) -> Delivery | None:
    # Only inspect events already admitted by the current capture and source rights.
    store = feed._store
    event, state = feed._load_source(ref.event_id, head=store.head_sequence(feed.scope))
    frozen = state.package.frozen_inputs
    if (
        frozen is None
        or state.phase != TaskPhase.ACCEPTED
        or not state.review_ref
        or event.causation_id != state.review_ref
    ):
        return None
    row = store.get_event(feed.scope, state.review_ref)
    if row is None or row.sequence >= event.sequence:
        raise ValueError("Missing historical verification receipt.")
    proof = _decode_receipt(row)
    source = store.get_event(feed.scope, proof.source_event_id)
    if (
        source is None
        or source.sequence >= row.sequence
        or _source_digest(source) != proof.source_event_sha256
        or proof.registration_instance != feed._instance
        or proof.package_sha256 != state.package.digest
        or proof.task_revision + 1 != state.revision
        or proof.result_sha256 != state.result_digest
        or proof.result_observed_sha256 != state.result_digest
        or proof.reviewer.actor_id != event.actor_id
        or proof.state != "eligible"
        or not proof.assessment_stream
        or store.latest_event(feed.scope, kind=row.kind, correlation_id=proof.assessment_stream)
        != row
    ):
        raise ValueError("The verification receipt no longer matches the accepted outcome.")
    original = _source_state(source)
    if (
        original.phase != TaskPhase.REVIEW
        or original.package != state.package
        or original.result_digest != state.result_digest
        or original.revision != proof.task_revision
        or original.lease != state.lease
        or original.cleanup != state.cleanup
        or original.holds_resources
    ):
        raise ValueError("The original review is inconsistent with the accepted delivery.")
    if not any(item.origin == "independent-review" for item in proof.evidence) or any(
        item.outcome != "pass" or not item.qualified or item.waiver_event_id
        for item in proof.evidence
    ):
        return None
    try:
        require_package_run(store, state.package)
    except RunPlanningError:
        # A cancelled or unbound run is ineligible even with a historical receipt.
        return None
    return Delivery(ref, frozen.task_id, proof.event_id)


def deliveries(
    feed: ExperienceJournal, service: CandidateJournal, baseline: CandidateDraft, event_id: str
) -> tuple[Delivery, dict[SourceRef, Delivery]]:
    """Select one delivery and compatible evidence from other canonical tasks."""
    related = service.related_sources(baseline)
    ref = next((item for item in related if item.event_id == event_id), None)
    if not ref or not (selected := _verified(feed, ref)):
        raise ValueError("Select an authorized captured delivery with independent verification.")
    context = service._source_context(service._sources((ref,))[0])
    verified = {ref: selected}
    for other in related - {ref}:
        if service._source_context(service._sources((other,))[0]) != context:
            continue
        if peer := _verified(feed, other):
            verified[other] = peer
    # Optional peers can be excluded. Every baseline reference survives in the draft.
    if not set(baseline.sources) <= verified.keys():
        raise ValueError("Every baseline source requires compatible verified delivery evidence.")
    peers = {key: item for key, item in verified.items() if item.task != selected.task}
    return selected, peers
