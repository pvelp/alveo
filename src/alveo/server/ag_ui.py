"""AG-UI 1.0 observation of authorized ALVEO runs."""

import re
from collections.abc import Iterator
from typing import Literal

from ag_ui.core import (
    Interrupt,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunFinishedCancelledOutcome,
    RunFinishedEvent,
    RunFinishedInterruptOutcome,
    RunFinishedSuccessOutcome,
    RunStartedEvent,
    StateSnapshotEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
)
from ag_ui.encoder import EventEncoder
from fastapi import Depends, FastAPI, Request
from starlette.responses import StreamingResponse

from alveo.config.models import ConfigModel, StableId
from alveo.providers.runtimes.openbot import status_message
from alveo.server.api import SidecarAPI, safe_operation
from alveo.server.auth import Digest, ServiceError
from alveo.server.reviews import Resume

_CHAT_REFERENCE = re.compile(r"[A-Za-z0-9._:/-]{1,128}")


class Observation(ConfigModel):
    operation: Literal["inspect-run", "review-run"]
    interrupts: bool = False
    tenant: StableId
    project: StableId
    run_id: Digest


def register_ag_ui(app: FastAPI, coordinator: SidecarAPI) -> None:
    @app.post(
        "/ag-ui",
        dependencies=[Depends(coordinator.bearer)],
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}}},
    )
    def observe(request: Request, body: RunAgentInput) -> StreamingResponse:
        if body.protocol_version not in {None, "1.0"}:
            raise ServiceError(422, "This endpoint supports AG-UI protocol 1.0.")
        if any(
            not _CHAT_REFERENCE.fullmatch(value)
            for value in (
                body.thread_id,
                body.run_id,
                body.parent_run_id if body.parent_run_id is not None else "root",
            )
        ):
            raise ServiceError(422, "Invalid AG-UI thread or request ID.")
        forwarded: object = body.forwarded_props
        outcome: (
            RunFinishedSuccessOutcome | RunFinishedCancelledOutcome | RunFinishedInterruptOutcome
        )
        outcome = RunFinishedSuccessOutcome()
        role = body.messages[0] if body.messages else None
        observed = coordinator.openbot_observation(
            request,
            body.thread_id,
            role.id if role and role.role == "system" else None,
            bool(body.resume) or isinstance(forwarded, dict) and "alveo" in forwarded,
        )
        snapshot: dict[str, object]
        if observed is not None:
            snapshot = dict(observed)
        else:
            try:
                if not isinstance(forwarded, dict):
                    raise ValueError
                query = Observation.model_validate(forwarded.get("alveo"))
            except ValueError:
                raise ServiceError(422, "Select a scoped ALVEO run observation.") from None
            snapshot = {"operation": query.operation}
            if body.tools:
                raise ServiceError(409, "Client tools cannot authorize a transition.")
            if query.operation == "inspect-run":
                run = coordinator.run(request, query.tenant, query.project, query.run_id)
                if body.resume:
                    raise ServiceError(409, "Run observations cannot resume interruptions.")
                snapshot["run"] = run.model_dump(mode="json")
            else:
                with safe_operation():
                    reviews = coordinator.reviews(request, query.tenant, query.project)
                    capable = query.interrupts and body.protocol_version == "1.0"
                    approval = reviews.inspect(
                        query.run_id,
                        body.thread_id,
                        (body.parent_run_id or "") if body.resume else body.run_id,
                    )
                    snapshot["approval"] = approval.model_dump(mode="json")
                    if body.resume:
                        reply = body.resume[0]
                        if (
                            not capable
                            or len(body.resume) != 1
                            or body.run_id == body.parent_run_id
                            or reply.interrupt_id != approval.approval_id
                            or reply.status != "resolved"
                        ):
                            raise ServiceError(409, "A linked interrupt response is required.")
                        run = reviews.resume(query.run_id, Resume.model_validate(reply.payload))
                        snapshot["run"] = run.model_dump(mode="json")
                    elif approval.status == "pending" and capable:
                        outcome = RunFinishedInterruptOutcome(
                            interrupts=[
                                Interrupt(
                                    id=approval.approval_id,
                                    reason="run-plan-review",
                                    response_schema=Resume.model_json_schema(),
                                    expires_at=approval.expires_at,
                                )
                            ]
                        )
                    elif approval.status in {"expired", "rejected"}:
                        outcome = RunFinishedCancelledOutcome()
        encoder = EventEncoder()

        def frames() -> Iterator[str]:
            correlation = {"threadId": body.thread_id, "runId": body.run_id}
            started = RunStartedEvent.model_validate(
                {
                    **correlation,
                    "protocolVersion": "1.0",
                    "parentRunId": body.parent_run_id,
                }
            )
            yield encoder.encode(started)
            yield encoder.encode(StateSnapshotEvent(snapshot=snapshot))
            if observed is not None:
                message = status_message(
                    observed["run_id"], observed["status"], observed.get("approval_id")
                )
                message_id = "alveo-" + body.run_id
                yield encoder.encode(TextMessageStartEvent(message_id=message_id, role="assistant"))
                yield encoder.encode(TextMessageContentEvent(message_id=message_id, delta=message))
                yield encoder.encode(TextMessageEndEvent(message_id=message_id))
            if isinstance(outcome, RunFinishedInterruptOutcome):
                yield encoder.encode(MessagesSnapshotEvent(messages=[]))
            yield encoder.encode(
                RunFinishedEvent.model_validate({**correlation, "outcome": outcome})
            )

        def stream() -> Iterator[str]:
            for frame in frames():
                try:
                    coordinator.recheck_response(request)
                except ServiceError:
                    return
                yield frame

        return StreamingResponse(stream(), media_type=encoder.get_content_type())
