"""Opt-in, read-only Chat Completions on an independently qualified local listener."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPConnection, HTTPException

from alveo.domain.runtime import CapabilityUnavailable, Invocation, StreamError, Usage
from alveo.security.network import Access, Disclosure, read_authorized, require_access
from alveo.security.secrets import validate_task_text

from ._proposal import Proposal, decode_object, proposal
from ._wire import token_count

_FEATURES = frozenset({"structured-output", "tools"})
_TOOL = {
    "type": "function",
    "function": {
        "name": "read_input",
        "description": "Retrieve the approved task context once.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}
_DENIED = "A live grant for this exact local inference is required."


@dataclass(frozen=True, slots=True)
class LocalGrant:
    """Trusted verifier output. The host owns listener identity, confinement and revocation."""

    invocation: Invocation
    item: Disclosure
    port: int
    model: str
    version: str
    evidence_sha256: str
    expires_at: datetime
    measured: frozenset[str]
    prompt_sha256: str
    context_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class LocalResult:
    text: str | None = field(repr=False)
    proposal: Proposal | None
    usage: Usage | None


def _text(data: bytes, digest: str | None) -> str:
    if not isinstance(data, bytes) or len(data) > 32768 or sha256(data).hexdigest() != digest:
        raise PermissionError(_DENIED)
    try:
        text = data.decode()
        validate_task_text(text)
        return text
    except ValueError:
        pass
    raise PermissionError(_DENIED)


def _usage(value: object) -> Usage | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise StreamError("Malformed local usage.")
    return Usage(
        token_count(value.get("prompt_tokens")), token_count(value.get("completion_tokens"))
    )


def _sum(first: Usage | None, last: Usage | None) -> Usage | None:
    if not first or not last:
        return None
    return Usage(
        token_count((first.input_tokens or 0) + (last.input_tokens or 0)),
        token_count((first.output_tokens or 0) + (last.output_tokens or 0)),
    )


def _call(value: object) -> str:
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
        call = value[0]
        identifier = call.get("id")
        if (
            isinstance(identifier, str)
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", identifier)
            and call
            == {
                "id": identifier,
                "type": "function",
                "function": {"name": "read_input", "arguments": "{}"},
            }
        ):
            return identifier
    raise StreamError("Unsupported local tool call.")


@dataclass(frozen=True, slots=True)
class LocalModelBroker:
    """One bounded inference, optionally followed by a single authorized input read."""

    grant: LocalGrant
    current: Callable[[], tuple[LocalGrant, Access] | None]

    def _access(self) -> Access:
        g = self.grant
        job = g.invocation
        scope = job.scope
        principal = g.item.scope.principal
        resource = g.item.scope.resource
        resolved = self.current()
        if (
            resolved is None
            or resolved[0] != g
            or resolved[1].provider_approved is not True
            or g.expires_at.utcoffset() is None
            or datetime.now(UTC) >= g.expires_at
            or type(g.port) is not int
            or not 1 <= g.port <= 65535
            or not re.fullmatch(r"[a-zA-Z0-9._:/-]{1,128}", g.model)
            or not re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", g.version)
            or not re.fullmatch(r"[0-9a-f]{64}", g.evidence_sha256)
            or (
                g.context_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", g.context_sha256)
            )
            or not isinstance(g.measured, frozenset)
            or not g.measured <= _FEATURES
            or job.context.scope != scope
            or job.role.role_id != scope.role_id
            or not scope.grant_id
            or not job.invocation_id
            or job.input_kind != "task"
            or (principal.tenant_id, principal.project_id, principal.actor_id)
            != (scope.tenant_id, scope.project_id, scope.worker_id)
            or (resource.object_id, resource.version, g.item.workspace, g.item.task)
            != (job.input_ref, scope.context_revision, scope.workspace_id, job.work_package_id)
            or resource.audience != "local:model"
            or g.item.scope.action.operation != "api"
        ):
            raise PermissionError(_DENIED)
        return resolved[1]

    def _request(self, body: dict[str, object]) -> tuple[dict[str, object], str, Usage | None]:
        g = self.grant
        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        require_access(g.item, self._access)
        # No proxy discovery, redirects, DNS destination, authentication or automatic retries.
        connection = HTTPConnection("127.0.0.1", g.port, timeout=5)
        try:
            connection.connect()
            require_access(g.item, self._access)
            connection.request(
                "POST",
                "/v1/chat/completions",
                payload,
                {"Content-Type": "application/json", "Connection": "close"},
            )
            with connection.getresponse() as response:
                if (
                    response.status != 200
                    or response.headers.get_content_type() != "application/json"
                    or response.getheader("Content-Encoding") is not None
                ):
                    raise StreamError("Local model rejected the requested profile.")
                data = response.read(65537)
                if len(data) > 65536 or response.length:
                    raise StreamError("Incomplete or oversized local response.")
                reply = decode_object(data.decode())
        except (OSError, HTTPException, UnicodeError):
            raise StreamError("Local transport failed.") from None
        finally:
            connection.close()
        require_access(g.item, self._access)
        choices = reply.get("choices")
        if (
            reply.get("model") != g.model
            or not isinstance(choices, list)
            or len(choices) != 1
            or not isinstance(choices[0], dict)
        ):
            raise StreamError("Unexpected local response envelope.")
        message = choices[0].get("message")
        reason = choices[0].get("finish_reason")
        if (
            not isinstance(message, dict)
            or message.get("role") != "assistant"
            or message.get("refusal")
            or message.get("function_call")
            or not isinstance(reason, str)
        ):
            raise StreamError("Expected one assistant response.")
        return message, reason, _usage(reply.get("usage"))

    def complete(
        self, prompt: bytes, *, read_input: Callable[[], bytes] | None = None
    ) -> LocalResult:
        g = self.grant
        require_access(g.item, self._access)
        tools = "tools" in g.measured and read_input is not None and g.context_sha256 is not None
        available = g.measured if tools else g.measured - {"tools"}
        missing = g.invocation.required_capabilities - available
        if missing:
            raise CapabilityUnavailable(
                "Unavailable local capabilities: " + ", ".join(sorted(missing))
            )
        messages: list[dict[str, object]] = [
            {"role": "user", "content": _text(prompt, g.prompt_sha256)}
        ]
        body: dict[str, object] = {"model": g.model, "messages": messages, "stream": False}
        structured = "structured-output" in available
        if structured:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "proposal",
                    "strict": True,
                    "schema": Proposal.model_json_schema(),
                },
            }
        if tools:
            body["tools"] = [_TOOL]
        message, reason, usage = self._request(body)
        if reason == "tool_calls" and tools and read_input is not None:
            identifier = _call(message.get("tool_calls"))
            context = read_authorized(g.item, self._access, read_input)
            messages.extend(
                [
                    {"role": "assistant", "tool_calls": message["tool_calls"]},
                    {
                        "role": "tool",
                        "tool_call_id": identifier,
                        "content": _text(context, g.context_sha256),
                    },
                ]
            )
            del body["tools"]
            message, reason, last = self._request(body)
            usage = _sum(usage, last)
        content = message.get("content")
        if reason != "stop" or message.get("tool_calls") or not isinstance(content, str):
            raise StreamError("Expected a complete local result.")
        if structured:
            return LocalResult(None, proposal(decode_object(content)), usage)
        try:
            if len(content.encode()) <= 8192:
                validate_task_text(content)
                return LocalResult(content, None, usage)
        except ValueError:
            pass
        raise StreamError("Invalid local text result.")
