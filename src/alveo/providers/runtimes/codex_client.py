"""One operator-approved Codex CLI transfer. Never admits a managed worker."""

import hashlib
import os
import platform
import selectors
import signal
import stat
import subprocess
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from alveo.domain.runtime import CapabilityUnavailable, ExecutableIdentity
from alveo.security.secrets import validate_task_text

from ._exit import exit_probe
from ._proposal import CODE_LIMIT
from .codex import CodexAdapter
from .headless import RESULT_SCHEMA

_SHA256 = "6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8"
_VERSION = "0.175.0"
_SANDBOX = "/usr/bin/sandbox-exec"
_TMP = "/private/tmp"
_DISABLED = (
    "shell_tool",
    "unified_exec",
    "plugins",
    "shell_snapshot",
    "apps",
    "hooks",
    "multi_agent",
    "code_mode_host",
)


def _file(path: Path, limit: int) -> os.stat_result:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError
    for parent in path.parents:
        info = parent.lstat()
        if info.st_uid not in (0, os.getuid()) or (
            info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX
        ):
            raise ValueError
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_mode & 0o6022
        or info.st_uid not in (0, os.getuid())
        or not 0 < info.st_size <= limit
    ):
        raise ValueError
    return info


def _binary(path: Path) -> ExecutableIdentity:
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise ValueError
    info = _file(path, 320 * 1024 * 1024)
    if not os.access(path, os.X_OK):
        raise ValueError
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != _SHA256:
            raise ValueError
    observed = path.lstat()
    if not os.path.samestat(info, observed) or observed.st_ctime_ns != info.st_ctime_ns:
        raise ValueError
    return ExecutableIdentity(
        str(path), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    )


def _environment(home: Path, work: Path) -> dict[str, str]:
    return {
        "HOME": str(home),
        "CODEX_HOME": str(home / ".codex"),
        "LANG": "en_US.UTF-8",
        "PATH": "/usr/bin:/bin",
        "TMPDIR": str(work),
    }


def _run(
    argv: tuple[str, ...],
    cwd: Path,
    env: dict[str, str],
    data: bytes,
    deadline: float,
    *,
    stdout_limit: int = 1024 * 1024,
) -> tuple[int, bytes, bytes]:
    """Keep stderr only in memory to distinguish OS denial from a broken command."""
    exited = exit_probe()
    if exited is None or time.monotonic() >= deadline:
        raise ValueError
    child = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
        bufsize=0,
    )
    assert child.stdin and child.stdout and child.stderr
    out, err = bytearray(), bytearray()
    try:
        pending = memoryview(data)
        with selectors.DefaultSelector() as selector:
            for pipe in (child.stdin, child.stdout, child.stderr):
                os.set_blocking(pipe.fileno(), False)
                if pipe is child.stdin and not pending:
                    pipe.close()
                    continue
                mode = selectors.EVENT_WRITE if pipe is child.stdin else selectors.EVENT_READ
                selector.register(pipe, mode)
            while selector.get_map():
                if time.monotonic() >= deadline:
                    raise ValueError
                for key, mode in selector.select(0.05):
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
                    elif key.fileobj is child.stdout:
                        out.extend(chunk)
                    else:
                        err.extend(chunk)
                    if len(out) > stdout_limit or len(err) > 65536:
                        raise ValueError
        # Retain the leader's PID until group cleanup, even after EOF on both pipes.
        while not exited(child.pid):
            if time.monotonic() >= deadline:
                raise ValueError
            time.sleep(0.01)
    finally:
        try:
            denied = False
            try:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
            except PermissionError:
                denied = True  # Darwin can report EPERM for an exited leader.
            finally:
                code = child.wait(timeout=2)
            if denied:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, 0)
                    raise ValueError
        finally:
            child.stdin.close()
            child.stdout.close()
            child.stderr.close()
    return code, bytes(out), bytes(err)


def _version(command: tuple[str, ...], cwd: Path, env: dict[str, str], deadline: float) -> None:
    code, out, _ = _run((*command, "--version"), cwd, env, b"", deadline)
    if code or out.strip() != f"codex-cli {_VERSION}".encode():
        raise ValueError


def probe(binary: Path) -> dict[str, object]:
    """Inspect only the pinned executable in a fresh, credential-free directory."""
    try:
        executable = _binary(binary)
        with TemporaryDirectory(dir=_TMP) as directory:
            root = Path(directory)
            (root / ".codex").mkdir(mode=0o700)
            _version((executable.path,), root, _environment(root, root), time.monotonic() + 10)
        return {
            "client": "codex",
            "version": _VERSION,
            "binary_sha256": _SHA256,
            "authenticated": False,
            "task_sent": False,
        }
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        pass
    raise CapabilityUnavailable("Select the pinned Codex 0.175.0 macOS ARM64 executable.")


def _profile(home: Path) -> str:
    """Bind the disposable login by filesystem identity without opening account data."""
    profile = home / ".codex"
    auth = profile / "auth.json"
    if (
        home == Path.home().resolve()
        or profile == Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser().resolve()
    ):
        raise ValueError
    stamps = []
    for folder, only in ((home, profile), (profile, auth)):
        info = folder.lstat()
        if (
            folder.resolve(strict=True) != folder
            or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700
            or list(folder.iterdir()) != [only]
        ):
            raise ValueError
        stamps.append((info.st_dev, info.st_ino, info.st_ctime_ns))
    info = _file(auth, 1024 * 1024)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1:
        raise ValueError
    stamps.append((info.st_dev, info.st_ino, info.st_ctime_ns))
    return hashlib.sha256(repr((home, stamps, info.st_mtime_ns, info.st_size)).encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class CodexClient:
    binary: Path
    home: Path
    boundary: Path

    def _inspect(self) -> tuple[dict[str, str], ExecutableIdentity, bytes]:
        if not os.access(_SANDBOX, os.X_OK) or self.boundary.is_relative_to(self.home):
            raise ValueError
        executable = _binary(self.binary)
        worker = _profile(self.home)
        _file(self.boundary, 65536)
        with self.boundary.open("rb") as stream:
            policy = stream.read(65537)
        if len(policy) > 65536 or "\x00" in policy.decode() or not policy.strip():
            raise ValueError
        return (
            {
                "client": "codex",
                "version": _VERSION,
                "binary_sha256": _SHA256,
                "boundary_sha256": hashlib.sha256(policy).hexdigest(),
                "worker_sha256": hashlib.sha256(repr((executable, worker)).encode()).hexdigest(),
            },
            executable,
            policy,
        )

    def identity(self) -> dict[str, str]:
        try:
            return self._inspect()[0]
        except (OSError, RuntimeError, ValueError):
            pass
        raise CapabilityUnavailable("Check the pinned Codex binary, private home and boundary.")

    def send(
        self, prompt: bytes, expected: dict[str, str], *, current: Callable[[], None]
    ) -> dict[str, str]:
        """Caller owns policy, exact disclosure approval, durable claim and review storage."""
        return self._send(prompt, expected, current, code_reply=False)

    def send_code(
        self, prompt: bytes, expected: dict[str, str], *, current: Callable[[], None]
    ) -> dict[str, str]:
        """Send approved, screened code and receive an untrusted JSON object in summary."""
        return self._send(prompt, expected, current, code_reply=True)

    def _send(
        self,
        prompt: bytes,
        expected: dict[str, str],
        current: Callable[[], None],
        *,
        code_reply: bool,
    ) -> dict[str, str]:
        try:
            limit = CODE_LIMIT if code_reply else 1024 * 1024
            if not callable(current) or not isinstance(prompt, bytes) or len(prompt) > limit:
                raise ValueError
            if code_reply:
                if not prompt.decode().strip() or b"\x00" in prompt:
                    raise ValueError
            else:
                validate_task_text(prompt.decode())
            pins, executable, policy = self._inspect()
            if expected != pins:
                raise ValueError
            with TemporaryDirectory(dir=_TMP) as directory:
                return self._transfer(
                    Path(directory),
                    executable,
                    policy,
                    prompt,
                    pins,
                    current,
                    code_reply=code_reply,
                )
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            pass
        raise CapabilityUnavailable("Codex delivery could not be verified. Do not retry.")

    def _transfer(
        self,
        root: Path,
        executable: ExecutableIdentity,
        policy: bytes,
        prompt: bytes,
        pins: dict[str, str],
        current: Callable[[], None],
        *,
        code_reply: bool,
    ) -> dict[str, str]:
        deadline = time.monotonic() + 75
        work, scratch = root / "work", root / "probe"
        work.mkdir(mode=0o700)
        scratch.mkdir(mode=0o700)
        (scratch / ".codex").mkdir(mode=0o700)
        env = _environment(scratch, work)
        marker, snapshot = root / "private-sibling", root / "boundary.sb"
        snapshot.write_bytes(policy)
        schema = work / "alveo-result.schema.json"
        schema.write_text(RESULT_SCHEMA)
        marker.write_text(RESULT_SCHEMA)
        prefix = (_SANDBOX, "-D", f"DENIED={marker}", "-f", str(snapshot))
        code, data, _ = _run((*prefix, "/bin/cat", str(schema)), work, env, b"", deadline)
        if code or data != RESULT_SCHEMA.encode():
            raise ValueError
        code, data, error = _run((*prefix, "/bin/cat", str(marker)), work, env, b"", deadline)
        if code != 1 or data or b"not permitted" not in error.lower() or bytes(marker) not in error:
            raise ValueError
        command: tuple[str, ...] = (*prefix, executable.path)
        _version(command, work, env, deadline)
        plan = CodexAdapter.plan(executable, prompt, None)
        args = list(plan.args)
        args[args.index("exec") + 1 : args.index("exec") + 1] = ["--ephemeral", "--ignore-rules"]
        command += (
            "-c",
            "project_doc_max_bytes=0",
            "-c",
            'web_search="disabled"',
            "-c",
            'model_reasoning_effort="low"',
            *(arg for tool in _DISABLED for arg in ("--disable", tool)),
        )
        # Require the CLI itself to fail at schema access before receiving any task or login.
        denied = args.copy()
        denied[denied.index("--output-schema") + 1] = str(marker)
        code, data, error = _run((*command, *denied), work, env, b"Test", deadline)
        diagnostic = f"Failed to read output schema file {marker}: Operation not permitted"
        if code != 1 or data or diagnostic.encode() not in error:
            raise ValueError
        if (
            snapshot.read_bytes() != policy
            or schema.read_bytes() != RESULT_SCHEMA.encode()
            or self.identity() != pins
        ):
            raise ValueError
        current()
        code, data, _ = _run(
            (*command, *args), work, _environment(self.home, work), plan.stdin, deadline
        )
        if code:
            raise ValueError
        decoder = CodexAdapter.decoder(code_reply=code_reply)
        events = decoder([data]).events
        answer = decoder.proposal
        if answer is None or events[-1].kind != "completed":
            raise ValueError
        result: dict[str, str] = {"status": answer.status}
        if not code_reply or answer.status == "proposed":
            result["answer"] = answer.summary
        usage = events[-1].usage
        if usage:
            for name in ("input_tokens", "output_tokens"):
                if (count := getattr(usage, name)) is not None:
                    result[name] = str(count)
        return result
