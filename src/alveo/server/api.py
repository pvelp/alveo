"""Translate scoped HTTP requests into the same local use cases as the CLI."""

import hashlib
import hmac
import sqlite3
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.security import HTTPBearer
from pydantic import StringConstraints
from starlette.responses import Response

from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.runs import (
    cancel_run,
    enqueue_run,
    plan_run,
    read_run_events,
    show_run,
)
from alveo.providers.specs.speckit import list_speckit_tasks, read_speckit_context
from alveo.server.auth import (
    Authenticator,
    BoundProject,
    Digest,
    ServiceError,
    SidecarConfig,
    TokenConfig,
    bind_projects,
    load_cursor_key,
    load_sidecar_config,
)
from alveo.server.events import Cursors, sse_run_batch
from alveo.server.views import ContextView, Page, PlanView, ProjectView, RunView, TaskView

_PROJECT = "/tenants/{tenant}/projects/{project}"
_RUN = _PROJECT + "/runs/{run_id}"
_BEARER = HTTPBearer(auto_error=False)
type FeaturePath = Annotated[str, StringConstraints(min_length=1, max_length=1024)]
type TaskId = Annotated[str, StringConstraints(pattern=r"^T[0-9]{3,8}$")]


class PlanRequest(ConfigModel):
    feature: FeaturePath
    task_id: TaskId
    risk: RiskLevel = "standard"


class EnqueueRequest(PlanRequest):
    approve_plan: Digest


class EmptyRequest(ConfigModel):
    pass


class SidecarAPI:
    bearer = _BEARER

    def __init__(self, config: SidecarConfig, *, config_path: Path | None = None) -> None:
        self._config = config
        self._config_path = config_path
        self._projects = bind_projects(config)
        self._auth = Authenticator(config)
        self._cursor_key = load_cursor_key(config.cursor_key_file)
        self._cursors = Cursors(self._cursor_key)
        router = APIRouter(prefix="/v1", dependencies=[Depends(_BEARER)])
        router.add_api_route("/projects", self.projects, methods=["GET"])
        router.add_api_route(_PROJECT + "/context", self.context, methods=["GET"])
        router.add_api_route(_PROJECT + "/tasks", self.tasks, methods=["GET"])
        router.add_api_route(_PROJECT + "/runs/plan", self.plan, methods=["POST"])
        router.add_api_route(_PROJECT + "/runs", self.enqueue, methods=["POST"])
        router.add_api_route(_RUN, self.run, methods=["GET"])
        router.add_api_route(_RUN + "/cancel", self.cancel, methods=["POST"])
        router.add_api_route(
            _RUN + "/events", self.events, methods=["GET"], response_class=Response
        )
        self.router = router

    def _authorize(
        self, request: Request, tenant: str, project: str, *, write: bool = False
    ) -> tuple[TokenConfig, BoundProject]:
        token = self._identity(request)
        if token.tenant != tenant or project not in token.projects:
            raise ServiceError(404, "Project was not found.")
        if write and token.role != "operator":
            raise ServiceError(403, "The project grant does not allow this operation.")
        bound = self._projects[tenant, project]
        bound.recheck()
        return token, bound

    def _identity(self, request: Request) -> TokenConfig:
        token = self._auth.authenticate(request.headers.getlist("authorization"))
        if self._config_path is not None:
            try:
                latest = load_sidecar_config(self._config_path)
                key = load_cursor_key(latest.cursor_key_file)
                if latest != self._config or not hmac.compare_digest(key, self._cursor_key):
                    raise ValueError("Owner provisioning changed.")
            except (OSError, ValueError):
                raise ServiceError(
                    503, "Owner configuration changed. Restart after owner review."
                ) from None
        return token

    def projects(
        self,
        request: Request,
        limit: Annotated[int, Query(ge=1, le=32)] = 25,
        cursor: Annotated[str | None, Query(max_length=1024)] = None,
    ) -> Page[ProjectView]:
        token = self._identity(request)
        projects = sorted(set(token.projects))
        scope = ("projects", token.id, token.tenant)
        revision = hashlib.sha256("\n".join(projects).encode()).hexdigest()
        start = self._cursors.read(cursor, scope, revision) if cursor is not None else 0
        end = start + limit
        return Page(
            items=[
                ProjectView(tenant=token.tenant, project=project, role=token.role)
                for project in projects[start:end]
            ],
            next_cursor=self._cursors.create(scope, end, revision) if end < len(projects) else None,
        )

    def context(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        feature: FeaturePath | None = None,
    ) -> ContextView:
        _, bound = self._authorize(request, tenant, project)
        try:
            result = read_speckit_context(bound.root, feature).to_dict()
        except (OSError, ValueError):
            raise ServiceError(409, "The current Spec Kit context could not be read.") from None
        bound.recheck()
        return ContextView.model_validate(result)

    def tasks(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        feature: FeaturePath,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        cursor: Annotated[str | None, Query(max_length=1024)] = None,
    ) -> Page[TaskView]:
        token, bound = self._authorize(request, tenant, project)
        try:
            snapshot = list_speckit_tasks(bound.root, feature)
        except (OSError, ValueError):
            raise ServiceError(409, "The current Spec Kit task list could not be read.") from None
        bound.recheck()
        scope = ("tasks", token.id, tenant, project, snapshot.feature)
        start = self._cursors.read(cursor, scope, snapshot.sha256) if cursor is not None else 0
        end = start + limit
        return Page(
            items=[
                TaskView(id=task.id, completed=task.completed, story_id=task.story_id)
                for task in snapshot.tasks[start:end]
            ],
            next_cursor=self._cursors.create(scope, end, snapshot.sha256)
            if end < len(snapshot.tasks)
            else None,
        )

    def plan(
        self, request: Request, tenant: StableId, project: StableId, body: PlanRequest
    ) -> PlanView:
        _, bound = self._authorize(request, tenant, project, write=True)
        try:
            plan = plan_run(
                bound.root, body.feature, body.task_id, bound.journal[0], risk=body.risk
            )
        except (OSError, ValueError):
            raise ServiceError(409, "The current inputs could not produce a run plan.") from None
        if plan.journal != bound.journal:
            raise ServiceError(409, "The authorized run journal was replaced.")
        return PlanView.model_validate(plan.to_dict())

    def enqueue(
        self, request: Request, tenant: StableId, project: StableId, body: EnqueueRequest
    ) -> RunView:
        token, bound = self._authorize(request, tenant, project, write=True)
        try:
            result = enqueue_run(
                bound.root,
                body.feature,
                body.task_id,
                bound.journal[0],
                body.approve_plan,
                risk=body.risk,
                actor_id=f"sidecar.{token.id}",
                expected_location=bound.journal,
            )
        except (OSError, ValueError, sqlite3.Error):
            raise ServiceError(409, "The approved run could not be recorded.") from None
        return RunView.model_validate(result)

    def run(self, request: Request, tenant: StableId, project: StableId, run_id: Digest) -> RunView:
        _, bound = self._authorize(request, tenant, project)
        try:
            result = show_run(bound.root, bound.journal[0], run_id, location=bound.journal)
        except (OSError, ValueError, sqlite3.Error):
            raise ServiceError(404, "Run was not found.") from None
        bound.recheck()
        return RunView.model_validate(result)

    def cancel(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        run_id: Digest,
        body: EmptyRequest,
    ) -> RunView:
        token, bound = self._authorize(request, tenant, project, write=True)
        try:
            result = cancel_run(
                bound.root,
                bound.journal[0],
                run_id,
                actor_id=f"sidecar.{token.id}",
                location=bound.journal,
            )
        except (OSError, ValueError, sqlite3.Error):
            raise ServiceError(409, "The run cancellation could not be recorded.") from None
        return RunView.model_validate(result)

    def events(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        run_id: Digest,
        last_event_id: Annotated[str | None, Header(max_length=1024)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 100,
    ) -> Response:
        token, bound = self._authorize(request, tenant, project)
        scope = ("events", token.id, tenant, project, run_id)
        if len(request.headers.getlist("last-event-id")) > 1:
            raise ServiceError(400, "Invalid cursor.")
        start = self._cursors.read(last_event_id, scope, run_id) if last_event_id is not None else 0
        try:
            batch = read_run_events(
                bound.root,
                bound.journal[0],
                run_id,
                after_sequence=start,
                limit=limit,
                location=bound.journal,
            )
        except (OSError, ValueError, sqlite3.Error):
            raise ServiceError(404, "Run was not found.") from None
        bound.recheck()
        return Response(
            sse_run_batch(batch, self._cursors, scope, run_id), media_type="text/event-stream"
        )
