"""Translate scoped HTTP requests into the same local use cases as the CLI."""

import hashlib
import hmac
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.security import HTTPBearer
from pydantic import StringConstraints
from starlette.responses import Response

from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.runs import (
    _project,
    cancel_run,
    plan_run,
    show_run,
)
from alveo.providers.runtimes.openbot import verify_registration
from alveo.providers.specs.speckit import list_speckit_tasks, read_speckit_context
from alveo.server.auth import (
    Authenticator,
    BoundProject,
    Confirmation,
    Digest,
    ServiceError,
    SidecarConfig,
    TokenConfig,
    bind_projects,
    load_cursor_key,
    load_sidecar_config,
)
from alveo.server.events import Cursors, sse_run_batch
from alveo.server.reviews import (
    DECISION,
    OFFER,
    Approval,
    DeferredPlan,
    EnqueueRequest,
    PlanRequest,
    Reference,
    Resource,
    Resume,
    ReviewHistory,
    Reviews,
    grant_identity,
)
from alveo.server.views import ContextView, Page, PlanView, ProjectView, RunView, TaskView
from alveo.storage import LocalEventStore

_PROJECT = "/tenants/{tenant}/projects/{project}"
_RUN = _PROJECT + "/runs/{run_id}"
_BEARER = HTTPBearer(auto_error=False)
type FeaturePath = Annotated[str, StringConstraints(min_length=1, max_length=1024)]
type Limit = Annotated[int, Query(ge=1, le=32)]
type Cursor = Annotated[str | None, Query(max_length=1024)]
Records = Page[Approval | Reference]


@contextmanager
def safe_operation() -> Iterator[None]:
    try:
        yield
    except ServiceError:
        raise
    except (OSError, ValueError, sqlite3.Error):
        raise ServiceError(409, "The reviewed operation is unavailable or has changed.") from None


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
        router.add_api_route(_PROJECT + "/runs/requests", self.request_review, methods=["POST"])
        router.add_api_route(_PROJECT + "/approvals", self.approvals, methods=["GET"])
        router.add_api_route(_PROJECT + "/team-proposals", self.proposals, methods=["GET"])
        router.add_api_route(_PROJECT + "/skill-candidates", self.candidates, methods=["GET"])
        router.add_api_route(
            _PROJECT + "/approvals/{run_id}/decision", self.decide, methods=["POST"]
        )
        router.add_api_route(_RUN + "/resume", self.resume, methods=["POST"])
        router.add_api_route(_RUN, self.run, methods=["GET"])
        router.add_api_route(_RUN + "/cancel", self.cancel, methods=["POST"])
        router.add_api_route(
            _RUN + "/events",
            self.events,
            methods=["GET"],
            response_class=Response,
            responses={200: {"content": {"text/event-stream": {}}}},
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
        request.state.authorization = (token, bound)
        return token, bound

    def recheck_response(self, request: Request) -> None:
        _, bound = request.state.authorization
        bound.recheck()
        self.recheck_identity(request)

    def recheck_identity(self, request: Request) -> None:
        self.recheck_config()
        if request.state.token.expires_at <= datetime.now(UTC):
            raise ServiceError(401, "A valid bearer token is required.")

    def _identity(self, request: Request, *, ag_ui: bool = False) -> TokenConfig:
        if not ag_ui and hasattr(request.state, "ag_ui_principal"):
            principal: TokenConfig = request.state.ag_ui_principal
            del request.state.ag_ui_principal
            self.recheck_identity(request)
            return principal
        token = self._auth.authenticate(request.headers.getlist("authorization"), ag_ui=ag_ui)
        self.recheck_config()
        request.state.token = token
        return token

    def openbot_observation(
        self, request: Request, thread: str, role_message: str | None, override: bool
    ) -> dict[str, str] | None:
        token = self._identity(request, ag_ui=True)
        bot = token.openbot
        if bot is None:
            request.state.ag_ui_principal = token
            return None
        run = next((r for r in bot.runs if r.thread_id == thread), None)
        if override or run is None or role_message != "standing-role:" + bot.bot_id:
            raise ServiceError(403, "No matching OpenBot observation grant.")
        bound = self._projects[token.tenant, token.projects[0]]
        request.state.authorization = (token, bound)
        self.recheck_response(request)
        try:
            verify_registration(bot)
        except ValueError:
            raise ServiceError(
                403, "OpenBot registration or grants could not be verified."
            ) from None
        self.recheck_response(request)
        with safe_operation():
            history = ReviewHistory(bound)
            store = LocalEventStore(bound.journal[0], create=False, expected_location=bound.journal)
            if store.get_event(history.scope, run.run_id) is not None:
                current = self._current_run(bound, run.run_id)
                return {"run_id": run.run_id, "status": current.state}
            return history.reference(store, run.run_id, thread)

    def recheck_config(self) -> None:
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

    def projects(
        self,
        request: Request,
        limit: Annotated[int, Query(ge=1, le=32)] = 25,
        cursor: Annotated[str | None, Query(max_length=1024)] = None,
    ) -> Page[ProjectView]:
        token = self._identity(request)
        projects = sorted(set(token.projects))
        scope = ("projects", grant_identity(token), token.tenant)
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
        scope = (
            "tasks",
            grant_identity(token),
            tenant,
            project,
            bound.registration_instance,
            snapshot.feature,
        )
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
        with safe_operation():
            return self.reviews(request, tenant, project).direct(body)

    def reviews(self, request: Request, tenant: str, project: str) -> Reviews:
        token, bound = self._authorize(request, tenant, project, write=True)
        return Reviews(bound, token, self._config, self.recheck_config)

    def request_review(
        self, request: Request, tenant: StableId, project: StableId, body: DeferredPlan
    ) -> Approval:
        with safe_operation():
            return self.reviews(request, tenant, project).offer(body)

    def decide(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        run_id: Digest,
        body: Confirmation,
    ) -> Approval:
        with safe_operation():
            return self.reviews(request, tenant, project).decide(run_id, body)

    def resume(
        self, request: Request, tenant: StableId, project: StableId, run_id: Digest, body: Resume
    ) -> RunView:
        with safe_operation():
            return self.reviews(request, tenant, project).resume(run_id, body)

    def _records(
        self,
        request: Request,
        tenant: str,
        project: str,
        resource: Resource,
        limit: int,
        cursor: str | None,
    ) -> Records:
        with safe_operation():
            reviews = self.reviews(request, tenant, project)
            scope = (resource, grant_identity(reviews.token), tenant, project)
            start = self._cursors.read(cursor, scope, reviews.source) if cursor is not None else 0
            items, position = reviews.records(resource, start, limit)
            return Records(
                items=items,
                next_cursor=self._cursors.create(scope, position, reviews.source)
                if position
                else None,
            )

    def approvals(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        limit: Limit = 20,
        cursor: Cursor = None,
    ) -> Records:
        return self._records(request, tenant, project, "approvals", limit, cursor)

    def proposals(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        limit: Limit = 20,
        cursor: Cursor = None,
    ) -> Records:
        return self._records(request, tenant, project, "team-proposals", limit, cursor)

    def candidates(
        self,
        request: Request,
        tenant: StableId,
        project: StableId,
        limit: Limit = 20,
        cursor: Cursor = None,
    ) -> Records:
        return self._records(request, tenant, project, "skill-candidates", limit, cursor)

    @staticmethod
    def _current_run(bound: BoundProject, run_id: str) -> RunView:
        result = show_run(bound.root, bound.journal[0], run_id, location=bound.journal)
        feature = result.get("feature_binding")
        if (
            not isinstance(feature, dict)
            or feature.get("registration_instance") != bound.registration_instance
        ):
            raise ValueError("This run belongs to another registration.")
        return RunView.model_validate(result)

    def run(self, request: Request, tenant: StableId, project: StableId, run_id: Digest) -> RunView:
        _, bound = self._authorize(request, tenant, project)
        try:
            result = self._current_run(bound, run_id)
        except (OSError, ValueError, sqlite3.Error):
            raise ServiceError(404, "Run was not found.") from None
        bound.recheck()
        return result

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
            with _lock_project(bound.root):
                self._current_run(bound, run_id)
                self.recheck_response(request)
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
        scope = (
            "events",
            grant_identity(token),
            tenant,
            project,
            bound.registration_instance,
            run_id,
        )
        if len(request.headers.getlist("last-event-id")) > 1:
            raise ServiceError(400, "Invalid cursor.")
        start = self._cursors.read(last_event_id, scope, run_id) if last_event_id is not None else 0
        try:
            store = LocalEventStore(bound.journal[0], create=False, expected_location=bound.journal)
            selected = _project(bound.root).scope
            kinds: tuple[str, ...] = ("run.planned", "run.cancelled")
            exists = store.get_event(selected, run_id) is not None
            if exists:
                self._current_run(bound, run_id)
            if token.role == "operator":
                reviews = Reviews(bound, token, self._config, self.recheck_config)
                if not exists or store.latest_event(selected, kind=OFFER, correlation_id=run_id):
                    reviews._view(store, run_id)
                    kinds = (*kinds, OFFER, DECISION)
            elif not exists:
                raise ValueError("Unknown run.")
            batch = store.read_events(
                selected, after_sequence=start, limit=limit, correlation_id=run_id, kinds=kinds
            )
        except (OSError, ValueError, sqlite3.Error):
            raise ServiceError(404, "Run was not found.") from None
        payload = sse_run_batch(batch, self._cursors, scope, run_id)
        self.recheck_response(request)
        return Response(payload, media_type="text/event-stream")
