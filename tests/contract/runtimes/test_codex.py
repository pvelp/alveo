import pytest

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
