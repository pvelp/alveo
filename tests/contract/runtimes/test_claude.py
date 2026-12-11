import pytest


def test_claude_distinguishes_terminal_failure_from_result_text() -> None:
    from alveo.providers.runtimes.claude import parse_claude_stream

    id_ = b"ab129901-f873-4344-aa54-93902e69e0a1"
    result = parse_claude_stream(
        [
            b'{"type":"system","subtype":"init","session_id":"' + id_ + b'"}\n'
            b'{"type":"assistant","message":{"content":[{"type":"text","text":"done"}]}}\n'
            b'{"type":"result","subtype":"error_during_execution","is_error":true,'
            b'"result":"private-value","session_id":"' + id_ + b'",'
            b'"usage":{"input_tokens":7,"output_tokens":2}}\n',
        ]
    )
    assert [event.kind for event in result.events] == ["started", "progress", "failed"]
    assert result.events[-1].usage.output_tokens == 2
    assert "private-value" not in repr(result)


@pytest.mark.parametrize(
    "body",
    [
        b'{"type":"result","subtype":"success","is_error":true}',
        b'{"type":"result","subtype":"invented","is_error":false}',
        b'{"type":"result","subtype":"success","is_error":false,"session_id":"bad"}',
    ],
)
def test_claude_rejects_invalid_terminal_records(body: bytes) -> None:
    from alveo.domain.runtime import StreamError
    from alveo.providers.runtimes.claude import parse_claude_stream

    with pytest.raises(StreamError):
        parse_claude_stream([body + b"\n"])
