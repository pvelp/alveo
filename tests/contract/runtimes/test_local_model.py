"""A disposable Chat Completions peer exercises the actual loopback transport."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from alveo.domain.runtime import (
    CapabilityUnavailable,
    Invocation,
    PreparedContext,
    RoleRef,
    RuntimeScope,
    StreamError,
)
from alveo.providers.runtimes.local_model import LocalGrant, LocalModelBroker
from alveo.security.network import Access, Disclosure
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyLayer,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)

INPUT = b"Plan a release"
CONTEXT = b"Target is Linux"
ANSWER = {"status": "proposed", "summary": "Test Linux"}
TOOL = {"id": "call_1", "type": "function", "function": {"name": "read_input", "arguments": "{}"}}


@pytest.fixture
def peer():
    requests, responses = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            assert "Authorization" not in self.headers
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, message = responses.pop(0)
            choice = {
                "message": {"role": "assistant", **message},
                "finish_reason": "tool_calls" if "tool_calls" in message else "stop",
            }
            body = json.dumps(
                {
                    "model": "example",
                    "choices": [choice],
                    "usage": {"prompt_tokens": 7, "completion_tokens": 3},
                }
            ).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield server.server_port, requests, responses
        finally:
            server.shutdown()
            thread.join()


def setup_local(peer, features=frozenset(), required=frozenset()):
    scope = RuntimeScope("org", "app", "developer", "worker", "box", "v1", "grant")
    task = Invocation(
        "job",
        "task",
        scope,
        PreparedContext(scope, "view"),
        RoleRef("developer", "v1"),
        "brief",
        "task",
        required,
    )
    policy_scope = PolicyScope(
        Principal(actor_id="worker", tenant_id="org", project_id="app"),
        Resource(
            tenant_id="org",
            project_id="app",
            object_id="brief",
            version="v1",
            audience="local:model",
        ),
        Action(capability="disclosure", operation="api"),
    )
    item = Disclosure(policy_scope, "box", "task", "internal", "p1")
    policy = PolicyContext(
        revision="p1",
        **{
            layer.value: (PolicyRule(layer.value, policy_scope, Disposition.ALLOW, ()),)
            for layer in PolicyLayer
        },
    )
    classes = frozenset({"internal"})
    expiry = datetime.now(UTC) + timedelta(minutes=1)
    access = Access(item, policy, expiry, classes, classes, provider_approved=True)
    grant = LocalGrant(
        task,
        item,
        peer[0],
        "example",
        "1.1",
        "a" * 64,
        expiry,
        features,
        sha256(INPUT).hexdigest(),
        sha256(CONTEXT).hexdigest(),
    )
    active = [(grant, access)]
    return grant, active


@pytest.mark.parametrize("required", ["tools", "structured-output", "shell"])
def test_missing_required_feature_denied_before_contact(peer, required):
    grant, active = setup_local(peer, required=frozenset({required}))
    with pytest.raises(CapabilityUnavailable, match=required):
        LocalModelBroker(grant, lambda: active[0]).complete(INPUT)
    assert not peer[1]


def test_fallback_is_text_only_when_optional(peer, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    grant, active = setup_local(peer)
    peer[2].append((200, {"content": "review locally"}))
    result = LocalModelBroker(grant, lambda: active[0]).complete(INPUT)
    assert "tools" not in peer[1][0] and "response_format" not in peer[1][0]
    assert result.text == "review locally" and result.proposal is None
    assert "review locally" not in repr(result)
    assert result.usage.input_tokens == 7


def test_granted_tool_reads_only_authorized_input_and_validates_proposal(peer):
    features = frozenset({"tools", "structured-output"})
    grant, active = setup_local(peer, features, features)
    peer[2].extend([(200, {"tool_calls": [TOOL]}), (200, {"content": json.dumps(ANSWER)})])
    result = LocalModelBroker(grant, lambda: active[0]).complete(INPUT, read_input=lambda: CONTEXT)
    assert peer[1][0]["response_format"]["json_schema"]["strict"]
    assert peer[1][1]["messages"][-1]["content"] == CONTEXT.decode()
    assert "tools" not in peer[1][1]
    assert result.proposal.summary == ANSWER["summary"] and result.usage.input_tokens == 14


@pytest.mark.parametrize("case", ["scope", "endpoint", "policy", "expiry", "revoked", "input"])
def test_authority_matches_at_dispatch(peer, case):
    grant, active = setup_local(peer)
    _, access = active[0]
    if case == "scope":
        task = grant.invocation
        grant = replace(
            grant, invocation=replace(task, scope=replace(task.scope, project_id="other"))
        )
        active[0] = grant, access
    if case == "endpoint":
        grant = replace(grant, port=1)
    if case == "policy":
        active[0] = grant, replace(access, owner_classes=frozenset())
    if case == "expiry":
        grant = replace(grant, expires_at=datetime.now(UTC))
        active[0] = grant, access
    if case == "revoked":
        active[0] = None
    with pytest.raises((PermissionError, CapabilityUnavailable)):
        LocalModelBroker(grant, lambda: active[0]).complete(
            b"changed" if case == "input" else INPUT
        )
    assert not peer[1]


def test_no_disclosure_after_tool_revocation(peer):
    grant, active = setup_local(peer, frozenset({"tools"}))
    peer[2].append((200, {"tool_calls": [TOOL]}))

    def read():
        active[0] = None
        return CONTEXT

    with pytest.raises(PermissionError):
        LocalModelBroker(grant, lambda: active[0]).complete(INPUT, read_input=read)
    assert len(peer[1]) == 1


@pytest.mark.parametrize(
    "status,message",
    [
        (302, {"content": "go elsewhere"}),
        (200, {"content": "unstructured"}),
        (200, {"tool_calls": [TOOL]}),
        (200, {"content": "x" * 70000}),
    ],
)
def test_no_redirect_or_silent_downgrade_or_undeclared_tools(peer, status, message):
    grant, active = setup_local(peer, frozenset({"structured-output"}))
    peer[2].append((status, message))
    with pytest.raises(StreamError):
        LocalModelBroker(grant, lambda: active[0]).complete(INPUT)
    assert len(peer[1]) == 1


def test_malformed_context_pin_cannot_enable_a_tool(peer):
    grant, active = setup_local(peer, frozenset({"tools"}))
    grant = replace(grant, context_sha256="bogus")
    active[0] = grant, active[0][1]
    with pytest.raises(PermissionError):
        LocalModelBroker(grant, lambda: active[0]).complete(INPUT, read_input=lambda: CONTEXT)
    assert not peer[1]
