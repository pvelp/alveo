"""Validate exact public statements against release authority and current bytes."""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints

from alveo.config.loader import _json_mapping, _reject_json_constant, _validate_text
from alveo.config.models import ConfigModel, StableId
from alveo.providers.specs.speckit import ArtifactRef
from alveo.storage import ProjectScope

from .provenance import (
    ArtifactReader,
    Audience,
    Claim,
    DerivedArtifact,
    ProvenanceError,
    ScopedRef,
)

if TYPE_CHECKING:
    from alveo.quality.drift import DriftJournal


def _require_schema_v1(value: object) -> object:
    if type(value) is not int or value != 1:
        raise ValueError("Release facts require integer schema version 1.")
    return value


type Revision = Annotated[str, StringConstraints(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")]
type Requirement = Annotated[str, StringConstraints(pattern=r"^FR-[0-9]{3}-[0-9]{3}$")]


class _File(ConfigModel):
    kind: StableId
    path: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]

    def reference(self, scope: ProjectScope) -> ScopedRef:
        return ScopedRef(scope, "public", ArtifactRef(self.kind, self.path, self.sha256))


class _Proof(ConfigModel):
    evidence_id: StableId
    requirement_id: Requirement
    revision: Revision
    outcome: Literal["pass", "fail", "skip", "not-run"]
    artifact: _File


class _PublicEvidence(ConfigModel):
    """Public verification metadata carried by one trusted release evidence reference."""

    schema_version: Annotated[Literal[1], BeforeValidator(_require_schema_v1)]
    id: StableId
    tenant_id: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    project_id: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    revision: Revision
    outcome: Literal["pass", "fail", "skip", "not-run"]
    requirements: Annotated[
        tuple[Requirement, ...], Field(min_length=1, max_length=64, strict=False)
    ]


class _Fact(ConfigModel):
    id: StableId
    statement: Annotated[str, StringConstraints(min_length=1, max_length=4096)]
    requirements: Annotated[
        tuple[Requirement, ...], Field(min_length=1, max_length=16, strict=False)
    ]
    proofs: Annotated[tuple[_Proof, ...], Field(min_length=1, max_length=32, strict=False)]


class _Manifest(ConfigModel):
    consistency: Literal["requirement-review-v1"] | None = None
    schema_version: Annotated[Literal[1], BeforeValidator(_require_schema_v1)]
    version: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    revision: Revision
    distribution: Annotated[tuple[_File, ...], Field(min_length=1, max_length=32, strict=False)]
    facts: Annotated[tuple[_Fact, ...], Field(max_length=128, strict=False)]


@dataclass(frozen=True, slots=True)
class ReleaseReceipt:
    """Trusted release-layer input, resolved independently of facts and callers.

    A receipt must originate from the owner-authorized release service. Project
    files, callers, and this reader cannot grant publication by constructing it.
    """

    scope: ProjectScope
    version: str
    revision: str
    status: Literal["prepared", "published"]
    manifest: ScopedRef
    drift: "DriftJournal | None" = None


@dataclass(frozen=True, slots=True)
class ReleasedFact:
    id: str
    statement: str
    requirements: tuple[str, ...]
    sources: tuple[ScopedRef, ...]
    version: str
    revision: str

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "id": self.id,
            "statement": self.statement,
            "requirements": list(self.requirements),
            "sources": [source.to_dict() for source in self.sources],
            "version": self.version,
            "revision": self.revision,
            "view": "released",
            "status": "published",
        }


def _read_json[T: ConfigModel](raw: bytes, model: type[T]) -> T:
    record: object = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_json_mapping,
        parse_constant=_reject_json_constant,
    )
    _validate_text(record)
    return model.model_validate(record)


def _public_evidence(reader: ArtifactReader, ref: ScopedRef) -> _PublicEvidence | None:
    raw = reader.read_current(ref)
    if raw is None or len(raw) > 64 * 1024:
        return None
    try:
        return _read_json(raw, _PublicEvidence)
    except (ValueError, RecursionError):
        return None


def _proof_matches(proof: _Proof, record: _PublicEvidence | None, scope: ProjectScope) -> bool:
    return (
        record is not None
        and record.id == proof.evidence_id
        and record.tenant_id == scope.tenant_id
        and record.project_id == scope.project_id
        and record.revision == proof.revision
        and record.outcome == proof.outcome == "pass"
        and proof.requirement_id in record.requirements
    )


def released_facts(
    reader: ArtifactReader, receipt: ReleaseReceipt | None
) -> tuple[ReleasedFact, ...]:
    """Project public facts from an authorized published release's current evidence."""
    if (
        receipt is None
        or receipt.status != "published"
        or receipt.scope != reader.scope
        or receipt.manifest.scope != receipt.scope
        or receipt.manifest.audience != "public"
        or receipt.manifest.artifact.kind != "release-facts"
    ):
        return ()
    raw = reader.read_current(receipt.manifest)
    if raw is None:
        return ()

    try:
        manifest = _read_json(raw, _Manifest)
        distribution = tuple(item.reference(receipt.scope) for item in manifest.distribution)
    except (ValueError, RecursionError):
        return ()
    if manifest.consistency is not None and receipt.drift is None:
        return ()
    if manifest.version != receipt.version or manifest.revision != receipt.revision:
        return ()
    if len({fact.id for fact in manifest.facts}) != len(manifest.facts):
        return ()
    if not all(reader.status(ref) == "current" for ref in distribution):
        return ()

    result: list[ReleasedFact] = []
    checked: dict[ScopedRef, _PublicEvidence | None] = {}
    for fact in manifest.facts:
        if (
            not fact.statement.strip()
            or len(set(fact.requirements)) != len(fact.requirements)
            or {proof.requirement_id for proof in fact.proofs} != set(fact.requirements)
            or any(
                proof.outcome != "pass" or proof.revision != receipt.revision
                for proof in fact.proofs
            )
        ):
            continue
        try:
            evidence = tuple(proof.artifact.reference(receipt.scope) for proof in fact.proofs)
        except ProvenanceError:
            continue
        for ref in evidence:
            if ref not in checked:
                if len(checked) >= 256:
                    return ()
                checked[ref] = _public_evidence(reader, ref)
        if all(
            _proof_matches(proof, checked[ref], receipt.scope)
            for proof, ref in zip(fact.proofs, evidence, strict=True)
        ):
            refs = tuple(dict.fromkeys((receipt.manifest, *distribution, *evidence)))
            result.append(
                ReleasedFact(
                    fact.id,
                    fact.statement,
                    fact.requirements,
                    refs,
                    receipt.version,
                    receipt.revision,
                )
            )

    current = {
        ref: reader.status(ref) == "current"
        for ref in dict.fromkeys(ref for fact in result for ref in fact.sources)
    }
    eligible = None
    if receipt.drift is not None:
        required = {req for fact in result for req in fact.requirements}
        eligible = receipt.drift.approved_requirements(receipt.scope, receipt.revision, required)
    return tuple(
        fact
        for fact in result
        if all(current[ref] and reader.allows(ref) for ref in fact.sources)
        and (eligible is None or eligible.issuperset(fact.requirements))
    )


def check_claim(
    reader: ArtifactReader,
    claim: Claim,
    receipt: ReleaseReceipt | None = None,
    *,
    audience: Audience | None = None,
) -> bool:
    """Check current provenance and require exact released wording for public claims."""
    audience = reader.audience if audience is None else audience
    if audience == "internal" and reader.audience == "internal":
        return all(reader.status(source) == "current" for source in claim.sources)
    if audience != "public":
        return False
    return _matches_release(claim, released_facts(reader, receipt))


def _matches_release(claim: Claim, public_facts: tuple[ReleasedFact, ...]) -> bool:
    return any(
        claim.release_fact_id == fact.id
        and claim.statement == fact.statement
        and set(claim.requirements) == set(fact.requirements)
        and set(claim.sources) == set(fact.sources)
        for fact in public_facts
    )


def has_current_review(
    reader: ArtifactReader, artifact: DerivedArtifact, receipt: ReleaseReceipt | None = None
) -> bool:
    """Check reviewed bytes and cited claims ahead of a separately authorized decision."""
    if (
        artifact.state == "stale"
        or not artifact.has_exact_review()
        or reader.status(artifact.output) != "current"
        or any(reader.status(source) != "current" for source in artifact.dependencies)
    ):
        return False
    if artifact.output.audience == "public":
        facts = released_facts(reader, receipt)
        return bool(artifact.claims) and all(
            _matches_release(claim, facts) for claim in artifact.claims
        )
    return True
