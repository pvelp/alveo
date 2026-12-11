"""Digest-bound source, claim and derived artifact references."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from alveo.bootstrap.discovery import _directory, _read, _root_path, _safe_relative
from alveo.providers.specs.speckit import ArtifactRef
from alveo.storage import ProjectScope

type Audience = Literal["internal", "public"]
type RefStatus = Literal["current", "changed", "unavailable", "denied"]
type ArtifactState = Literal["draft", "verified", "published", "stale"]

_ARTIFACT_LIMIT = 1024 * 1024


class ProvenanceError(ValueError):
    """Provenance is malformed, inaccessible or no longer current."""


@dataclass(frozen=True, slots=True)
class ScopedRef:
    scope: ProjectScope
    audience: Audience
    artifact: ArtifactRef

    def __post_init__(self) -> None:
        path = self.artifact.path
        if (
            self.audience not in ("internal", "public")
            or not isinstance(path, str)
            or not path.isprintable()
            or len(path) > 4096
            or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", self.artifact.kind)
            or not re.fullmatch(r"[a-f0-9]{64}", self.artifact.sha256)
        ):
            raise ProvenanceError("Invalid artifact reference.")
        try:
            if _safe_relative(path).as_posix() != path:
                raise ValueError("Noncanonical relative path.")
        except ValueError:
            raise ProvenanceError(
                "Artifact references require canonical project-relative paths."
            ) from None

    def to_dict(self) -> dict[str, object]:
        return {
            "scope": {"tenant_id": self.scope.tenant_id, "project_id": self.scope.project_id},
            "audience": self.audience,
            **self.artifact.to_dict(),
        }


class ArtifactReader:
    """Resolve references within an explicit project using a trusted live access check."""

    def __init__(
        self,
        root: Path,
        scope: ProjectScope,
        audience: Audience,
        *,
        authorize: Callable[[ScopedRef], bool],
    ) -> None:
        if audience not in ("internal", "public"):
            raise ProvenanceError("Invalid access audience.")
        self._root = _root_path(root)
        self.scope = scope
        self.audience: Audience = audience
        self._authorize = authorize

    def allows(self, ref: ScopedRef) -> bool:
        return (
            ref.scope == self.scope
            and (self.audience == "internal" or ref.audience == "public")
            and self._authorize(ref) is True
        )

    def _checked_bytes(self, ref: ScopedRef) -> tuple[RefStatus, bytes | None]:
        if not self.allows(ref):
            return "denied", None
        try:
            with _directory(None, self._root.parts[1:]) as root_fd:
                data = _read(root_fd, _safe_relative(ref.artifact.path), _ARTIFACT_LIMIT)
        except (OSError, ValueError):
            return "unavailable", None
        if not self.allows(ref):
            return "denied", None
        if hashlib.sha256(data).hexdigest() != ref.artifact.sha256:
            return "changed", None
        return "current", data

    def read_current(self, ref: ScopedRef) -> bytes | None:
        """Return authorized bytes only when they match the exact reference."""
        return self._checked_bytes(ref)[1]

    def status(self, ref: ScopedRef) -> RefStatus:
        """Inspect the exact reference without returning its content."""
        return self._checked_bytes(ref)[0]


@dataclass(frozen=True, slots=True)
class Claim:
    id: str
    statement: str
    requirements: tuple[str, ...]
    sources: tuple[ScopedRef, ...]
    release_fact_id: str | None = None

    def __post_init__(self) -> None:
        if (
            not self.id.strip()
            or not self.statement.strip()
            or not self.requirements
            or len(set(self.requirements)) != len(self.requirements)
            or not self.sources
            or len(set(self.sources)) != len(self.sources)
        ):
            raise ProvenanceError(
                "A claim needs a statement and distinct requirement and source references."
            )


@dataclass(frozen=True, slots=True)
class ReviewReceipt:
    id: str
    reviewer_id: str
    reviewed_at: datetime
    output: ScopedRef
    sources: tuple[ScopedRef, ...]
    approved: bool
    claims: tuple[Claim, ...] = ()


@dataclass(frozen=True, slots=True)
class DerivedArtifact:
    id: str
    output: ScopedRef
    state: ArtifactState
    created_at: datetime
    sources: tuple[ScopedRef, ...]
    claims: tuple[Claim, ...]
    review: ReviewReceipt | None = None

    def __post_init__(self) -> None:
        if not self.id.strip() or self.state not in ("draft", "verified", "published", "stale"):
            raise ProvenanceError("A derived artifact requires an identity and defined state.")
        if self.created_at.utcoffset() is None:
            raise ProvenanceError("Derived artifact timestamps require a timezone.")
        if len({claim.id for claim in self.claims}) != len(self.claims):
            raise ProvenanceError("Claim identifiers in a derived artifact must be distinct.")
        for source in self.dependencies:
            if source.scope != self.output.scope or (
                self.output.audience == "public" and source.audience != "public"
            ):
                raise ProvenanceError(
                    "A derived artifact requires sources in its scope and audience."
                )
        if self.state in ("verified", "published") and not self.has_exact_review():
            raise ProvenanceError(
                "Verified or published provenance needs an exact approved review."
            )

    @property
    def dependencies(self) -> tuple[ScopedRef, ...]:
        """Every source cited by the artifact or one of its claims."""
        return tuple(
            dict.fromkeys((*self.sources, *(ref for claim in self.claims for ref in claim.sources)))
        )

    def has_exact_review(self) -> bool:
        review = self.review
        return (
            review is not None
            and bool(review.id.strip())
            and bool(review.reviewer_id.strip())
            and review.approved is True
            and review.reviewed_at.utcoffset() is not None
            and review.reviewed_at >= self.created_at
            and review.output == self.output
            and set(review.sources) == set(self.dependencies)
            and review.claims == self.claims
        )
