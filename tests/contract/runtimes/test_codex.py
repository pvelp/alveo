import pytest

from alveo.domain.runtime import ExecutableIdentity

_START = b'{"type":"thread.started","thread_id":"ab129901-f873-4344-aa54-93902e69e0a1"}\n'
_COMPLETE = (
    b'{"type":"turn.completed","usage":{"input_tokens":11,"output_tokens":5,'
    b'"cached_input_tokens":3,"reasoning_output_tokens":2}}\n'
)


def test_codex_translates_usage_and_ignores_raw_provider_diagnostics() -> None:
    from alveo.providers.runtimes.codex import parse_codex_stream

    stream = (
        _START + b'{"type":"turn.started"}\n'
        b'{"type":"item.completed","item":{"type":"agent_message","text":"cafe\xc3\xa9"}}\n'
        b'{"type":"arbitrary","detail":"private-value"}\n' + _COMPLETE
    )
    split = stream.index(b"\xc3") + 1
    result = parse_codex_stream([stream[:split], stream[split:]])
    assert [event.kind for event in result.events] == [
        "started",
        "progress",
        "progress",
        "unknown",
        "completed",
    ]
    assert result.events[-1].usage.input_tokens == 11
    assert result.events[-1].usage.cached_input_tokens == 3
    assert result.events[-1].to_dict()["kind"] == "completed"
    assert "private-value" not in repr(result)
    assert "cafe" not in repr(result)


@pytest.mark.parametrize(
    "stream",
    [
        b'{"type":"turn.started"}\n',
        b'{"type":"turn.completed","usage":',
        _COMPLETE.replace(b"11", b"-1"),
        _COMPLETE + _COMPLETE,
        b'{"type":"turn.started","type":"turn.started"}\n' + _COMPLETE,
        b'{"type":"from-future","data":1e309}\n' + _COMPLETE,
        b'{"type":"from-future","data":"' + b"x" * (64 * 1024) + b'"}\n',
    ],
)
def test_codex_rejects_incomplete_ambiguous_or_oversized_stream(stream: bytes) -> None:
    from alveo.domain.runtime import StreamError
    from alveo.providers.runtimes.codex import parse_codex_stream

    with pytest.raises(StreamError):
        parse_codex_stream([_START, stream])


def test_exec_pins_schema_and_never_uses_last_session() -> None:
    from hashlib import sha256

    from alveo.providers.runtimes.codex import CodexAdapter
    from alveo.providers.runtimes.headless import RESULT_SCHEMA

    session = "ab129901-f873-4344-aa54-93902e69e0a1"
    plan = CodexAdapter.plan(
        ExecutableIdentity("/bin/codex", 1, 2, 3, 4, 5), b"private input", session
    )
    assert plan.args == (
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
        "resume",
        session,
        "-",
    )
    assert plan.schema_sha256 == sha256(RESULT_SCHEMA.encode()).hexdigest()
    assert b"private input" == plan.stdin
    assert "private input" not in repr(plan.args)


@pytest.mark.parametrize(
    "text",
    [
        "done",
        "{}",
        '{"status":"blocked","summary":"api_key=xyz"}',
        '{"status":"blocked","summary":"ok","summary":"bad"}',
    ],
)
def test_terminal_success_alone_is_not_a_proposal(text) -> None:
    import json

    from alveo.domain.runtime import StreamError
    from alveo.providers.runtimes.codex import CodexAdapter

    msg = {"type": "item.completed", "item": {"type": "agent_message", "text": text}}
    with pytest.raises(StreamError):
        CodexAdapter.decoder()([_START, json.dumps(msg).encode() + b"\n", _COMPLETE])


def test_exec_proposal_is_separate_from_lifecycle() -> None:
    import json

    from alveo.providers.runtimes.codex import CodexAdapter

    answer = {"status": "proposed", "summary": "private proposal"}
    msg = {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(answer)}}
    decoder = CodexAdapter.decoder()
    events = decoder([_START, json.dumps(msg).encode() + b"\n", _COMPLETE]).events
    assert decoder.proposal.summary == "private proposal"
    assert "private" not in repr(events)
    assert events[-1].usage.output_tokens == 5


@pytest.mark.parametrize(
    "suffix",
    [
        _START.replace(b"ab129901", b"bb129901"),
        _COMPLETE + b'{"type":"turn.started"}\n',
    ],
)
def test_unvalidated_progress_is_never_delivered(suffix):
    from alveo.domain.runtime import StreamError
    from alveo.providers.runtimes.codex import CodexAdapter

    decoder = CodexAdapter.decoder()
    seen = []
    decoder.progress = seen.append
    with pytest.raises(StreamError):
        decoder([_START, suffix])
    assert [event.kind for event in seen] == ["started"]
    assert decoder.proposal is None
