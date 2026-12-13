"""Interoperate with the pinned AG-UI models over a real local HTTP/SSE connection."""

import json
from http.client import HTTPConnection

import pytest
from pydantic import TypeAdapter

pytest.importorskip("ag_ui")
from ag_ui.core import Event, RunAgentInput
from test_http_api import _FEATURE, _request
from test_http_api import sidecar as sidecar


def test_reconnect_fallback_interrupt_and_verified_resume(sidecar):
    base, _, _, _, operator, reader, _, reviewer = sidecar
    project = "/v1/tenants/finance/projects/accounts"
    params = {"feature": _FEATURE, "task_id": "T001"}

    def post(path, payload, token=operator):
        status, raw = _request(base, project + path, token=token, body=payload)
        assert status == 200
        return json.loads(raw)

    digest = post("/runs/plan", params)["digest"]
    approval = post(
        "/runs/requests", params | {"thread_id": "a", "request_id": "first", "approve_plan": digest}
    )
    query = {
        "operation": "review-run",
        "tenant": "finance",
        "project": "accounts",
        "run_id": digest,
    }
    observe = {
        "threadId": "a",
        "runId": "first",
        "protocolVersion": "1.0",
        "messages": [],
        "forwardedProps": {"alveo": query},
    }
    adapter = TypeAdapter(Event)

    def send(payload, expected=200, token=operator):
        wire = RunAgentInput.model_validate(payload).model_dump(
            mode="json", by_alias=True, exclude_none=True
        )
        status, raw = _request(base, "/ag-ui", token=token, body=wire)
        assert status == expected, raw
        return [
            adapter.validate_json(line[6:])
            for line in raw.splitlines()
            if line.startswith(b"data: ")
        ]

    send(observe, 403, reader)
    send(observe | {"threadId": "other"}, 409)
    fallback = send(observe)
    assert fallback[1].snapshot["approval"] == approval
    assert fallback[-1].outcome.type == "success"
    query["interrupts"] = True
    client = HTTPConnection(base.split("//")[1], timeout=2)
    try:
        client.request(
            "POST",
            "/ag-ui",
            json.dumps(observe),
            {"Authorization": "Bearer " + operator, "Content-Type": "application/json"},
        )
        with client.getresponse() as response:
            assert response.status == 200
            assert b"RUN_STARTED" in response.readline()
    finally:
        client.close()
    events = send(observe)
    assert [event.type for event in events] == [
        "RUN_STARTED",
        "STATE_SNAPSHOT",
        "MESSAGES_SNAPSHOT",
        "RUN_FINISHED",
    ]
    interrupt = events[-1].outcome.interrupts[0]
    assert interrupt.id == approval["approval_id"]
    assert interrupt.expires_at == approval["expires_at"]
    resume = observe | {
        "runId": "second",
        "parentRunId": "first",
        "resume": [
            {
                "interruptId": interrupt.id,
                "status": "resolved",
                "payload": {"approval_id": interrupt.id, "decision_id": "0" * 64},
            }
        ],
    }
    send(resume, 409)
    confirmed = post(
        f"/approvals/{digest}/decision",
        {"approval_id": interrupt.id, "confirm_plan": digest, "decision": "approve"},
        reviewer,
    )
    send(resume, 409)
    resume["resume"][0]["payload"]["decision_id"] = confirmed["decision_id"]
    send(resume | {"parentRunId": "unknown"}, 409)
    send(resume | {"threadId": "other"}, 409)
    for _ in range(2):
        result = send(resume)
        assert result[0].parent_run_id == "first"
        assert result[1].snapshot["run"]["state"] == "planned"
        assert result[-1].outcome.type == "success"
    _, log = _request(base, project + f"/runs/{digest}/events", token=operator)
    assert log.count(b"event: run.planned") == 1
