"""Find stale derived artifacts without editing their canonical inputs."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .provenance import ArtifactReader, DerivedArtifact, ProvenanceError, RefStatus, ScopedRef


@dataclass(frozen=True, slots=True)
class StaleArtifact:
    id: str
    output: ScopedRef
    state: Literal["stale"] = "stale"


@dataclass(frozen=True, slots=True)
class Reconciliation:
    artifact: StaleArtifact
    changed_count: int
    unavailable_count: int
    regeneration_required: bool = True
    review_required: bool = True
    spec_changed: bool = False


def reconcile(
    reader: ArtifactReader, artifacts: Iterable[DerivedArtifact]
) -> tuple[Reconciliation, ...]:
    """Return stale transitions for visible outputs with changed or inaccessible inputs."""
    statuses: dict[ScopedRef, RefStatus] = {}
    result: list[Reconciliation] = []
    for artifact in artifacts:
        if artifact.state == "stale" or not reader.allows(artifact.output):
            continue
        changed = 0
        spec_changed = False
        unavailable = 0
        for ref in (artifact.output, *artifact.dependencies):
            if not reader.allows(ref):
                unavailable += 1
                continue
            if ref not in statuses:
                statuses[ref] = reader.status(ref)
            if statuses[ref] == "changed":
                changed += 1
                spec_changed |= ref.artifact.kind == "spec" and ref != artifact.output
            elif statuses[ref] != "current":
                unavailable += 1
        if (changed or unavailable) and reader.allows(artifact.output):
            result.append(
                Reconciliation(
                    StaleArtifact(artifact.id, artifact.output),
                    changed,
                    unavailable,
                    spec_changed=spec_changed,
                )
            )
    return tuple(result)


@dataclass(frozen=True, slots=True)
class ChangeProposal:
    id: str
    target: ScopedRef
    requested_change: str


def propose_change(
    reader: ArtifactReader, id: str, target: ScopedRef, requested_change: str
) -> ChangeProposal:
    """Prepare a scoped proposal against a current source without modifying it."""
    if (
        reader.audience != "internal"
        or target.artifact.kind not in ("spec", "plan", "tasks")
        or not id.strip()
        or not requested_change.strip()
        or len(requested_change) > 4096
        or reader.status(target) != "current"
    ):
        raise ProvenanceError("A change proposal requires an authorized current canonical target.")
    return ChangeProposal(id, target, requested_change)
