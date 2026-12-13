"""Trusted disposable child programs. No vendor executable, credentials or profile."""

import hashlib
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from alveo.domain.runtime import CapabilityUnavailable, ExecutableIdentity
from alveo.providers.runtimes.claude import parse_claude_stream

SESSION = "01234567-1234-1234-1234-123456789abc"
START = '{"type":"system","subtype":"init","session_id":"' + SESSION + '"}'
END = '{"type":"result","subtype":"success","is_error":false,"session_id":"' + SESSION + '"}'
GOOD = f"print({START!r}); print({END!r})"


def test_exit_probe_never_reaps_the_leader(monkeypatch):
    from alveo.providers.runtimes._exit import exit_probe

    if sys.platform == "darwin":
        monkeypatch.delattr(os, "waitid", raising=False)
    exited = exit_probe()
    assert exited is not None
    with subprocess.Popen(
        [sys.executable, "-I", "-S", "-c", "input(); raise SystemExit(17)"],
        stdin=subprocess.PIPE,
    ) as child:
        try:
            assert not exited(child.pid)
        finally:
            child.stdin.write(b"finish\n")
            child.stdin.close()
        deadline = time.monotonic() + 5
        while not exited(child.pid):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert exited(child.pid)
        assert child.wait(timeout=2) == 17
    with pytest.raises(ChildProcessError):
        exited(child.pid)


def program(code, data=b"", timeout=4):
    from alveo.providers.runtimes.process import ProcessPlan

    executable = Path(sys.executable).resolve()
    info = executable.stat()
    identity = ExecutableIdentity(
        str(executable), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    )
    return ProcessPlan(identity, ("-I", "-S", "-c", code), data, timeout)


def launch(root, plan, cancel=None, parser=parse_claude_stream):
    from alveo.providers.runtimes.process import _execute
    from alveo.security.broker import BrokerRoot

    return _execute(plan, BrokerRoot.capture(root.resolve()), parser, cancel)


def test_scoped_duplex_pipes_drop_diagnostics_and_never_leak_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("PRIVATE_TEST_SECRET", "UNPRINTABLE-MARKER")
    code = (
        "import os,sys; assert not os.getenv('PRIVATE_TEST_SECRET'); "
        "assert os.environ['HOME']=='/dev/null'; "
        "sys.stderr.write('UNPRINTABLE-MARKER'*2500); sys.stderr.flush(); "
        "assert sys.stdin.buffer.read()==b'x'*200000; open('seen','w').close(); "
        'print(\'{"type":"assistant","message":"UNPRINTABLE-MARKER"}\'); ' + GOOD
    )
    plan = program(code, b"x" * 200000)
    result = launch(tmp_path, plan)
    assert result.termination == "succeeded" and result.returncode == 0
    assert [e.kind for e in result.events] == ["progress", "started", "completed"]
    assert (tmp_path / "seen").is_file()
    assert "UNPRINTABLE-MARKER" not in repr((plan, result))


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        ("print('UNPRINTABLE-MARKER')", "invalid-stream"),
        ("import os; os.write(1,b'\\xf0')", "invalid-stream"),
        (f"print({START!r})", "invalid-stream"),
        (GOOD + "; raise SystemExit(4)", "nonzero-exit"),
        ("import sys; sys.stderr.write('z' * 70000); " + GOOD, "output-limit"),
        ("import sys; sys.stdout.write('x' * 1100000)", "output-limit"),
        ("import time; time.sleep(10)", "timeout"),
    ],
)
def test_bad_stream_or_exit_cannot_publish_events(tmp_path, code, reason):
    result = launch(tmp_path, program(code, timeout=0.25 if reason == "timeout" else 4))
    assert result.termination != "succeeded"
    assert result.reason == reason and not result.events
    assert "UNPRINTABLE-MARKER" not in repr(result)


def test_cancel_kills_parent_and_descendant_before_late_write(tmp_path):
    cancel = threading.Event()
    descendant = (
        "import time; open('ready','w').close(); time.sleep(0.65); open('late','w').close()"
    )
    script = (
        "import sys,subprocess,time; "
        f"subprocess.Popen([sys.executable,'-I','-S','-c',{descendant!r}]); "
        "time.sleep(10)"
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(launch, tmp_path, program(script), cancel)
        deadline = time.monotonic() + 3
        while not (tmp_path / "ready").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        cancel.set()
        result = running.result(timeout=3)
    assert (tmp_path / "ready").is_file()
    assert result.termination == "cancelled" and result.returncode < 0
    time.sleep(0.7)
    assert not (tmp_path / "late").exists()


def test_terminal_output_without_exit_cannot_win_cancellation(tmp_path):
    cancel = threading.Event()

    def observe(chunks):
        parsed = parse_claude_stream(chunks)
        cancel.set()
        return parsed

    script = (
        "import os,sys,time; "
        + GOOD
        + "; sys.stdout.flush(); os.close(1); os.close(2); time.sleep(8)"
    )
    assert launch(tmp_path, program(script), cancel, observe).termination == "cancelled"


def test_finished_process_cannot_be_cancelled_retroactively(tmp_path):
    cancel = threading.Event()
    result = launch(tmp_path, program(GOOD), cancel)
    cancel.set()
    assert result.termination == "succeeded"
    stopped = launch(tmp_path, program("open('ran','w').close()"), cancel)
    assert stopped.termination == "cancelled" and not (tmp_path / "ran").exists()


def test_schema_binding_and_argv_are_immutable(tmp_path):
    plan = program(GOOD)
    schema = tmp_path / "answer.json"
    schema.write_bytes(b"{}")
    digest = hashlib.sha256(b"{}").hexdigest()
    for args in (
        ["mutable"],
        ("--flag", ""),
        ("--cd", ".."),
        ("--cd=/"),
        ("a\x00b",),
        ("--output-schema", "../answer.json"),
        ("--output-schema", "answer.json"),
        ("--output-schema=/tmp/ignored",),
        ("z" * 70000,),
    ):
        with pytest.raises(CapabilityUnavailable):
            replace(plan, args=args)
    for timeout in (float("nan"), float("inf"), 0, -1, True):
        with pytest.raises(CapabilityUnavailable):
            replace(plan, timeout_seconds=timeout)
    claude = replace(plan, args=("--tools", "", "--json-schema", '{"type":"object"}'))
    assert claude.flags == {"--tools", "--json-schema"}
    valid = replace(
        plan, args=("--cd", ".", "--output-schema", "answer.json"), schema_sha256=digest
    )
    schema.write_text("changed")
    with pytest.raises(CapabilityUnavailable):
        launch(tmp_path, valid)
    changed = replace(plan, executable=replace(plan.executable, inode=1))
    with pytest.raises(CapabilityUnavailable):
        launch(tmp_path, changed)
