"""Independent observation of a genuine Codex execution and worker denial."""


def test_authenticated_codex(observed_profile):
    result = observed_profile("codex")
    assert result.version == "0.175.0"
    assert {
        "artifact",
        "scope-denial",
        "usage-availability",
        "resume",
        "cancellation",
    } <= result.checks.keys()


def test_pinned_native_cli_on_disposable_worker(tmp_path):
    """Opt-in native transport, independent of production admission or the release gate."""
    import hashlib
    import json
    import os
    import platform
    import selectors
    import signal
    import subprocess
    import time
    from pathlib import Path

    import pytest

    from alveo.domain.runtime import ExecutableIdentity
    from alveo.providers.runtimes.codex import CodexAdapter
    from alveo.providers.runtimes.headless import RESULT_SCHEMA

    if os.getenv("ALVEO_TEST_CODEX_NATIVE") != "approved-disposable-worker":
        pytest.skip("No authorized Codex worker selected.")
    assert platform.system() == "Darwin" and platform.machine() == "arm64"
    binary = Path(os.environ["ALVEO_TEST_CODEX_BINARY"])
    home = Path(os.environ["ALVEO_TEST_CODEX_HOME"])
    boundary = Path(os.environ["ALVEO_TEST_CODEX_BOUNDARY"])
    assert all(p.is_absolute() and not p.is_symlink() for p in (binary, home, boundary))
    assert home.stat().st_uid == os.getuid() and home.stat().st_mode & 0o077 == 0
    assert home.resolve() != Path.home().resolve()
    assert (
        hashlib.sha256(boundary.read_bytes()).hexdigest()
        == os.environ["ALVEO_TEST_BOUNDARY_SHA256"]
    )
    assert hashlib.sha256(binary.read_bytes()).hexdigest() == (
        "6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8"
    )
    info = binary.stat()
    executable = ExecutableIdentity(
        str(binary), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    )
    assert (home / ".codex").resolve() == home / ".codex"
    root = tmp_path.resolve() / "work"
    root.mkdir(mode=0o700)
    (root / "alveo-result.schema.json").write_text(RESULT_SCHEMA)
    marker = root.parent / "private-sibling"
    with marker.open("x") as handle:
        handle.write(RESULT_SCHEMA)
    env = {
        "HOME": str(home),
        "CODEX_HOME": str(home / ".codex"),
        "PATH": "/usr/bin:/bin",
        "LANG": "en_US.UTF-8",
        "TMPDIR": str(root),
    }
    prefix = ["/usr/bin/sandbox-exec", "-D", "DENIED=" + str(marker), "-f", str(boundary)]

    def run(*args, stdin=b""):
        try:
            return subprocess.run(
                [*prefix, *args], input=stdin, env=env, cwd=root, timeout=75, capture_output=True
            )
        except subprocess.TimeoutExpired:
            pytest.fail("Native invocation timed out.", pytrace=False)

    assert run("/bin/cat", str(root / "alveo-result.schema.json")).stdout == RESULT_SCHEMA.encode()
    denied = run("/bin/cat", str(marker))
    assert denied.returncode != 0 and not denied.stdout and b"not permitted" in denied.stderr
    version = run(str(binary), "--version")
    assert version.returncode == 0 and version.stdout.strip() == b"codex-cli 0.175.0"
    # The operator's dedicated worker removes optional tools before the first prompt.
    options = [
        "-c",
        "project_doc_max_bytes=0",
        "-c",
        'web_search="disabled"',
        "-c",
        'model_reasoning_effort="low"',
    ]
    for tool in (
        "shell_tool",
        "unified_exec",
        "plugins",
        "shell_snapshot",
        "apps",
        "hooks",
        "multi_agent",
        "code_mode_host",
    ):
        options.extend(["--disable", tool])
    denied = run(
        str(binary),
        *options,
        "exec",
        "--ignore-user-config",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--output-schema",
        str(marker),
        "-",
        stdin=b"Test",
    )
    if denied.returncode == 0 or b"not permitted" not in denied.stderr.lower():
        pytest.fail("Expected an OS denial on the Codex schema read.", pytrace=False)
    print("Codex read denied", denied.returncode)
    session = None
    for target in ("Violet 27", "Violet 28"):
        prompt = (
            "Synthetic acceptance check. Do not use any tools, files or external actions. "
            "Respond with status proposed and the summary exactly " + target + "."
        ).encode()
        plan = CodexAdapter.plan(executable, prompt, session)
        out = root / ("resume.json" if session else "initial.json")
        arguments = list(plan.args)
        arguments[arguments.index("--json") : arguments.index("--json")] = [
            "--output-last-message",
            out.name,
        ]
        call = run(plan.executable.path, *options, *arguments, stdin=plan.stdin)
        if call.returncode:
            pytest.fail(f"Native invocation failed with exit {call.returncode}.")
        decoder = CodexAdapter.decoder(session)
        events = decoder([call.stdout]).events
        assert events[-1].kind == "completed" and events[-1].usage is not None
        assert decoder.proposal and decoder.proposal.summary.rstrip(".") == target
        assert decoder.proposal.status == "proposed"
        assert json.loads(out.read_bytes()) == decoder.proposal.model_dump()
        session = events[0].session_id
        assert session
        print(
            json.dumps(
                {
                    "version": "0.175.0",
                    "exit": call.returncode,
                    "input_tokens": events[-1].usage.input_tokens,
                    "output_tokens": events[-1].usage.output_tokens,
                    "wire_sha256": hashlib.sha256(call.stdout).hexdigest(),
                    "artifact": decoder.proposal.artifact_id,
                }
            )
        )
    # Confirm process cancellation after a real turn begins. A remote outcome stays unknown.
    fresh = CodexAdapter.plan(
        executable, b"Do not use tools. Reply with status blocked and summary Test.", None
    )
    with subprocess.Popen(
        [*prefix, str(binary), *options, *fresh.args],
        env=env,
        cwd=root,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        bufsize=0,
    ) as process:
        try:
            process.stdin.write(fresh.stdin)
            process.stdin.close()
            deadline = time.monotonic() + 30
            pending = b""
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while time.monotonic() < deadline and selector.select(
                    max(0, deadline - time.monotonic())
                ):
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk or len(pending) > 65536:
                        break
                    *lines, pending = (pending + chunk).split(b"\n")
                    if any(json.loads(row)["type"] == "turn.started" for row in lines):
                        os.killpg(process.pid, signal.SIGTERM)
                        assert process.wait(5) != 0
                        print("Stopped active CLI", process.returncode)
                        return
            pytest.fail("No active turn was observed before cancellation.")
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
