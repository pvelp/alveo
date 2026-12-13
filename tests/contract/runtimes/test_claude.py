import pytest

from alveo.domain.runtime import ExecutableIdentity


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


def test_print_is_bare_tool_free_and_never_resumes_by_search() -> None:
    import json

    from alveo.domain.runtime import StreamError
    from alveo.providers.runtimes.claude import ClaudeAdapter

    args = ClaudeAdapter.plan(
        ExecutableIdentity("/bin/claude", 1, 2, 3, 4, 5), b"private input", None
    ).args
    for flag in ("--bare", "--print", "--strict-mcp-config", "--verbose"):
        assert flag in args
    for key, value in (
        ("--tools", ""),
        ("--permission-mode", "dontAsk"),
        ("--output-format", "stream-json"),
    ):
        assert args[args.index(key) + 1] == value
    assert json.loads(args[args.index("--json-schema") + 1])["additionalProperties"] is False
    assert "--resume" not in args
    with pytest.raises(StreamError):
        ClaudeAdapter.plan(
            ExecutableIdentity("/bin/claude", 1, 2, 3, 4, 5), b"private input", "--continue"
        )


@pytest.mark.parametrize("tools,servers", [([], []), (["Bash"], []), ([], ["ambient"])])
def test_print_checks_initial_tools_and_distinct_structured_result(tools, servers) -> None:
    import json

    from alveo.domain.runtime import StreamError
    from alveo.providers.runtimes.claude import ClaudeAdapter

    uid = "ab129901-f873-4344-aa54-93902e69e0a1"
    init = dict(type="system", subtype="init", session_id=uid, tools=tools, mcp_servers=servers)
    result = dict(
        type="result",
        subtype="success",
        is_error=False,
        session_id=uid,
        result="private",
        structured_output={"status": "blocked", "summary": "Needs review"},
    )
    lines = [json.dumps(row).encode() + b"\n" for row in (init, result)]
    decoder = ClaudeAdapter.decoder()
    if tools or servers:
        with pytest.raises(StreamError):
            decoder(lines)
        return
    assert "private" not in repr(decoder(lines))
    assert decoder.proposal.status == "blocked"
    del result["structured_output"]
    with pytest.raises(StreamError):
        ClaudeAdapter.decoder()([lines[0], json.dumps(result).encode() + b"\n"])


@pytest.mark.parametrize("provider", ["codex", "claude-code"])
def test_worker_reservation_is_exact_and_live_before_dispatch(provider, tmp_path):
    from dataclasses import replace
    from hashlib import sha256

    from alveo.domain.runtime import (
        CapabilityUnavailable,
        ContextRef,
        Invocation,
        PreparedContext,
        RoleRef,
        RuntimeScope,
        ScopeMismatch,
        SessionRef,
        StreamError,
    )
    from alveo.providers.runtimes.claude import ClaudeAdapter
    from alveo.providers.runtimes.codex import CodexAdapter
    from alveo.providers.runtimes.headless import HeadlessGrant
    from alveo.providers.runtimes.profiles import runtime_profiles
    from alveo.security.broker import BrokerRoot, ProcessTarget
    from alveo.security.isolation import Boundary, HostPlatform, WorkerProfile, Workload

    adapter_cls = CodexAdapter if provider == "codex" else ClaudeAdapter
    scope = RuntimeScope("tenant", "project", "designer", "worker", "box", "v1", "grant")
    task = Invocation(
        "task",
        "package",
        scope,
        PreparedContext(scope, "pin"),
        RoleRef("designer", "1"),
        "prompt",
        "task",
        frozenset({"resume", "worker-workspaces", "structured-output"}),
    )
    source = ContextRef(scope, ("artifact",))
    report = next(p for p in runtime_profiles() if p.profile_id == provider + "-headless")
    profile = WorkerProfile(report, HostPlatform.current(), Boundary.ISOLATED_WORKER)
    home = tmp_path.resolve() / "home"
    folder = tmp_path.resolve() / "work"
    for d in (home, folder):
        d.mkdir(mode=0o700)
    # A preview target suffices for pre-dispatch checks. It cannot dispatch a process.
    target = ProcessTarget(
        root=BrokerRoot.capture(folder),
        profile=profile,
        workload=Workload.REPOSITORY_CODE,
        invocation=task,
        home=BrokerRoot.capture(home),
    )
    session = SessionRef(provider, "ab129901-f873-4344-aa54-93902e69e0a1", scope)
    grant = HeadlessGrant(
        task,
        source,
        report.profile_id,
        "anthropic-api" if provider == "claude-code" else "native-openai",
        sha256(b"task").hexdigest(),
        session,
    )
    active = [grant]
    adapter = adapter_cls(grant, current=lambda: active[0], broker=target, prompt=b"task")
    assert adapter.prepare_context(source, scope) == task.context
    assert adapter.provision_role(task.role, task.context) == task.role
    with pytest.raises(ScopeMismatch):
        adapter.invoke(task)
    for field in (
        "project_id",
        "grant_id",
        "worker_id",
        "context_revision",
        "tenant_id",
        "role_id",
        "workspace_id",
    ):
        with pytest.raises(ScopeMismatch):
            adapter.resume(replace(session, scope=replace(scope, **{field: "different"})), task)
    with pytest.raises(ScopeMismatch):
        adapter.resume(replace(session, provider_id="bb129901-f873-4344-aa54-93902e69e0a1"), task)
    with pytest.raises(StreamError):
        adapter.resume(replace(session, provider_id="--last"), task)
    active[0] = None
    with pytest.raises(ScopeMismatch):
        adapter.resume(session, task)
    active[0] = grant
    ref = adapter.resume(session, task)
    assert adapter.cancel(ref).disposition == "unsupported"
    with pytest.raises(ScopeMismatch):
        adapter.resume(session, task)
    assert adapter.cleanup(ref).disposition == "confirmed"

    for bad in (
        replace(grant, authentication="consumer-login"),
        replace(
            grant,
            invocation=replace(
                task, required_capabilities=task.required_capabilities | {"approvals"}
            ),
        ),
    ):
        denied = adapter_cls(
            bad,
            current=lambda: bad,
            broker=replace(target, invocation=bad.invocation),
            prompt=b"task",
        )
        with pytest.raises(CapabilityUnavailable):
            denied.resume(session, bad.invocation)


def test_api_helper_is_fixed_and_identifies_no_account():
    from alveo.providers.runtimes.claude import ClaudeAdapter

    args = ClaudeAdapter.plan(ExecutableIdentity("/bin/claude", 1, 2, 3, 4, 5), b"task", None).args
    assert args[args.index("--settings") + 1] == '{"apiKeyHelper":"/run/alveo/anthropic-api-key"}'
