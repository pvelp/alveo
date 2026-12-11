"""Interpret lifecycle metadata from Codex 0.175.0 exec JSONL recordings."""

from collections.abc import Iterable

from alveo.domain.runtime import RuntimeEvent

from ._wire import ParsedStream, parse_stream, session_id, usage

_USAGE_FIELDS = ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_output_tokens")


def _translate(record: dict[str, object]) -> RuntimeEvent:
    match record["type"]:
        case "thread.started":
            return RuntimeEvent("started", session_id=session_id(record.get("thread_id")))
        case "turn.started" | "item.started" | "item.updated" | "item.completed":
            return RuntimeEvent("progress")
        case "turn.completed":
            return RuntimeEvent("completed", usage(record.get("usage"), required=_USAGE_FIELDS))
        case "turn.failed" | "error":
            return RuntimeEvent("failed")
        case _:
            return RuntimeEvent("unknown")


def parse_codex_stream(chunks: Iterable[bytes]) -> ParsedStream:
    """Parse lifecycle evidence while dropping model text, tools and diagnostics."""

    return parse_stream(chunks, _translate)
