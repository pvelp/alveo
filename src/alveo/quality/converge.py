"""Reconcile accepted work, active consistency decisions and release evidence."""

from typing import Annotated

from pydantic import Field

from alveo.bootstrap.project import registered_manifest
from alveo.config.models import ConfigModel
from alveo.knowledge.journal import ReferenceInput
from alveo.orchestration.scheduler import _project
from alveo.quality.drift import Digest, DriftJournal, Requirement, _stream
from alveo.quality.evidence import Gate, ReviewID
from alveo.storage import LocalEventStore


class Trace(ConfigModel):
    requirement: Requirement
    review_id: ReviewID
    feature: str
    task_id: str
    package_sha256: Digest
    spec_sha256: Digest
    plan_sha256: Digest
    code: tuple[ReferenceInput, ...]
    comparison: ReferenceInput
    generation: Annotated[int, Field(ge=1)]
    repair_verification_ref: str | None


def converge(
    journal: DriftJournal, store: LocalEventStore, revision: str, checks: tuple[Gate, ...]
) -> tuple[Trace, ...]:
    """Require the exact latest independent review for each linked task.

    Repairs remain subject to the durable scheduler's approval and generation limits.
    This read path cannot grant an extra attempt or turn a failed review into a pass.
    """
    if store.location != journal.location:
        raise ValueError("Release review requires its original journal.")
    scope = journal.scope
    snapshot = _project(store, scope, store.head_sequence(scope))
    manifest, _, _ = registered_manifest(journal.root)
    traces = []
    expected: dict[str, set[str]] = {}
    for gate in checks:
        expected.setdefault(gate.requirement, set()).add(gate.review_id)
    for requirement, reviews in sorted(expected.items()):
        latest = {}
        for event, review in journal._history(_stream(requirement, revision)):
            latest[review.feature, review.task_id] = (event, review)
        if reviews != {event.event_id for event, _ in latest.values()}:
            raise ValueError("Missing or superseded independent requirement review.")
        for event, review in latest.values():
            if not journal._observe(review, event.event_id).eligible:
                raise ValueError("The accepted work has drifted or requires reconciliation.")
            task = snapshot.tasks.get(review.package_id)
            if task is None:
                raise ValueError("The scheduler snapshot is stale. Review the current revision.")
            frozen = task.package.frozen_inputs
            if (
                not frozen
                or not snapshot.limits
                or task.generation > snapshot.limits.max_generations
                or (manifest.quality and task.generation > manifest.quality.max_repair_attempts + 1)
            ):
                raise ValueError("The accepted generation exceeds the approved repair scope.")
            traces.append(
                Trace(
                    requirement=requirement,
                    review_id=event.event_id,
                    feature=review.feature,
                    task_id=review.task_id,
                    package_sha256=task.package.digest,
                    spec_sha256=next(ref.sha256 for ref in frozen.refs if ref.role == "spec"),
                    plan_sha256=review.comparison.plan_sha256,
                    code=review.comparison.code,
                    comparison=review.evidence,
                    generation=task.generation,
                    repair_verification_ref=task.repair_verification_ref,
                )
            )
    return tuple(traces)
