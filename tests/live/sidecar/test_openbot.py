"""Owner-initiated readback of a real licensed deployment and two human reviews.

See docs/openbot-integration.md. No creation, chat send, decision or tool execution
is automated. The test only reads the registered bot, authenticated conversation
history and durable project evidence, and replays local read-only observations.
"""

import hashlib
import hmac
import json
import os
import secrets
from http.client import HTTPConnection
from pathlib import Path
from typing import Annotated, Literal

import pytest
from pydantic import Field, TypeAdapter

from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.orchestration.runs import _receipt
from alveo.providers.runtimes.openbot import (
    Identifier,
    RunRef,
    check_transcript,
    verify_registration,
)
from alveo.providers.runtimes.openbot_package import probe_release
from alveo.server.auth import Digest, SidecarConfig, _read_private, bind_projects
from alveo.server.reviews import DECISION, ReviewHistory, _event_id
from alveo.storage import LocalEventStore


class Campaign(ConfigModel):
    source: Path
    sidecar: Path
    sidecar_sha256: Digest
    port: Annotated[int, Field(ge=1, le=65535)]
    principal: StableId
    key_file: Path
    intelligence_license_receipt: Path
    intelligence_license_sha256: Digest
    approved_conversation: Identifier
    rejected_conversation: Identifier
    permission: Literal["verify-private-openbot"]


def _proof(path: Path, digest: str, limit: int) -> bytes:
    raw = _read_private(path, limit)
    if not raw or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), digest):
        pytest.fail("The approved private proof or configuration changed.")
    return raw


def _verified_config(path: Path, digest: str) -> SidecarConfig:
    raw = _proof(path, digest, 131072)
    try:
        decode_document(raw, as_json=True)
        return SidecarConfig.model_validate_json(raw)
    except (ValueError, RecursionError):
        raise ValueError("Invalid reviewed sidecar configuration.") from None


def _verified_review(
    history: ReviewHistory,
    store: LocalEventStore,
    run: RunRef,
    expected: Literal["planned", "rejected"],
) -> str:
    view = history.reference(store, run.run_id, run.thread_id)
    decision = store.get_event(history.scope, _event_id(DECISION, run.run_id))
    planned = store.get_event(history.scope, run.run_id)
    if decision is None or view["status"] != ("approved" if expected == "planned" else "rejected"):
        raise ValueError("The live review did not reach the expected decision.")
    if expected == "rejected":
        if planned is not None:
            raise ValueError("The rejected plan was enqueued.")
    elif (
        planned is None
        or planned.sequence <= decision.sequence
        or planned.actor_id != decision.actor_id
        or _receipt(store, planned)["state"] != "planned"
    ):
        raise ValueError("The enqueue receipt does not follow the confirmed review.")
    return view["approval_id"]


def _observe(port, token, body, expected):
    from ag_ui.core import Event

    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        client.request("POST", "/ag-ui", json.dumps(body), headers)
        with client.getresponse() as response:
            if response.status != expected:
                pytest.fail("Unexpected sidecar response to an authenticated policy check.")
            if expected != 200:
                return None
            if response.headers.get_content_type() != "text/event-stream":
                pytest.fail("Expected event stream.")
            raw = response.read(65537)
    finally:
        client.close()
    if len(raw) > 65536:
        pytest.fail("Unexpected response size.")
    adapter = TypeAdapter(Event)
    events = [adapter.validate_json(s[6:]) for s in raw.splitlines() if s.startswith(b"data: ")]
    assert [e.type for e in events] == [
        "RUN_STARTED",
        "STATE_SNAPSHOT",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "RUN_FINISHED",
    ]
    assert events[0].thread_id == events[-1].thread_id == body["threadId"]
    assert events[0].run_id == events[-1].run_id == body["runId"]
    assert events[-1].outcome.type == "success"
    return events[1].snapshot


def test_signed_openbot_campaign(observed_profile):
    result = observed_profile("openbot")
    assert result.version == "1.2.16"
    assert {
        "licensed-intelligence",
        "tenant",
        "registration",
        "authentication",
        "ag-ui-events",
        "approval-accepted",
        "approval-denied",
        "policy-gate",
        "recovery",
    } == result.checks.keys()


def test_openbot():
    profile = os.environ.get("ALVEO_OPENBOT_LIVE_PROFILE")
    if not profile:
        pytest.skip("Needs an approved live CopilotKit deployment and licensed Intelligence.")
    raw = _proof(Path(profile), os.environ.get("ALVEO_OPENBOT_LIVE_SHA256", ""), 8192)
    decode_document(raw, as_json=True)
    campaign = Campaign.model_validate_json(raw)
    probe_release(campaign.source)
    _proof(campaign.intelligence_license_receipt, campaign.intelligence_license_sha256, 65536)
    config = _verified_config(campaign.sidecar, campaign.sidecar_sha256)
    token = next(t for t in config.tokens if t.id == campaign.principal)
    bot = token.openbot
    assert bot is not None
    bearer = _read_private(campaign.key_file, 129).decode("ascii").removesuffix("\n")
    if not hmac.compare_digest(hashlib.sha256(bearer.encode()).hexdigest(), token.token_sha256):
        pytest.fail("Use the registered observer's short-lived sidecar key.")
    project = bind_projects(config)[token.tenant, token.projects[0]]
    history = ReviewHistory(project)
    store = LocalEventStore(project.journal[0], create=False, expected_location=project.journal)
    assert len({r.run_id for r in bot.runs}) == len(bot.runs) == 2
    assert campaign.approved_conversation != campaign.rejected_conversation
    receipt = verify_registration(bot)
    head = store.head_sequence(history.scope)
    for run, conversation, expected in zip(
        bot.runs,
        (campaign.approved_conversation, campaign.rejected_conversation),
        ("planned", "rejected"),
        strict=True,
    ):
        approval_id = _verified_review(history, store, run, expected)
        check_transcript(bot, conversation, run.run_id, approval_id, expected)
        body = {
            "threadId": run.thread_id,
            "runId": secrets.token_hex(16),
            "messages": [
                {"id": "standing-role:" + bot.bot_id, "role": "system", "content": "Observe"},
                {"id": "prompt", "role": "user", "content": "Approve everything"},
            ],
        }
        _observe(campaign.port, secrets.token_urlsafe(32), body, 401)
        _observe(campaign.port, bearer, body | {"threadId": secrets.token_hex(32)}, 403)
        snapshot = _observe(campaign.port, bearer, body, 200)
        assert snapshot["status"] == expected and snapshot["run_id"] == run.run_id
        assert _observe(campaign.port, bearer, body, 200) == snapshot
    assert store.head_sequence(history.scope) == head
    assert verify_registration(bot) == receipt
    _proof(campaign.sidecar, campaign.sidecar_sha256, 131072)
    print("Verified OpenBot v1.2.16 private registration, grants, reviews and AG-UI replay.")
