import json
from dataclasses import replace
from typing import cast

import pytest

from alveo.domain.runtime import (
    CapabilityUnavailable,
    Invocation,
    InvocationRef,
    RuntimeAdapter,
    RuntimeEvent,
    RuntimeScope,
    ScopeMismatch,
    SessionRef,
    Usage,
)


def test_session_cannot_resume_in_another_scope() -> None:
    scope = RuntimeScope("tenant", "project", "role", "worker", "workspace", "context", "grant")
    session = SessionRef("example-runtime", "opaque-provider-token", scope)
    session.require_scope("example-runtime", scope)

    for changed in (
        replace(scope, tenant_id="other"),
        replace(scope, project_id="other"),
        replace(scope, role_id="other"),
        replace(scope, worker_id="other"),
        replace(scope, workspace_id="other"),
        replace(scope, context_revision="other"),
        replace(scope, grant_id="other"),
    ):
        with pytest.raises(ScopeMismatch):
            session.require_scope("example-runtime", changed)
    with pytest.raises(ScopeMismatch):
        session.require_scope("claude-code", scope)


def test_unimplemented_optional_operations_report_explicit_capability_failures() -> None:
    scope = RuntimeScope("tenant", "project", "role", "worker", "workspace", "context", "grant")
    invocation = InvocationRef("coordinator-invocation", scope)
    instance = cast(RuntimeAdapter, object())
    session = SessionRef("example-runtime", "opaque-provider-token", scope)
    with pytest.raises(CapabilityUnavailable, match="cancellation"):
        RuntimeAdapter.cancel(instance, invocation)
    with pytest.raises(CapabilityUnavailable, match="resume"):
        RuntimeAdapter.resume(instance, session, cast(Invocation, object()))


def test_event_serialization_remains_provider_neutral_and_preserves_unknown_usage() -> None:
    event = RuntimeEvent("unknown", usage=Usage(output_tokens=0))
    payload = json.loads(json.dumps(event.to_dict()))
    assert payload == {
        "schema_version": 1,
        "kind": "unknown",
        "session_id": None,
        "usage": {
            "input_tokens": None,
            "output_tokens": 0,
            "cached_input_tokens": None,
            "cache_write_input_tokens": None,
            "reasoning_output_tokens": None,
        },
    }
