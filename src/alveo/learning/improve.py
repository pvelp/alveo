"""Generate bounded procedural edits from reviewed sources and evaluate supplied runs."""

import re
from typing import Any

from alveo.learning.candidate import CandidateJournal
from alveo.learning.delivery import Delivery, deliveries
from alveo.learning.evaluate import compare, paired_summary
from alveo.learning.experience import ExperienceJournal, _digest
from alveo.learning.promotion import Evidence
from alveo.learning.sanitize import CandidateDraft, SourceRef

# Owner observations remain hypotheses. Only generalized steps may enter a proposal.
_DELIVERY = ("delivery", "accepted")
_RULES = {
    _DELIVERY: (
        "Record the verified result and independent review for the same task version.",
        "Verify that a review for a different version is rejected.",
    ),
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


def _signals(
    feed: ExperienceJournal,
    baseline: set[SourceRef],
    related: set[SourceRef],
    *,
    delivery: SourceRef | None = None,
) -> dict[tuple[str, str], SourceRef]:
    # Prefer existing provenance, then the newest accepted task, independent of annotation order.
    selected: dict[tuple[str, str], SourceRef] = {}
    priority: dict[tuple[str, str], tuple[bool, int]] = {}
    current: set[tuple[str, str]] = set()
    cursor = 0
    while True:
        page, cursor = feed.read_observations(after_sequence=cursor, limit=200)
        for item in page:
            key = (item.kind, item.label)
            if item.source_outcome != "accepted" or key not in _RULES:
                continue
            ref = SourceRef(event_id=item.source_event_id, source_sha256=item.source_sha256)
            if ref == delivery:
                current.add(key)
                continue
            if ref not in baseline and ref not in related:
                continue
            rank = (ref in baseline, item.source_sequence)
            if key not in priority or rank > priority[key]:
                selected[key] = ref
                priority[key] = rank
        if len(page) < 200:
            break
    if delivery is None:
        return selected
    # In delivery mode, one occurrence must be on the selected task itself.
    return {_DELIVERY: delivery, **{key: ref for key, ref in selected.items() if key in current}}


def _lesson(
    key: tuple[str, str],
    source: SourceRef,
    selected: Delivery | None,
    peers: dict[SourceRef, Delivery],
) -> dict[str, Any]:
    patch, proposal = _RULES[key]
    lesson: dict[str, Any] = {
        "kind": key[0],
        "label": key[1],
        "assessment": "verified" if key == _DELIVERY else "hypothesis",
        "patch": patch,
        "eval_proposal": proposal,
    }
    if selected is None:
        lesson["source"] = source.model_dump(mode="json")
    elif key == _DELIVERY:
        lesson["source"] = selected.provenance()
    else:
        lesson["sources"] = [selected.provenance(), peers[source].provenance()]
    return lesson


def propose(
    feed: ExperienceJournal,
    service: CandidateJournal,
    raw: bytes,
    evidence: Evidence | None,
    *,
    discover: bool = False,
    delivery: str | None = None,
) -> dict[str, Any]:
    if discover and delivery is not None:
        raise ValueError("Select one source of lessons.")
    original = service.preview(raw).procedure
    if not original or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", original.version):
        raise ValueError("Select an eligible stable baseline.")
    base = CandidateDraft.model_validate_json(raw)
    selected = None
    peers: dict[SourceRef, Delivery] = {}
    refs = list(base.sources)
    if delivery is not None:
        head = feed._store.head_sequence(feed.scope)
        selected, peers = deliveries(feed, service, base, delivery)
        refs.append(selected.reference)
        signals = _signals(
            feed, set(peers).intersection(base.sources), set(peers), delivery=selected.reference
        )
        if feed._store.head_sequence(feed.scope) != head:
            raise ValueError("The delivery evidence changed. Refresh the selection.")
    else:
        related = service.related_sources(base) if discover else set()
        signals = _signals(feed, set(base.sources), related)
    edits = [
        key
        for key, (patch, _) in _RULES.items()
        if key in signals and patch not in original.patches
    ]
    if not edits:
        if (discover or delivery is not None) and evidence is None:
            return {"evaluation": "no-change", "activated": False, "lessons": []}
        raise ValueError("No outstanding signal.")
    refs.extend(signals[key] for key in edits)
    sources = tuple(dict.fromkeys(refs))
    prefix, patch = original.version.rsplit(".", 1)
    draft = CandidateDraft.model_validate(
        {
            **original.model_dump(mode="json"),
            "version": f"{prefix}.{int(patch) + 1}",
            "sources": sources,
            "patches": [*original.patches, *(_RULES[key][0] for key in edits)],
            "eval_proposals": [*original.eval_proposals, *(_RULES[key][1] for key in edits)],
        }
    )
    preview = service.preview(draft.model_dump_json().encode())
    candidate = preview.procedure
    if not candidate:
        raise ValueError("The generated revision requires generalization.")
    before, after = (_digest(p.model_dump(mode="json")) for p in (original, candidate))
    report: dict[str, Any] = {
        "lessons": [_lesson(key, signals[key], selected, peers) for key in edits],
        "draft": draft.model_dump(mode="json"),
        "preview": preview.model_dump(mode="json"),
        "baseline_sha256": before,
        "candidate_sha256": after,
        "versions": {"baseline": original.version, "candidate": candidate.version},
        "evaluation": "needs-evidence",
        "next_step": "collect-evidence",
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
        paired = paired_summary(plan, record)
        report.update(
            evaluation="passed" if record.passed else "failed",
            next_step=(
                "replace-evidence"
                if paired is None
                else "independent-review"
                if record.passed
                else "reject"
            ),
            issues=sorted({issue.code for issue in record.issues}),
            plan_sha256=record.plan_sha256,
            paired=paired,
        )
    if delivery is not None and feed._store.head_sequence(feed.scope) != head:
        raise ValueError("The delivery evidence changed. Refresh the selection.")
    return report
