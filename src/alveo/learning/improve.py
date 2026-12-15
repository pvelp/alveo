"""Generate bounded procedural edits from reviewed sources and evaluate supplied runs."""

import re
from typing import Any

from alveo.learning.candidate import CandidateJournal
from alveo.learning.evaluate import compare
from alveo.learning.experience import ExperienceJournal, _digest
from alveo.learning.promotion import Evidence
from alveo.learning.sanitize import CandidateDraft

# Owner observations remain hypotheses. Only generalized steps may enter a proposal.
_RULES = {
    ("reviewer-feedback", "follow-up"): (
        "Request independent review of the proposed change before acceptance.",
        "Verify that missing review is rejected.",
    ),
    ("test-outcome", "failed"): (
        "Compare failed tests with the baseline and record each failure.",
        "Verify that a failed test is rejected.",
    ),
    ("test-outcome", "not-run"): (
        "Mark the result as unknown when required tests are missing.",
        "Check the result without test evidence.",
    ),
    ("test-outcome", "blocked"): (
        "Record blocked tests and the missing dependency.",
        "Check a blocked test with a missing dependency.",
    ),
    ("retrospective", "needs-improvement"): (
        "Compare the requirements with the available evidence before acceptance.",
        "Check a missing reference and an invalid result.",
    ),
}


def propose(
    feed: ExperienceJournal, service: CandidateJournal, raw: bytes, evidence: Evidence | None
) -> dict[str, Any]:
    original = service.preview(raw).procedure
    if not original or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", original.version):
        raise ValueError("Select an eligible stable baseline.")
    base = CandidateDraft.model_validate_json(raw)
    refs = {(x.event_id, x.source_sha256) for x in base.sources}
    labels: set[tuple[str, str]] = set()
    cursor = 0
    while True:
        page, cursor = feed.read_observations(after_sequence=cursor, limit=200)
        labels.update(
            (x.kind, x.label) for x in page if (x.source_event_id, x.source_sha256) in refs
        )
        if len(page) < 200:
            break
    edits = [
        pair for key, pair in _RULES.items() if key in labels and pair[0] not in original.patches
    ]
    if not edits:
        raise ValueError("No outstanding signal.")
    prefix, patch = original.version.rsplit(".", 1)
    draft = CandidateDraft.model_validate(
        {
            **original.model_dump(mode="json"),
            "version": f"{prefix}.{int(patch) + 1}",
            "sources": base.sources,
            "patches": [*original.patches, *(p for p, _ in edits)],
            "eval_proposals": [*original.eval_proposals, *(e for _, e in edits)],
        }
    )
    preview = service.preview(draft.model_dump_json().encode())
    candidate = preview.procedure
    if not candidate:
        raise ValueError("The generated revision requires generalization.")
    before, after = (_digest(p.model_dump(mode="json")) for p in (original, candidate))
    report: dict[str, Any] = {
        "draft": draft.model_dump(mode="json"),
        "preview": preview.model_dump(mode="json"),
        "baseline_sha256": before,
        "candidate_sha256": after,
        "evaluation": "needs-evidence",
        "activated": False,
    }
    if evidence:
        plan = evidence.plan
        for pin, procedure, digest in (
            (plan.baseline, original, before),
            (plan.candidate, candidate, after),
        ):
            if (
                pin.sha256 != digest
                or pin.kind != procedure.kind
                or pin.dependencies != procedure.required_skills
                or pin.permissions
                or pin.executables
            ):
                raise ValueError("Evidence does not match the two procedures.")
        if (
            feed.scope not in plan.training_projects
            or plan.candidate_author_id != "local-candidate-owner"
        ):
            raise ValueError("The evaluation actor or scope changed.")
        record = compare(plan, evidence.observations)
        report.update(
            evaluation="passed" if record.passed else "failed",
            issues=sorted({issue.code for issue in record.issues}),
            plan_sha256=record.plan_sha256,
        )
    return report
