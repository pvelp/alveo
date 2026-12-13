"""Bounded POSIX process transport for an already isolated and approved worker."""

import hashlib
import math
import os
import re
import selectors
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Generator, Iterable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Literal

from alveo.domain.runtime import CapabilityUnavailable, ExecutableIdentity, RuntimeEvent
from alveo.providers.runtimes._wire import ParsedStream
from alveo.security.broker import BrokerRoot, ProcessBroker, relative_file
from alveo.security.isolation import _same_local_executable

type Parser = Callable[[Iterable[bytes]], ParsedStream]


@dataclass(frozen=True, slots=True)
class ProcessPlan:
    """Trusted adapter input. The broker binds every argument and byte to the preview."""

    executable: ExecutableIdentity = field(repr=False)
    args: tuple[str, ...] = field(repr=False)
    stdin: bytes = field(repr=False)
    timeout_seconds: float = 30
    schema_sha256: str | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.executable, ExecutableIdentity)
            or not isinstance(self.args, tuple)
            or len(self.args) > 128
            or any(
                not isinstance(arg, str)
                or not arg.isprintable()
                or (not arg and (not i or self.args[i - 1] != "--tools"))
                for i, arg in enumerate(self.args)
            )
            or sum(len(a.encode()) + 1 for a in self.args) > 65536
            or not isinstance(self.stdin, bytes)
            or len(self.stdin) > 1024 * 1024
            or type(self.timeout_seconds) not in (int, float)
            or not 0 < self.timeout_seconds <= 600
            or not math.isfinite(self.timeout_seconds)
        ):
            raise CapabilityUnavailable("Invalid process arguments or bounds.")
        for flag in ("--cd", "--output-schema"):
            if self.args.count(flag) > 1 or any(a.startswith(flag + "=") for a in self.args):
                raise CapabilityUnavailable("Select a single scoped working directory or schema.")
        if "--cd" in self.args and self._value("--cd") != ".":
            raise CapabilityUnavailable("The working directory is selected by the broker.")
        if "--output-schema" in self.args:
            relative_file(self._value("--output-schema"))
            if not isinstance(self.schema_sha256, str) or not re.fullmatch(
                "[a-f0-9]{64}", self.schema_sha256
            ):
                raise CapabilityUnavailable("Pin the selected schema contents.")
        elif self.schema_sha256 is not None:
            raise CapabilityUnavailable("No schema file was selected.")

    def _value(self, flag: str) -> str:
        i = self.args.index(flag) + 1
        if i >= len(self.args):
            raise CapabilityUnavailable("Missing scoped argument.")
        return self.args[i]

    @property
    def flags(self) -> frozenset[str]:
        return frozenset(a.partition("=")[0] for a in self.args if a.startswith("-") and a != "-")

    def check(self, root: BrokerRoot) -> None:
        root.check()
        if not _same_local_executable(self.executable):
            raise CapabilityUnavailable("Executable identity changed.")
        if self.schema_sha256:
            data = root._read(self._value("--output-schema"))
            if hashlib.sha256(data).hexdigest() != self.schema_sha256:
                raise CapabilityUnavailable("Schema content changed.")


@dataclass(frozen=True, slots=True)
class ProcessResult:
    termination: Literal["succeeded", "failed", "cancelled", "unknown"]
    returncode: int | None
    reason: str
    events: tuple[RuntimeEvent, ...] = ()


class _Stop(Exception):
    pass


def _check(deadline: float, cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise _Stop("cancelled")
    if time.monotonic() >= deadline:
        raise _Stop("timeout")


def _stream(
    child: subprocess.Popen[bytes],
    data: bytes,
    deadline: float,
    cancel: threading.Event | None,
) -> Generator[bytes]:
    """Pump all three pipes concurrently, never retaining stderr or blocking on stdin."""
    assert child.stdin and child.stdout and child.stderr
    pending = memoryview(data)
    with selectors.DefaultSelector() as selector:
        for pipe in (child.stdin, child.stdout, child.stderr):
            os.set_blocking(pipe.fileno(), False)
            if pipe is child.stdin and not pending:
                pipe.close()
                continue
            mode = selectors.EVENT_WRITE if pipe is child.stdin else selectors.EVENT_READ
            selector.register(pipe, mode)
        stderr_bytes = stdout_bytes = line = 0
        while selector.get_map():
            _check(deadline, cancel)
            for key, mode in selector.select(0.025):
                try:
                    if mode == selectors.EVENT_WRITE:
                        pending = pending[os.write(key.fd, pending[:16384]) :]
                        if not pending:
                            selector.unregister(key.fd)
                            child.stdin.close()
                        continue
                    chunk = os.read(key.fd, 16384)
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(key.fd)
                elif key.fileobj is child.stderr:
                    stderr_bytes += len(chunk)
                    if stderr_bytes > 65536:
                        raise _Stop("output-limit")
                else:
                    stdout_bytes += len(chunk)
                    prefix, sep, _ = chunk.partition(b"\n")
                    line += len(prefix)
                    if stdout_bytes > 1024 * 1024 or line > 65536:
                        raise _Stop("output-limit")
                    if sep:
                        line = len(chunk.rpartition(b"\n")[2])
                    yield chunk


def _execute(
    plan: ProcessPlan,
    root: BrokerRoot,
    parse: Parser,
    cancel: threading.Event | None,
    home: BrokerRoot | None = None,
    *,
    max_duration: float = 600,
) -> ProcessResult:
    """Private transport. The host must enforce immutable paths and escaped descendants."""
    plan.check(root)
    if home is not None:
        home.check()
    if cancel is not None and cancel.is_set():
        return ProcessResult("cancelled", None, "cancelled")
    waitid = getattr(os, "waitid", None)
    if waitid is None:
        raise CapabilityUnavailable("This platform cannot verify process termination.")
    deadline = time.monotonic() + min(max_duration, plan.timeout_seconds)
    try:
        child = subprocess.Popen(
            (plan.executable.path, *plan.args),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=root.path,
            env={"HOME": str(home.path) if home else "/dev/null", "LANG": "C"},
            shell=False,
            close_fds=True,
            start_new_session=True,
            bufsize=0,
        )
    except (OSError, ValueError):
        return ProcessResult("unknown", None, "start-failed")
    failure = None
    events: tuple[RuntimeEvent, ...] = ()
    try:
        stream = _stream(child, plan.stdin, deadline, cancel)
        try:
            events = parse(stream).events
            if next(stream, None) is not None or not events or events[-1].kind != "completed":
                raise _Stop("invalid-stream")
        finally:
            stream.close()
        # Keep the leader unreaped until group cleanup so its ID cannot be reused.
        while waitid(os.P_PID, child.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
            _check(deadline, cancel)
            time.sleep(0.01)
        plan.check(root)
        if home is not None:
            home.check()
    except _Stop as exc:
        failure = str(exc)
    except Exception:
        failure = "invalid-stream"
    finally:
        try:
            denied = False
            try:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
            except PermissionError:
                # Darwin can report EPERM for a group containing only an exited leader.
                denied = True
            finally:
                child.wait(timeout=2)
            if denied:
                try:
                    os.killpg(child.pid, 0)
                except ProcessLookupError:
                    pass
                else:
                    failure = "cleanup-unknown"
        except (OSError, subprocess.TimeoutExpired):
            failure = "cleanup-unknown"
        finally:
            for pipe in (child.stdin, child.stdout, child.stderr):
                if pipe is not None:
                    pipe.close()
    if failure == "cleanup-unknown":
        return ProcessResult("unknown", child.returncode, failure)
    if failure:
        return ProcessResult(
            "cancelled" if failure == "cancelled" else "failed", child.returncode, failure
        )
    if child.returncode != 0:
        return ProcessResult("failed", child.returncode, "nonzero-exit")
    return ProcessResult("succeeded", child.returncode, "completed", events)


def run_process(
    plan: ProcessPlan,
    *,
    broker: ProcessBroker,
    parse: Parser,
    cancel: threading.Event | None = None,
) -> ProcessResult:
    """Dispatch a single reviewed process through its coordinator-owned broker."""
    if not isinstance(broker, ProcessBroker) or not callable(parse):
        raise CapabilityUnavailable("A broker and trusted stream parser are required.")
    return broker.dispatch(plan, parse, cancel)
