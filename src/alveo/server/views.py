"""Versioned response allowlists for the sidecar's public contract."""

from typing import Literal

from pydantic import BaseModel

from alveo.domain.roles import SchemaV1
from alveo.orchestration.lifecycle import LifecycleId
from alveo.orchestration.routing import RiskLevel, RouteGate, WorkflowProfile
from alveo.server.auth import Digest


class ProjectView(BaseModel):
    tenant: str
    project: str
    role: Literal["reader", "operator"]


class TaskView(BaseModel):
    id: str
    completed: bool
    story_id: str | None


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


class ArtifactView(BaseModel):
    kind: str
    path: str
    sha256: Digest


class ContextView(BaseModel):
    provider: Literal["spec-kit"]
    version: str | None
    integration: str | None
    installed_integrations: list[str]
    feature: str | None
    feature_source: Literal["explicit", "marker"] | None
    artifacts: list[ArtifactView]
    missing_artifacts: list[str]


class LifecycleView(BaseModel):
    revision: Literal[1]
    checkpoint_owner: Literal["alveo"]
    depth: WorkflowProfile
    risk: RiskLevel
    gates: list[RouteGate]
    upstream_commit: str | None
    route_sha256: Digest


class PlanView(BaseModel):
    schema_version: SchemaV1
    project_id: str
    provider: Literal["spec-kit"]
    lifecycle: LifecycleId
    lifecycle_binding: LifecycleView | None = None
    feature: str
    task_id: str
    story_id: str | None
    artifacts: list[ArtifactView]
    digest: Digest
    state: Literal["planned", "cancelled"]


class RunView(PlanView):
    run_id: Digest
    sequence: int
    created_at: str
    cancelled_at: str | None = None
    cancellation_sequence: int | None = None
