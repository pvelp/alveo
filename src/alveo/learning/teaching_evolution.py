"""Trusted local coordinator for reviewing a teaching recipe in an isolated Evolution journal.

The caller supplies separate licensed experience and an operator-mode journal. Hold the
workspace stable for each call (exclusive fixture or caller-held workspace lock). This
bridge does not coordinate writes between stores. Signing, independent evidence and
withdrawal remain outside Office.
"""

from collections.abc import Callable
from dataclasses import dataclass

from alveo.bootstrap.professions import Record, key
from alveo.learning.candidate import CandidateReceipt, SourceRights
from alveo.learning.experience import _digest
from alveo.learning.promotion import Command, Evidence, PromotionJournal, Status
from alveo.learning.sanitize import CandidateDraft, SourceRef
from alveo.learning.teaching import _current, _recipe


def _draft(
    fields: list[str],
    artifact: str,
    version: str,
    source: SourceRef,
    license: str,
    attribution: str,
) -> CandidateDraft:
    if not source.event_id.startswith("scheduler-"):
        raise ValueError("Select independently accepted experience with matching source rights.")
    recipe = _recipe(fields)
    return CandidateDraft(
        schema_version=1,
        id=artifact,
        kind="skill",
        version=version,
        rationale="Check each expected value before acceptance.",
        patches=(recipe["procedure"],),
        examples=("A sample result differs from the expected result.",),
        conditions=("The source is available.",),
        failure_cases=("A value is missing.",),
        eval_proposals=tuple(recipe["checks"]),
        sources=(source,),
        license=license,
        attribution=attribution,
    )


def exact_recipe(draft: CandidateDraft) -> bool:
    """Recognize only a complete generated procedure with the matching ordered checks."""
    if len(draft.sources) != 1 or len(draft.patches) != 1:
        return False
    labels = draft.patches[0].partition(": ")[2].partition(".")[0].split(", ")
    try:
        return draft == _draft(
            labels, draft.id, draft.version, draft.sources[0], draft.license, draft.attribution
        )
    except ValueError:
        return False


@dataclass(frozen=True)
class TeachingReview:
    """Private review pin. Never include the teaching row in a registry record."""

    receipt: CandidateReceipt
    teaching_sha256: str
    authority_sha256: str


@dataclass(frozen=True)
class TeachingBridge:
    service: PromotionJournal
    read: Callable[[], Record]
    name: str
    source: SourceRef
    rights: SourceRights

    def _prepare(self) -> tuple[TeachingReview, bytes]:
        state = self.read()
        row = state.get("teaching", {}).get(key(self.name))
        if not row or not _current(state, self.name, row):
            raise ValueError("Review a current proposal and a separate practice case first.")
        policy = self.service._authority()
        if (
            policy.review_mode != "operator"
            or policy.kind != "skill"
            or policy.baseline_skills
            or policy.baseline_sha256 != row["baseline_sha256"]
        ):
            raise ValueError("Select the operator review policy for this exact baseline.")
        if self.rights.source_sha256 != self.source.source_sha256:
            raise ValueError("Check the source rights for the selected experience.")
        draft = _draft(
            row["fields"],
            policy.artifact_id,
            policy.version,
            self.source,
            self.rights.license,
            self.rights.attribution,
        )
        document = draft.model_dump_json().encode()
        pin = _digest(row)
        receipt = self.service.candidates.preview(document, teaching_sha256=pin)
        if receipt.status != "pending-review" or receipt.procedure is None:
            raise ValueError("The teaching recipe did not pass private candidate intake.")
        return TeachingReview(receipt, pin, _digest(policy.model_dump(mode="json"))), document

    def preview(self) -> TeachingReview:
        return self._prepare()[0]

    def submit(self, reviewed: TeachingReview) -> CandidateReceipt:
        current, document = self._prepare()
        if current != reviewed:
            raise ValueError("The teaching proposal, source or policy changed.")
        return self.service.candidates.submit(
            document, expected=reviewed.receipt.receipt_id, teaching_sha256=reviewed.teaching_sha256
        )

    def apply(
        self,
        reviewed: TeachingReview,
        command: Command,
        signature: bytes,
        evidence: Evidence | None = None,
    ) -> Status:
        """Only forward independently signed promotion steps for this exact reviewed procedure."""
        if (
            command.action not in ("assess", "evaluate", "review", "promote")
            or command.receipt != reviewed.receipt.receipt_id
            or command.authority_sha256 != reviewed.authority_sha256
            or self.preview() != reviewed
        ):
            raise ValueError("Review the original proposal and its current authority.")
        return self.service.apply(command, signature, evidence)
