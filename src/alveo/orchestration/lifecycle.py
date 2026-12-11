"""Resolve the portable lifecycle without granting execution or duplicating canonical artifacts."""

from collections.abc import Mapping
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Literal

from pydantic import Field

from alveo.config.models import ConfigModel
from alveo.orchestration.profile import PHASE_ORDER, read_upstream_catalog
from alveo.orchestration.routing import WorkflowProfile
from alveo.providers.specs.speckit import ArtifactRef, SpecKitContext

type LifecycleId = Literal["ai-dlc", "spec-driven", "direct", "plan-execute"]
type ProjectKind = Literal["software", "standalone"]
type LifecycleSource = Literal["software-default", "standalone-default", "configured"]
type Executor = Literal["alveo", "aidlc-native"]
type CanonicalProvider = Literal["spec-kit", "openspec", "cc-sdd", "native", "none"]

_PHASE_REFERENCES = {
    "initialization": {"constitution"},
    "ideation": {"constitution", "spec"},
    "inception": {"constitution", "spec", "plan", "tasks"},
    "construction": {"constitution", "spec", "plan", "tasks"},
    "operation": {"plan", "tasks"},
    "evolution": {"tasks"},
}
_DEPTHS: dict[WorkflowProfile, frozenset[str]] = {
    "direct": frozenset(),
    "standard": frozenset({"inception", "construction"}),
    "spec": frozenset({"ideation", "inception", "construction"}),
    "mission": frozenset(PHASE_ORDER),
}


class LifecycleError(ValueError):
    """The lifecycle choice or scope could not be resolved."""


class _Stage(ConfigModel):
    id: str
    phase: str
    mode: str
    conditional: bool
    requires_stages: Annotated[tuple[str, ...], Field(strict=False)]
    source_path: str
    sha256: str


class _Catalog(ConfigModel):
    release: str
    commit: str
    license: str
    repository: str
    stages: Annotated[tuple[_Stage, ...], Field(strict=False)]


@dataclass(frozen=True, slots=True)
class StageRoute:
    id: str
    phase: str
    source: str
    requires_stages: tuple[str, ...]
    canonical_refs: tuple[ArtifactRef, ...]
    approval_required: bool
    skip_reason: str | None = None
    requires_skip_evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "phase": self.phase,
            "source": self.source,
            "requires_stages": list(self.requires_stages),
            "requires_skip_evidence": list(self.requires_skip_evidence),
            "canonical_refs": [ref.to_dict() for ref in self.canonical_refs],
            "approval_required": self.approval_required,
            "skip_reason": self.skip_reason,
        }


@dataclass(frozen=True, slots=True)
class LifecycleSelection:
    id: LifecycleId
    source: LifecycleSource
    canonical_provider: CanonicalProvider
    checkpoint_owner: Literal["alveo"]
    depth: WorkflowProfile
    upstream_revision: str | None
    stages: tuple[StageRoute, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "source": self.source,
            "canonical_provider": self.canonical_provider,
            "depth": self.depth,
            "upstream_revision": self.upstream_revision,
            "stages": [stage.to_dict() for stage in self.stages],
            "execution": {
                "owner": self.checkpoint_owner,
                "available": False,
                "reason": "No executor has qualified for this run.",
                "fallback": (
                    "Use the canonical provider manually with its required approvals and evidence."
                ),
            },
        }


def _ordered_stages(catalog: _Catalog) -> tuple[_Stage, ...]:
    stages = {stage.id: stage for stage in catalog.stages}
    phases = {phase: index for index, phase in enumerate(PHASE_ORDER)}
    if len(stages) != len(catalog.stages):
        raise LifecycleError("The pinned lifecycle catalog contains duplicate stages.")
    if any(stage.phase not in phases or stage.phase == "evolution" for stage in stages.values()):
        raise LifecycleError("The pinned lifecycle catalog contains an invalid phase.")
    if any(
        any(
            dependency not in stages or phases[stages[dependency].phase] > phases[stage.phase]
            for dependency in stage.requires_stages
        )
        for stage in stages.values()
    ):
        raise LifecycleError("The pinned lifecycle catalog contains invalid phase dependencies.")
    try:
        order = TopologicalSorter(
            {stage.id: stage.requires_stages for stage in stages.values()}
        ).static_order()
        return tuple(sorted((stages[key] for key in order), key=lambda stage: phases[stage.phase]))
    except CycleError as exc:
        raise LifecycleError("The pinned lifecycle stages contain a cycle.") from exc


def resolve_lifecycle(
    project_kind: ProjectKind,
    *,
    canonical_provider: CanonicalProvider,
    configured: LifecycleId | None = None,
    executor: Executor = "alveo",
    depth: WorkflowProfile = "standard",
    context: SpecKitContext | None = None,
    skips: Mapping[str, str] | None = None,
) -> LifecycleSelection:
    """Route declared work against an already selected provider and policy-appropriate depth."""
    if context is not None and canonical_provider != "spec-kit":
        raise LifecycleError("Spec Kit context belongs to a Spec Kit project.")
    if executor == "aidlc-native":
        if canonical_provider == "spec-kit":
            raise LifecycleError("Native AI-DLC cannot own an active Spec Kit feature.")
        raise LifecycleError("Native AI-DLC requires a separately approved run and qualification.")
    source: LifecycleSource
    if configured is not None:
        selected, source = configured, "configured"
    elif project_kind == "software":
        selected, source = "ai-dlc", "software-default"
    else:
        selected, source = "direct", "standalone-default"
    if selected != "ai-dlc":
        if skips:
            raise LifecycleError("Stage skip reasons require the AI-DLC lifecycle.")
        return LifecycleSelection(selected, source, canonical_provider, "alveo", depth, None, ())

    catalog = _Catalog.model_validate_json(read_upstream_catalog())
    ordered = _ordered_stages(catalog)
    optional_stages = {stage.id for stage in ordered if stage.conditional}
    skip_reasons = dict(skips or {})
    for key, explicit_reason in skip_reasons.items():
        if key not in optional_stages or not explicit_reason.strip() or len(explicit_reason) > 1024:
            raise LifecycleError("A skip requires a known conditional stage and a brief reason.")
    artifacts = context.artifacts if context is not None else ()
    routes = []
    skipped: set[str] = set()
    for stage in ordered:
        reason = skip_reasons.get(stage.id)
        if reason is None and stage.conditional and stage.phase not in _DEPTHS[depth]:
            reason = f"Outside {depth} workflow depth."
        if reason is not None:
            skipped.add(stage.id)
        routes.append(
            StageRoute(
                stage.id,
                stage.phase,
                f"ai-dlc@{catalog.release}",
                stage.requires_stages,
                tuple(ref for ref in artifacts if ref.kind in _PHASE_REFERENCES[stage.phase]),
                stage.phase != "initialization" and reason is None,
                reason,
                tuple(parent for parent in stage.requires_stages if parent in skipped),
            )
        )
    routes.append(
        StageRoute(
            "evolution",
            "evolution",
            "alveo",
            (
                "build-and-test",
                *(
                    route.id
                    for route in routes
                    if route.phase == "operation" and route.skip_reason is None
                ),
            ),
            tuple(ref for ref in artifacts if ref.kind in _PHASE_REFERENCES["evolution"]),
            True,
        )
    )
    return LifecycleSelection(
        selected, source, canonical_provider, "alveo", depth, catalog.commit, tuple(routes)
    )
