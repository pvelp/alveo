"""Interpret lifecycle metadata from Claude Code 2.1.345 print stream-json recordings."""

from collections.abc import Iterable
from typing import TYPE_CHECKING

from alveo.domain.runtime import ExecutableIdentity

from .headless import RESULT_SCHEMA, HeadlessAdapter, OutputDecoder

if TYPE_CHECKING:
    from .process import ProcessPlan

from alveo.domain.runtime import EventKind, RuntimeEvent, StreamError

from ._wire import ParsedStream, parse_stream, session_id, usage

_FAILURE_SUBTYPES = (
    "error_during_execution",
    "error_max_turns",
    "error_max_budget_usd",
    "error_max_structured_output_retries",
)


def _translate(record: dict[str, object]) -> RuntimeEvent:
    event_type = record["type"]
    subtype = record.get("subtype")
    if event_type == "system" and subtype == "init":
        return RuntimeEvent("started", session_id=session_id(record.get("session_id")))
    if event_type == "result":
        is_error = record.get("is_error")
        kind: EventKind
        if subtype == "success" and is_error is False:
            kind = "completed"
        elif subtype in _FAILURE_SUBTYPES and is_error is True:
            kind = "failed"
        else:
            raise StreamError("Claude emitted an inconsistent or unsupported result status.")
        return RuntimeEvent(
            kind,
            usage(
                record.get("usage"),
                cached_field="cache_read_input_tokens",
                write_field="cache_creation_input_tokens",
            ),
            session_id(record.get("session_id")),
        )
    if event_type in ("assistant", "user", "stream_event"):
        return RuntimeEvent("progress")
    return RuntimeEvent("unknown")


def parse_claude_stream(chunks: Iterable[bytes]) -> ParsedStream:
    """Parse lifecycle metadata independently of result text and structured payloads."""

    return parse_stream(chunks, _translate)


def _output(row: dict[str, object]) -> tuple[RuntimeEvent, object]:
    event = _translate(row)
    if event.kind == "started" and (
        row.get("tools") not in ([], ["StructuredOutput"]) or row.get("mcp_servers") != []
    ):
        raise StreamError("Unexpected Claude tools or MCP servers.")
    if event.kind == "completed":
        if row.get("permission_denials", []) != []:
            raise StreamError("Claude reported a permission denial.")
        return event, row.get("structured_output")
    return event, None


class ClaudeAdapter(HeadlessAdapter):
    provider = "claude-code"
    auth_modes = frozenset({"anthropic-api"})

    @staticmethod
    def plan(executable: ExecutableIdentity, prompt: bytes, resume: str | None) -> "ProcessPlan":
        from .process import ProcessPlan

        args = (
            "--bare",
            "--settings",
            '{"apiKeyHelper":"/run/alveo/anthropic-api-key"}',
            "--print",
            "--output-format",
            "stream-json",
            "--verbose",
            "--json-schema",
            RESULT_SCHEMA,
            "--permission-mode",
            "dontAsk",
            "--strict-mcp-config",
            "--tools",
            "",
        )
        suffix = ("--resume", session_id(resume)) if resume is not None else ()
        return ProcessPlan(executable, (*args, *suffix), prompt)

    @staticmethod
    def decoder(expected: str | None = None) -> OutputDecoder:
        return OutputDecoder(_output, expected)
