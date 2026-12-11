import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from alveo.providers.specs.speckit import ArtifactRef
from alveo.storage import ProjectScope

_SCOPE = ProjectScope(tenant_id="team", project_id="product")
_RELEASE = "1.2.3"
_REVISION = "a" * 40


def _write(root: Path, path: str, kind: str, value: str) -> ArtifactRef:
    location = root / path
    location.parent.mkdir(parents=True, exist_ok=True)
    data = value.encode("utf-8")
    location.write_bytes(data)
    return ArtifactRef(kind, path, hashlib.sha256(data).hexdigest())


def _release(root: Path, **proof_changes: object):
    from alveo.knowledge.claims import ReleaseReceipt
    from alveo.knowledge.provenance import ScopedRef

    proof_record = {
        "schema_version": 1,
        "id": "offline-check",
        "tenant_id": _SCOPE.tenant_id,
        "project_id": _SCOPE.project_id,
        "revision": _REVISION,
        "requirements": ["FR-001-001"],
        "outcome": "pass",
        **proof_changes,
    }
    proof = _write(root, "docs/release-proof.json", "evidence", json.dumps(proof_record))
    distribution = _write(root, "docs/dist.json", "distribution", '{"wheel":"012345"}')
    checked = {
        "requirement_id": "FR-001-001",
        "evidence_id": "offline-check",
        "revision": _REVISION,
        "outcome": "pass",
        "artifact": proof.to_dict(),
    }
    manifest = {
        "schema_version": 1,
        "version": _RELEASE,
        "revision": _REVISION,
        "distribution": [distribution.to_dict()],
        "facts": [
            {
                "id": "offline",
                "statement": "The CLI runs offline.",
                "requirements": ["FR-001-001"],
                "proofs": [checked],
            },
            {
                "id": "planned",
                "statement": "The CLI includes a planned private feature.",
                "requirements": ["FR-001-002"],
                "proofs": [{**checked, "requirement_id": "FR-001-002", "outcome": "not-run"}],
            },
        ],
    }
    ref = _write(root, "docs/release-facts.json", "release-facts", json.dumps(manifest))
    return ReleaseReceipt(
        _SCOPE, _RELEASE, _REVISION, "published", ScopedRef(_SCOPE, "public", ref)
    )


def test_external_facts_require_a_published_release_and_passing_matching_proof(
    tmp_path: Path,
) -> None:
    from alveo.knowledge.claims import released_facts
    from alveo.knowledge.provenance import ArtifactReader
    from alveo.knowledge.queries import CanonicalContextReader, View

    receipt = _release(tmp_path)
    reader = ArtifactReader(tmp_path, _SCOPE, "public", authorize=lambda ref: True)
    assert released_facts(reader, replace(receipt, status="prepared")) == ()
    assert released_facts(reader, replace(receipt, revision="b" * 40)) == ()
    facts = released_facts(reader, receipt)
    assert [fact.id for fact in facts] == ["offline"]
    assert facts[0].statement == "The CLI runs offline."
    assert facts[0].requirements == ("FR-001-001",)
    assert {ref.artifact.path for ref in facts[0].sources} == {
        "docs/release-facts.json",
        "docs/release-proof.json",
        "docs/dist.json",
    }
    query = CanonicalContextReader(reader, None, release=receipt).query(View.RELEASED)
    assert query["items"][0]["id"] == "offline"
    assert query["items"][0]["sha256"] == receipt.manifest.artifact.sha256
    assert query["items"][0]["scope"] == receipt.manifest.to_dict()["scope"]


def test_output_requires_authorized_exact_statement_and_current_proof_bytes(tmp_path: Path) -> None:
    from alveo.knowledge.claims import check_claim, released_facts
    from alveo.knowledge.provenance import ArtifactReader, Claim

    receipt = _release(tmp_path)
    allowed_paths = {"docs/release-facts.json", "docs/release-proof.json", "docs/dist.json"}
    reader = ArtifactReader(
        tmp_path, _SCOPE, "public", authorize=lambda ref: ref.artifact.path in allowed_paths
    )
    fact = released_facts(reader, receipt)[0]
    claim = Claim(
        "claim-1",
        fact.statement,
        fact.requirements,
        fact.sources,
        release_fact_id=fact.id,
    )
    assert check_claim(reader, claim, receipt)
    assert not check_claim(
        reader, replace(claim, statement="The CLI always runs offline."), receipt
    )
    assert not check_claim(reader, replace(claim, sources=claim.sources[:1]), receipt)

    allowed_paths.remove("docs/release-proof.json")
    assert released_facts(reader, receipt) == ()
    allowed_paths.add("docs/release-proof.json")
    (tmp_path / "docs/release-proof.json").write_text('{"outcome":"fail"}')
    assert not check_claim(reader, claim, receipt)


def test_wrong_scope_and_symlinked_proofs_are_excluded(tmp_path: Path) -> None:
    from alveo.knowledge.claims import released_facts
    from alveo.knowledge.provenance import ArtifactReader

    receipt = _release(tmp_path)
    other = ProjectScope(tenant_id="other", project_id="product")
    assert (
        released_facts(
            ArtifactReader(tmp_path, other, "public", authorize=lambda ref: True),
            receipt,
        )
        == ()
    )
    current = tmp_path / "docs/release-proof.json"
    target = tmp_path / "other.json"
    current.replace(target)
    current.symlink_to(target)
    reader = ArtifactReader(tmp_path, _SCOPE, "public", authorize=lambda ref: True)
    assert released_facts(reader, receipt) == ()


def test_review_does_not_transfer_to_different_claim_metadata(tmp_path: Path) -> None:
    from alveo.knowledge.provenance import Claim, DerivedArtifact, ReviewReceipt, ScopedRef

    source = ScopedRef(_SCOPE, "internal", _write(tmp_path, "spec.md", "spec", "requirement"))
    output = ScopedRef(_SCOPE, "internal", _write(tmp_path, "out.md", "derived", "reviewed output"))
    now = datetime(2026, 12, 11, tzinfo=UTC)
    claim = Claim("claim-1", "Reviewed wording.", ("FR-001-001",), (source,))
    review = ReviewReceipt("review-1", "reviewer", now, output, (source,), True, (claim,))
    draft = DerivedArtifact("one", output, "draft", now, (source,), (claim,), review)
    assert draft.has_exact_review()
    assert not replace(draft, claims=(replace(claim, statement="New wording."),)).has_exact_review()


@pytest.mark.parametrize(
    "changes",
    [
        {"outcome": "fail"},
        {"revision": "b" * 40},
        {"project_id": "other"},
        {"id": "unrelated-check"},
        {"requirements": ["FR-001-009"]},
    ],
)
def test_current_proof_bytes_must_match_the_publication_projection(
    tmp_path: Path, changes: dict[str, object]
) -> None:
    from alveo.knowledge.claims import released_facts
    from alveo.knowledge.provenance import ArtifactReader

    receipt = _release(tmp_path, **changes)
    reader = ArtifactReader(tmp_path, _SCOPE, "public", authorize=lambda ref: True)
    assert released_facts(reader, receipt) == ()


def test_public_review_checks_exact_output_and_authoritative_release_bytes(tmp_path: Path) -> None:
    from alveo.knowledge.claims import has_current_review, released_facts
    from alveo.knowledge.provenance import (
        ArtifactReader,
        Claim,
        DerivedArtifact,
        ReviewReceipt,
        ScopedRef,
    )

    receipt = _release(tmp_path)
    reader = ArtifactReader(tmp_path, _SCOPE, "public", authorize=lambda _: True)
    fact = released_facts(reader, receipt)[0]
    output = ScopedRef(_SCOPE, "public", _write(tmp_path, "out.md", "derived", fact.statement))
    claim = Claim("claim-1", fact.statement, fact.requirements, fact.sources, fact.id)
    reviewed_at = datetime(2026, 12, 11, tzinfo=UTC)
    review = ReviewReceipt(
        "review-1", "reviewer", reviewed_at, output, fact.sources, True, (claim,)
    )
    article = DerivedArtifact("one", output, "verified", reviewed_at, (), (claim,), review)
    assert has_current_review(reader, article, receipt)
    assert not has_current_review(reader, article, replace(receipt, status="prepared"))
    (tmp_path / output.artifact.path).write_text("Changed after review.")
    assert not has_current_review(reader, article, receipt)
