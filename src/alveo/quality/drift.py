"""Owner-local, requirement-scoped consistency reviews for exact release revisions."""

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from itertools import islice
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel
from alveo.context.feature import bind_speckit_task
from alveo.domain.canonical import ArtifactRef
from alveo.domain.roles import SchemaV1
from alveo.knowledge.journal import ReferenceInput, registered_owner_scope
from alveo.knowledge.provenance import ArtifactReader, DerivedArtifact, ScopedRef
from alveo.knowledge.reconcile import StaleArtifact
from alveo.orchestration.runs import _digest, _project, require_package_run
from alveo.orchestration.scheduler import TaskPhase, project_task
from alveo.security.authority import AuthorityRole, AuthorityRoster
from alveo.security.policy import Principal
from alveo.storage import (
    EventInput,
    LocalEventStore,
    ProjectScope,
    StorageLocation,
    StoredEvent,
)

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type Requirement = Annotated[str, StringConstraints(pattern=r"^FR-[0-9]{3}-[0-9]{3}$")]
type Revision = Annotated[str, StringConstraints(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")]


class _Comparison(ConfigModel):
    schema_version: SchemaV1
    requirement: Requirement
    revision: Revision
    package_sha256: Digest
    plan_sha256: Digest
    code: Annotated[tuple[ReferenceInput, ...], Field(min_length=1, max_length=32, strict=False)]
    outcome: Literal["consistent", "inconsistent"]


class _Review(ConfigModel):
    package_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    feature: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    task_id: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    tasks: ReferenceInput
    task_completed: bool
    evidence: ReferenceInput
    comparison: _Comparison


@dataclass(frozen=True, slots=True)
class DriftIssue:
    requirement: str
    revision: str
    review_id: str | None
    task_id: str | None
    feature: str | None
    eligible: bool
    severity: Literal["blocking", "none"]
    recovery: str
    changed: tuple[ArtifactRef, ...] = ()
    disagreement: bool = False
    owner: Literal["lead"] = "lead"


def _stream(requirement: str, revision: str) -> str:
    if not re.fullmatch(r"FR-[0-9]{3}-[0-9]{3}", requirement) or not re.fullmatch(
        r"(?:[a-f0-9]{40}|[a-f0-9]{64})", revision
    ):
        raise ValueError("An exact requirement and release revision are required.")
    return f"drift-{revision}-{requirement}"


class DriftJournal:
    """Trusted release configuration selects the registered checkout and private journal."""

    def __init__(self, root: Path, store: LocalEventStore) -> None:
        project = _project(root)
        self.root, self.scope = project.root, project.scope
        self._instance = project.registration_instance
        self._store = store
        self._reader = ArtifactReader(self.root, self.scope, "internal", authorize=lambda _: True)

    @property
    def location(self) -> StorageLocation:
        return self._store.location

    def _history(self, stream: str) -> list[tuple[StoredEvent, _Review]]:
        rows = self._store.read_events(self.scope, correlation_id=stream, limit=65)
        if len(rows) > 64:
            raise ValueError("Consistency review history exceeds its local review limit.")
        history = []
        parent = None
        for row in rows:
            review = _Review.model_validate_json(row.payload_json)
            if (
                row.kind != "quality.consistency-reviewed"
                or row.causation_id != parent
                or stream != _stream(review.comparison.requirement, review.comparison.revision)
                or row.event_id != self._id(stream, row.actor_id, parent, review)
            ):
                raise ValueError("Invalid consistency review lineage.")
            history.append((row, review))
            parent = row.event_id
        return history

    @staticmethod
    def _id(stream: str, actor: str, parent: str | None, review: _Review) -> str:
        return "consistency-" + _digest([stream, actor, parent, review.model_dump(mode="json")])

    def _observe(self, review: _Review, review_id: str | None) -> DriftIssue:
        from alveo.knowledge.queries import _requirements

        proof = review.comparison
        issue = DriftIssue(
            proof.requirement,
            proof.revision,
            review_id,
            None,
            None,
            False,
            "blocking",
            "Replan the canonical task and obtain independent verification.",
        )
        task = project_task(self._store, self.scope, review.package_id)
        project = _project(self.root)
        if (
            project.scope != self.scope
            or project.registration_instance != self._instance
            or task is None
            or task.phase != TaskPhase.ACCEPTED
            or task.cleanup is None
            or not task.review_ref
            or not task.result_digest
            or task.holds_resources
            or task.package.digest != proof.package_sha256
            or (frozen := task.package.frozen_inputs) is None
            or frozen.registration_instance != self._instance
            or frozen.registration_sha256 != project.registration_digest
            or (frozen.feature, frozen.task_id) != (review.feature, review.task_id)
            or frozen.root != str(self.root)
        ):
            return issue
        issue = replace(issue, task_id=frozen.task_id, feature=frozen.feature)
        task_source = review.tasks.ref(self.scope, "internal").artifact
        try:
            require_package_run(self._store, task.package)
            binding, snapshot = bind_speckit_task(self.root, frozen.feature, frozen.task_id)
        except (ValueError, OSError):
            return replace(issue, changed=(task_source,))
        selected = replace(snapshot.task, completed=False)
        if snapshot.task.completed != review.task_completed:
            return replace(issue, changed=(task_source,))
        if _digest(asdict(selected)) != frozen.task_sha256 or proof.requirement not in re.findall(
            r"(?<![\w-])FR-[0-9]{3}-[0-9]{3}(?![\w-])", selected.summary
        ):
            return replace(issue, changed=(task_source,))
        if (
            binding.to_dict()["checkout_id"] != frozen.checkout_id
            or binding.checkout.revision_state != frozen.revision_state
            or _digest(
                [binding.provider_version, binding.integration, binding.checkout.metadata_sha256]
            )
            != frozen.provider_sha256
            or (
                binding.checkout.revision_state == "git"
                and binding.checkout.base_revision != proof.revision
            )
        ):
            return issue
        refs = tuple(ArtifactRef(item.role, item.path, item.sha256) for item in frozen.refs)
        spec = next((ref for ref in refs if ref.kind == "spec"), None)
        plan = next((ref for ref in refs if ref.kind == "plan"), None)
        if spec is None or plan is None or plan.sha256 != proof.plan_sha256:
            return issue
        code = tuple(item.ref(self.scope, "internal").artifact for item in proof.code)
        evidence = review.evidence.ref(self.scope, "internal")
        if (
            evidence.artifact.kind != "evidence"
            or any(ref.kind != "code" for ref in code)
            or len({ref.path for ref in (*code, evidence.artifact, spec, plan, task_source)})
            != len(code) + 4
        ):
            return issue
        changed = tuple(
            ref
            for ref in (*refs, *code, evidence.artifact)
            if self._reader.status(ScopedRef(self.scope, "internal", ref)) != "current"
        )
        if changed:
            return replace(
                issue,
                changed=changed,
                recovery="Revalidate the changed references and review their current evidence.",
            )
        canonical = ScopedRef(self.scope, "internal", spec)
        raw = self._reader.read_current(canonical)
        if raw is None or proof.requirement not in {
            row.id for row in _requirements(raw.decode("utf-8-sig"), canonical, None)
        }:
            return issue
        if proof.outcome == "inconsistent":
            return replace(
                issue,
                changed=(*code, plan, evidence.artifact),
                disagreement=True,
                recovery="Reconcile the code and approved plan, then obtain independent review.",
            )
        return replace(issue, eligible=True, severity="none", recovery="")

    def record(
        self,
        requirement: str,
        revision: str,
        package_id: str,
        evidence: ArtifactRef,
        *,
        reviewer: Principal,
        roster: AuthorityRoster,
        previous: str | None,
    ) -> DriftIssue:
        """Record a reviewer decision with exact predecessor and source preconditions."""
        if (reviewer.tenant_id, reviewer.project_id) != (
            self.scope.tenant_id,
            self.scope.project_id,
        ) or not roster.has_role(reviewer, AuthorityRole.REVIEWER):
            raise ValueError("An authenticated project reviewer is required.")
        stream = _stream(requirement, revision)
        head = self._store.head_sequence(self.scope)
        history = self._history(stream)
        data = self._reader.read_current(ScopedRef(self.scope, "internal", evidence))
        if data is None or len(data) > 65536 or evidence.kind != "evidence":
            raise ValueError("Current scoped comparison evidence is required.")
        proof = _Comparison.model_validate(decode_document(data, as_json=True))
        if (requirement, revision) != (proof.requirement, proof.revision):
            raise ValueError("The evidence identifies another requirement or release revision.")
        task = project_task(self._store, self.scope, package_id)
        if task is None or task.lease is None or task.lease.worker == reviewer:
            raise ValueError("Consistency requires a reviewer independent of the worker.")
        frozen = task.package.frozen_inputs
        if frozen is None:
            raise ValueError("A frozen canonical package is required.")
        _, snapshot = bind_speckit_task(self.root, frozen.feature, frozen.task_id)
        tasks = [ref for ref in snapshot.context.artifacts if ref.kind == "tasks"]
        if len(tasks) != 1:
            raise ValueError("The package lacks its canonical task file.")
        review = _Review(
            package_id=package_id,
            feature=frozen.feature,
            task_id=frozen.task_id,
            tasks=ReferenceInput.model_validate(tasks[0].to_dict()),
            task_completed=snapshot.task.completed,
            evidence=ReferenceInput.model_validate(evidence.to_dict()),
            comparison=proof,
        )
        event_id = self._id(stream, reviewer.actor_id, previous, review)
        if history and history[-1][0].event_id == event_id:
            return self._observe(review, event_id)
        if previous != (history[-1][0].event_id if history else None):
            raise ValueError("The previous consistency decision changed. Review the current issue.")
        if len(history) >= 64:
            raise ValueError("The consistency review limit has been reached.")
        issue = self._observe(review, event_id)
        if not issue.eligible and not issue.disagreement:
            raise ValueError(
                "The comparison does not match the current accepted package and evidence."
            )
        self._store.append(
            self.scope,
            EventInput(
                event_id=event_id,
                actor_id=reviewer.actor_id,
                kind="quality.consistency-reviewed",
                correlation_id=stream,
                causation_id=previous,
                payload=review.model_dump(mode="json"),
            ),
            expected_sequence=head,
        )
        return issue

    def inspect(self, requirement: str, revision: str) -> DriftIssue:
        issues = self._issues(requirement, revision)
        if issues:
            return next((issue for issue in issues if not issue.eligible), issues[-1])
        return DriftIssue(
            requirement,
            revision,
            None,
            None,
            None,
            False,
            "blocking",
            "Obtain an independent comparison for this requirement and revision.",
        )

    def _issues(self, requirement: str, revision: str) -> tuple[DriftIssue, ...]:
        latest = {}
        for event, review in self._history(_stream(requirement, revision)):
            latest[(review.feature, review.task_id)] = (event, review)
        return tuple(self._observe(review, event.event_id) for event, review in latest.values())

    def latest_review_id(self, requirement: str, revision: str) -> str | None:
        history = self._history(_stream(requirement, revision))
        return history[-1][0].event_id if history else None

    def approved_requirements(
        self, scope: ProjectScope, revision: str, requirements: set[str]
    ) -> frozenset[str]:
        if scope != self.scope or len(requirements) > 256:
            return frozenset()
        try:
            head = self._store.head_sequence(self.scope)
            eligible = set()
            for requirement in requirements:
                try:
                    if self.inspect(requirement, revision).eligible:
                        eligible.add(requirement)
                except (ValueError, OSError):
                    continue
            if self._store.head_sequence(self.scope) == head:
                return frozenset(eligible)
        except (ValueError, OSError):
            pass
        return frozenset()

    def affected_documents(
        self,
        requirement: str,
        revision: str,
        reader: ArtifactReader,
        artifacts: Iterable[DerivedArtifact],
    ) -> tuple[StaleArtifact, ...]:
        """Return visible linked projections for regeneration and independent review."""
        if reader.audience != "internal" or reader.scope not in (
            self.scope,
            registered_owner_scope(self.root)[1],
        ):
            return ()
        issues = self._issues(requirement, revision)
        changed = {ref for issue in issues if not issue.eligible for ref in issue.changed}
        if not changed:
            return ()
        bounded = tuple(islice(artifacts, 257))
        if len(bounded) > 256:
            raise ValueError("Reconcile at most 256 documents per batch.")
        return tuple(
            StaleArtifact(doc.id, doc.output)
            for doc in bounded
            if reader.allows(doc.output)
            and any(
                reader.allows(source) and source.artifact in changed for source in doc.dependencies
            )
        )
