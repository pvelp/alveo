"""Bounded JSONL framing and shared provider event validation."""

import json
import math
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Never
from uuid import UUID

from alveo.domain.runtime import RuntimeEvent, StreamError, Usage

_MAX_STREAM_BYTES = 1024 * 1024
_MAX_LINE_BYTES = 64 * 1024
_MAX_LINES = 2048


@dataclass(frozen=True, slots=True)
class ParsedStream:
    """Normalized wire observations ahead of process exit and output validation."""

    events: tuple[RuntimeEvent, ...]


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    record: dict[str, object] = {}
    for key, value in pairs:
        if key in record:
            raise StreamError("Provider JSONL contains a duplicate key.")
        record[key] = value
    return record


def _invalid_constant(_: str) -> Never:
    raise StreamError("Provider JSONL contains a nonfinite value.")


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise StreamError("Provider JSONL contains a nonfinite value.")
    return result


def _records(chunks: Iterable[bytes], line_limit: int) -> Iterator[dict[str, object]]:
    size = 0
    count = 0
    pending = b""
    for chunk in chunks:
        size += len(chunk)
        if size > _MAX_STREAM_BYTES:
            raise StreamError("Provider JSONL exceeds the stream size limit.")
        *lines, pending = (pending + chunk).split(b"\n")
        if len(pending) > line_limit:
            raise StreamError("Provider JSONL exceeds the line size limit.")
        for line in lines:
            if len(line) > line_limit:
                raise StreamError("Provider JSONL exceeds the line size limit.")
            count += 1
            if count > _MAX_LINES:
                raise StreamError("Provider JSONL exceeds the event limit.")
            try:
                record: object = json.loads(
                    line.decode("utf-8"),
                    object_pairs_hook=_unique_keys,
                    parse_constant=_invalid_constant,
                    parse_float=_finite_float,
                )
            except StreamError:
                raise
            except (ValueError, RecursionError):
                raise StreamError("Provider emitted malformed UTF-8 JSONL.") from None
            if not isinstance(record, dict) or not isinstance(record.get("type"), str):
                raise StreamError("Provider emitted an invalid event envelope.")
            yield record
    if pending:
        raise StreamError("Provider JSONL ended in a partial line.")


def parse_stream(
    chunks: Iterable[bytes],
    translate: Callable[[dict[str, object]], RuntimeEvent],
    *,
    progress: Callable[[RuntimeEvent], None] | None = None,
    line_limit: int = _MAX_LINE_BYTES,
) -> ParsedStream:
    events: list[RuntimeEvent] = []
    session: str | None = None
    terminal = False
    for record in _records(chunks, line_limit):
        event = translate(record)
        if terminal:
            raise StreamError("Provider emitted an event after the terminal record.")
        if event.kind == "started":
            if session is not None or event.session_id is None:
                raise StreamError("Provider emitted an invalid or duplicate session start.")
            session = event.session_id
        if event.session_id is not None and session is not None and event.session_id != session:
            raise StreamError("Provider changed session identity within a stream.")
        if event.kind == "completed" and session is None:
            raise StreamError("Provider completed without an observed session start.")
        terminal = event.kind in {"completed", "failed"}
        events.append(event)
        if progress and event.kind in {"started", "progress"}:
            progress(event)
    if not terminal:
        raise StreamError("Provider stream ended without a terminal record.")
    return ParsedStream(tuple(events))


def session_id(value: object) -> str:
    if isinstance(value, str) and len(value) == 36:
        try:
            identifier = UUID(value)
        except ValueError:
            pass
        else:
            if str(identifier) == value.lower():
                return str(identifier)
    raise StreamError("Provider emitted an invalid session identifier.")


def token_count(count: object) -> int:
    if not isinstance(count, int) or isinstance(count, bool) or not 0 <= count < 2**63:
        raise StreamError("Provider emitted an invalid token count.")
    return count


def usage(
    value: object,
    *,
    required: tuple[str, ...] = (),
    cached_field: str = "cached_input_tokens",
    write_field: str = "cache_write_input_tokens",
) -> Usage | None:
    if value is None and not required:
        return None
    if not isinstance(value, dict):
        raise StreamError("Provider emitted invalid token usage.")
    if any(field not in value for field in required):
        raise StreamError("Provider omitted required token usage fields.")

    def number(field: str) -> int | None:
        if field not in value:
            return None
        return token_count(value[field])

    return Usage(
        input_tokens=number("input_tokens"),
        output_tokens=number("output_tokens"),
        cached_input_tokens=number(cached_field),
        cache_write_input_tokens=number(write_field),
        reasoning_output_tokens=number("reasoning_output_tokens"),
    )
