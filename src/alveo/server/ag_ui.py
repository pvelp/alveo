"""AG-UI 1.0 observation of authorized ALVEO runs."""

import re
from collections.abc import Iterator
from typing import Literal

from ag_ui.core import (
    RunAgentInput,
    RunFinishedEvent,
    RunFinishedSuccessOutcome,
    RunStartedEvent,
    StateSnapshotEvent,
)
from ag_ui.encoder import EventEncoder
from fastapi import Depends, FastAPI, Request
from starlette.responses import StreamingResponse

from alveo.config.models import ConfigModel, StableId
from alveo.server.api import SidecarAPI
from alveo.server.auth import Digest, ServiceError

_CHAT_REFERENCE = re.compile(r"[A-Za-z0-9._:/-]{1,128}")


class Observation(ConfigModel):
    operation: Literal["inspect-run"]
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
        if any(not _CHAT_REFERENCE.fullmatch(value) for value in (body.thread_id, body.run_id)):
            raise ServiceError(422, "Invalid AG-UI thread or request ID.")
        forwarded: object = body.forwarded_props
        try:
            if not isinstance(forwarded, dict):
                raise ValueError
            query = Observation.model_validate(forwarded.get("alveo"))
        except ValueError:
            raise ServiceError(422, "Select a scoped ALVEO run observation.") from None
        run = coordinator.run(request, query.tenant, query.project, query.run_id)
        if body.resume or body.tools:
            raise ServiceError(409, "Tool requests and interrupts require a qualified workflow.")
        encoder = EventEncoder()

        def stream() -> Iterator[str]:
            yield encoder.encode(
                RunStartedEvent.model_validate(
                    {"threadId": body.thread_id, "runId": body.run_id, "protocolVersion": "1.0"}
                )
            )
            yield encoder.encode(
                StateSnapshotEvent(
                    snapshot={"operation": query.operation, "run": run.model_dump(mode="json")}
                )
            )
            yield encoder.encode(
                RunFinishedEvent.model_validate(
                    {
                        "threadId": body.thread_id,
                        "runId": body.run_id,
                        "outcome": RunFinishedSuccessOutcome(),
                    }
                )
            )

        return StreamingResponse(stream(), media_type=encoder.get_content_type())
