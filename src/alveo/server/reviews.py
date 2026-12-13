"""Scoped, expiring requests to enqueue one inert run through the existing planning port."""

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import StringConstraints

from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.hook_lifecycle import current_receipt, skill_transition
from alveo.orchestration.routing import RiskLevel
from alveo.orchestration.runs import _project, enqueue_run, plan_run, show_run
from alveo.server.auth import (
    BoundProject,
    Confirmation,
    Digest,
    ServiceError,
    SidecarConfig,
    TokenConfig,
)
from alveo.server.views import RunView
from alveo.storage import _DATABASE_NAME, EventInput, LocalEventStore, StoredEvent

OFFER = "run.review-requested"
DECISION = "run.review-decided"
type WireId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:/-]{1,128}$")]
type Resource = Literal["team-proposals", "skill-candidates", "approvals"]


class PlanRequest(ConfigModel):
    feature: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    task_id: Annotated[str, StringConstraints(pattern=r"^T[0-9]{3,8}$")]
    risk: RiskLevel = "standard"


class EnqueueRequest(PlanRequest):
    approve_plan: Digest


class DeferredPlan(EnqueueRequest):
    thread_id: WireId
    request_id: WireId


class Resume(ConfigModel):
    approval_id: Digest
    decision_id: Digest


class Approval(ConfigModel):
    run_id: Digest
    approval_id: Digest
    status: Literal["pending", "approved", "rejected", "expired"]
    decision_id: Digest | None
    expires_at: str
    task_id: str
    operation: Literal["enqueue-plan"] = "enqueue-plan"


class Reference(ConfigModel):
    reference: str
    sequence: int


class _Request(ConfigModel):
    source: Digest
    author: StableId
    identity: Digest
    plan: DeferredPlan


class _Decision(ConfigModel):
    reviewer: StableId
    identity: Digest
    confirmation: Confirmation


def _digest(*items: object) -> str:
    return hashlib.sha256(
        json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def grant_identity(token: TokenConfig) -> str:
    return _digest(
        token.id,
        token.token_sha256,
        token.tenant,
        token.role,
        sorted(token.projects),
        token.expires_at.isoformat(),
        token.mcp_confirmation.model_dump(mode="json") if token.mcp_confirmation else None,
    )


def _event_id(kind: str, run_id: str) -> str:
    return _digest("local-sidecar-v1", kind, run_id)


class ReviewHistory:
    """Read the scoped approval chain without granting any decision methods."""

    def __init__(self, bound: BoundProject) -> None:
        self.scope = _project(bound.root).scope
        self.source = _digest(
            bound.registration_instance, bound.tenant, bound.project, bound.journal[1]
        )

    def _request(self, store: LocalEventStore, run_id: str) -> tuple[_Request, StoredEvent]:
        event = store.get_event(self.scope, _event_id(OFFER, run_id))
        if event is None:
            raise ServiceError(404, "Approval was not found.")
        req = _Request.model_validate_json(event.payload_json)
        if (
            event.kind != OFFER
            or event.schema_version != 1
            or event.causation_id is not None
            or event.actor_id != "sidecar." + req.author
            or event.correlation_id != run_id
            or req.source != self.source
            or req.plan.approve_plan != run_id
        ):
            raise ServiceError(409, "The approval scope changed.")
        return req, event

    def _view(self, store: LocalEventStore, run_id: str) -> Approval:
        req, event = self._request(store, run_id)
        expires = datetime.fromisoformat(event.created_at) + timedelta(minutes=15)
        reference = _digest(event.event_id, req.model_dump(mode="json"), event.created_at)
        final = store.get_event(self.scope, _event_id(DECISION, run_id))
        status: Literal["pending", "approved", "rejected", "expired"] = "pending"
        decision_id = None
        if final:
            selected = _Decision.model_validate_json(final.payload_json)
            if (
                final.kind != DECISION
                or final.schema_version != 1
                or final.actor_id != "sidecar." + selected.reviewer
                or final.sequence <= event.sequence
                or final.causation_id != event.event_id
                or final.correlation_id != run_id
                or selected.reviewer == req.author
                or selected.confirmation.confirm_plan != run_id
                or selected.confirmation.approval_id != reference
                or datetime.fromisoformat(final.created_at) >= expires
            ):
                raise ServiceError(409, "Inconsistent decision history.")
            decision_id = _digest(final.event_id, selected.model_dump(mode="json"))
            status = "approved" if selected.confirmation.decision == "approve" else "rejected"
        if datetime.now(UTC) >= expires:
            status = "expired"
        return Approval(
            run_id=run_id,
            approval_id=reference,
            decision_id=decision_id,
            status=status,
            task_id=req.plan.task_id,
            expires_at=expires.isoformat(),
        )

    def reference(self, store: LocalEventStore, run_id: str, thread: str) -> dict[str, str]:
        req, _ = self._request(store, run_id)
        if req.plan.thread_id != thread:
            raise ServiceError(403, "This review belongs to another thread.")
        approval = self._view(store, run_id)
        return {
            "run_id": run_id,
            "approval_id": approval.approval_id,
            "status": approval.status,
        }


class Reviews(ReviewHistory):
    """Shared application boundary. Transport messages cannot grant new authority."""

    def __init__(
        self,
        bound: BoundProject,
        token: TokenConfig,
        config: SidecarConfig,
        recheck: Callable[[], None],
    ) -> None:
        self.bound, self.token, self.config, self.recheck = bound, token, config, recheck
        self._live()
        super().__init__(bound)

    def _live(self) -> None:
        self.recheck()
        b, t = self.bound, self.token
        if (
            t not in self.config.tokens
            or t.tenant != b.tenant
            or b.project not in t.projects
            or t.role != "operator"
            or t.expires_at <= datetime.now(UTC)
        ):
            raise ServiceError(403, "Current operator permission is required.")
        b.recheck()

    def _store(self, create: bool = False) -> LocalEventStore:
        return LocalEventStore(
            self.bound.journal[0], create=create, expected_location=self.bound.journal
        )

    def _current(self, plan: EnqueueRequest) -> None:
        fresh = plan_run(
            self.bound.root, plan.feature, plan.task_id, self.bound.journal[0], risk=plan.risk
        )
        if fresh.journal != self.bound.journal or fresh.digest != plan.approve_plan:
            raise ServiceError(409, "Review a fresh run plan.")

    def _active(self, id_: str, identity: str) -> None:
        if not any(
            t.id == id_
            and grant_identity(t) == identity
            and t.expires_at > datetime.now(UTC)
            and t.role == "operator"
            and self.bound.project in t.projects
            and self.bound.tenant == t.tenant
            for t in self.config.tokens
        ):
            raise ServiceError(403, "The operator authorization changed.")

    def offer(self, plan: DeferredPlan) -> Approval:
        with _lock_project(self.bound.root):
            self._current(plan)
            self._live()
            store = self._store(create=True)
            run_id = plan.approve_plan
            head = store.head_sequence(self.scope)
            req = _Request(
                source=self.source,
                author=self.token.id,
                identity=grant_identity(self.token),
                plan=plan,
            )
            if store.get_event(self.scope, _event_id(OFFER, run_id)) is None and store.get_event(
                self.scope, run_id
            ):
                raise ServiceError(409, "The plan is already recorded.")
            store.append(
                self.scope,
                EventInput(
                    event_id=_event_id(OFFER, run_id),
                    kind=OFFER,
                    actor_id="sidecar." + self.token.id,
                    correlation_id=run_id,
                    payload=req.model_dump(mode="json"),
                ),
                expected_sequence=head,
            )
            return self._view(store, run_id)

    def decide(self, run_id: str, confirmation: Confirmation) -> Approval:
        with _lock_project(self.bound.root):
            store = self._store()
            head = store.head_sequence(self.scope)
            req, event = self._request(store, run_id)
            if req.author == self.token.id:
                raise ServiceError(403, "A separate operator must decide this request.")
            self._current(req.plan)
            self._live()
            self._active(req.author, req.identity)
            view = self._view(store, run_id)
            if (
                view.status == "expired"
                or confirmation.approval_id != view.approval_id
                or confirmation.confirm_plan != run_id
            ):
                raise ServiceError(409, "The confirmation does not match an active approval.")
            decision = _Decision(
                reviewer=self.token.id,
                identity=grant_identity(self.token),
                confirmation=confirmation,
            )
            store.append(
                self.scope,
                EventInput(
                    event_id=_event_id(DECISION, run_id),
                    kind=DECISION,
                    actor_id="sidecar." + self.token.id,
                    correlation_id=run_id,
                    causation_id=event.event_id,
                    payload=decision.model_dump(mode="json"),
                ),
                expected_sequence=head,
            )
            return self._view(store, run_id)

    def inspect(self, run_id: str, thread: str, request_id: str) -> Approval:
        store = self._store()
        req, _ = self._request(store, run_id)
        if (req.plan.thread_id, req.plan.request_id) != (thread, request_id):
            raise ServiceError(409, "The approval belongs to another thread or request.")
        return self._view(store, run_id)

    def resume(self, run_id: str, body: Resume) -> RunView:
        with _lock_project(self.bound.root):
            store = self._store()
            req, _ = self._request(store, run_id)
            self._current(req.plan)
            self._live()
            view = self._view(store, run_id)
            if (
                view.status != "approved"
                or view.decision_id != body.decision_id
                or view.approval_id != body.approval_id
            ):
                raise ServiceError(409, "A matching current decision is required.")
            final = store.get_event(self.scope, _event_id(DECISION, run_id))
            assert final is not None
            selected = _Decision.model_validate_json(final.payload_json)
            self._active(req.author, req.identity)
            self._active(selected.reviewer, selected.identity)
            if self.token.id not in (req.author, selected.reviewer):
                raise ServiceError(403, "Only the requester or reviewer may resume.")
            if store.get_event(self.scope, run_id) is not None:
                saved = show_run(
                    self.bound.root, self.bound.journal[0], run_id, location=self.bound.journal
                )
                if saved["state"] != "planned":
                    raise ServiceError(409, "A cancelled run cannot resume.")
                return RunView.model_validate(saved)
            return self._enqueue(req.plan, selected.reviewer)

    def direct(self, plan: EnqueueRequest) -> RunView:
        with _lock_project(self.bound.root):
            self._live()
            if (self.bound.journal[0] / _DATABASE_NAME).exists() and self._store().get_event(
                self.scope, _event_id(OFFER, plan.approve_plan)
            ):
                raise ServiceError(409, "Resolve the deferred plan through its approval.")
            return self._enqueue(plan, self.token.id)

    def _enqueue(self, plan: EnqueueRequest, actor: str) -> RunView:
        return RunView.model_validate(
            enqueue_run(
                self.bound.root,
                plan.feature,
                plan.task_id,
                self.bound.journal[0],
                plan.approve_plan,
                risk=plan.risk,
                actor_id="sidecar." + actor,
                expected_location=self.bound.journal,
            )
        )

    def records(
        self, resource: Resource, start: int, limit: int
    ) -> tuple[list[Approval | Reference], int | None]:
        kind = {
            "team-proposals": "team.proposal",
            "skill-candidates": "learning.candidate-reviewed-for-intake",
            "approvals": OFFER,
        }[resource]
        if not (self.bound.journal[0] / _DATABASE_NAME).exists():
            return [], None
        store = self._store()
        rows = store.read_events(self.scope, after_sequence=start, limit=limit + 1, kinds=(kind,))
        items: list[Approval | Reference] = []
        for row in rows[:limit]:
            if kind == OFFER:
                if _Request.model_validate_json(row.payload_json).source == self.source:
                    items.append(self._view(store, row.correlation_id))
            elif (
                current_receipt(store, self.bound.registration_instance, row)
                if kind == "team.proposal"
                else skill_transition(store, self.bound.registration_instance, row)
                == "skill.proposed"
            ):
                items.append(Reference(reference=row.event_id, sequence=row.sequence))
        self._live()
        return items, rows[limit - 1].sequence if len(rows) > limit else None
