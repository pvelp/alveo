"""Interpret lifecycle metadata from Codex 0.175.0 exec JSONL recordings."""

from collections.abc import Iterable
from hashlib import sha256
from typing import TYPE_CHECKING

from alveo.domain.runtime import ExecutableIdentity, StreamError

from ._proposal import decode_object
from .headless import RESULT_SCHEMA, HeadlessAdapter, OutputDecoder

if TYPE_CHECKING:
    from .process import ProcessPlan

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


def _output(row: dict[str, object]) -> tuple[RuntimeEvent, object]:
    item = row.get("item")
    if (
        row["type"] == "item.completed"
        and isinstance(item, dict)
        and item.get("type") == "agent_message"
    ):
        text = item.get("text")
        if not isinstance(text, str):
            raise StreamError("Malformed agent message.")
        # Earlier commentary may be plain text. Only the last message can qualify.
        try:
            answer = decode_object(text)
        except StreamError:
            answer = {}
        return _translate(row), answer
    return _translate(row), None


class CodexAdapter(HeadlessAdapter):
    provider = "codex"
    auth_modes = frozenset({"native-openai", "openai-api"})

    @staticmethod
    def plan(executable: ExecutableIdentity, prompt: bytes, resume: str | None) -> "ProcessPlan":
        from .process import ProcessPlan

        args = (
            "--config",
            'approval_policy="never"',
            "exec",
            "--ignore-user-config",
            "--skip-git-repo-check",
            "--cd",
            ".",
            "--json",
            "--sandbox",
            "read-only",
            "--output-schema",
            "alveo-result.schema.json",
        )
        suffix = ("resume", session_id(resume), "-") if resume is not None else ("-",)
        return ProcessPlan(
            executable,
            (*args, *suffix),
            prompt,
            schema_sha256=sha256(RESULT_SCHEMA.encode()).hexdigest(),
        )

    @staticmethod
    def decoder(expected: str | None = None, *, code_reply: bool = False) -> OutputDecoder:
        return OutputDecoder(_output, expected, code_reply=code_reply)
