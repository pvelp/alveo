"""Operator-approved Python test observations in disposable, offline local containers."""

import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from .code_contract import _scope, _screen
from .codex_client import _run

_IMAGE = (
    "ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:"
    "46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a"
)

# Only the summary reaches the host. Redirect at descriptor level before discovery,
# including output from imports and child processes. Code under test shares the Python
# interpreter with unittest, so this is review evidence, never authority to accept.
_RUNNER = """
import json, os, sys, unittest
from pathlib import Path

report = os.dup(1)
with open(os.devnull, 'wb') as sink:
    os.dup2(sink.fileno(), 1)
    os.dup2(sink.fileno(), 2)
for name, source in json.load(sys.stdin).items():
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(source.encode())

sys.path[:0] = [os.getcwd(), str(Path('src').absolute())]
suite = unittest.TestLoader().discover('.')
if Path('tests').is_dir() and not Path('tests/__init__.py').exists():
    suite.addTests(unittest.TestLoader().discover('tests'))
expected = suite.countTestCases()
result = unittest.TestResult()
suite.run(result)
ok = (expected == result.testsRun > 0 and result.wasSuccessful()
      and not result.skipped and not result.expectedFailures)
status = 'passed' if ok else 'failed'
os.write(report, f'{status} {result.testsRun}\\n'.encode())
"""

_COMMAND = (
    "--interactive",
    "--pull=never",
    "--network=none",
    "--read-only",
    "--user=65534:65534",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--log-driver=none",
    "--cpus=1",
    "--memory=256m",
    "--memory-swap=256m",
    "--pids-limit=32",
    "--ulimit=core=0:0",
    "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",
    "--workdir=/tmp",
    "--entrypoint=/usr/local/bin/python",
    _IMAGE,
    "-I",
    "-S",
    "-B",
    "-c",
    _RUNNER,
)


def profile_identity(profile: str) -> str:
    """Pin every isolation option, the interpreter and the exact unittest program."""
    if profile != "unittest":
        raise ValueError("Select the unittest profile.")
    digest = hashlib.sha256("\0".join(_COMMAND).encode()).hexdigest()
    return f"unittest {_IMAGE} command-sha256:{digest}"


def _docker() -> str:
    # Never resolve a project executable from PATH or use a configured remote context.
    for candidate in ("/usr/bin/docker", "/opt/homebrew/bin/docker", "/usr/local/bin/docker"):
        if os.access(candidate, os.X_OK):
            return str(Path(candidate).resolve(strict=True))
    raise ValueError


def _command(root: Path) -> tuple[str, ...]:
    return (_docker(), "--config", str(root), "--host", "unix:///var/run/docker.sock")


def preflight(profile: str) -> None:
    """A missing local engine or cached image should not consume a one-shot approval."""
    profile_identity(profile)
    try:
        with TemporaryDirectory(dir="/tmp") as directory:
            root = Path(directory)
            command = (*_command(root), "image", "inspect", "--format", "{{.Id}}", _IMAGE)
            code, out, err = _run(command, root, {"HOME": directory}, b"", time.monotonic() + 10)
            if code == 0 and not err and re.fullmatch(rb"sha256:[a-f0-9]{64}\n", out):
                return
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        pass
    raise ValueError("Check local Docker and the pinned image before approving tests.")


def _observe(root: Path, payload: bytes, current: Callable[[], None]) -> dict[str, object]:
    command = _command(root)

    def invoke(*args: str, data: bytes = b"", timeout: int = 10) -> bytes:
        code, out, diagnostics = _run(
            (*command, *args), root, {"HOME": str(root)}, data, time.monotonic() + timeout
        )
        # Docker can warn about unsupported resource limits and still exit successfully.
        if code or diagnostics:
            raise ValueError
        return out

    current()
    target = "alveo-test-" + uuid.uuid4().hex
    try:
        created = invoke("create", "--name", target, *_COMMAND)
        if not re.fullmatch(rb"[0-9a-f]{64}\n", created):
            raise ValueError
        target = created.decode().strip()
        current()
        out = invoke("start", "--attach", "--interactive", target, data=payload, timeout=30)
    finally:
        if invoke("rm", "--force", target) != (target + "\n").encode():
            raise ValueError
    current()
    summary = re.fullmatch(rb"(passed|failed) (0|[1-9][0-9]{0,5})\n", out)
    if not summary or out == b"passed 0\n":
        raise ValueError
    return {"status": summary[1].decode(), "tests": int(summary[2])}


def run_tests(
    files: dict[str, str], profile: str, *, current: Callable[[], None]
) -> dict[str, object]:
    """The coordinator owns the approval, exact snapshot, live grant and one-shot claim."""
    profile_identity(profile)
    try:
        if not isinstance(files, dict) or not files or not callable(current):
            raise ValueError
        _scope(tuple(files))
        remaining = 48 * 1024
        for source in files.values():
            if not isinstance(source, str) or len(source) > remaining:
                raise ValueError
            remaining -= len(source.encode())
            if remaining < 0:
                raise ValueError
            _screen(source)
        payload = json.dumps(files, ensure_ascii=False).encode()
        with TemporaryDirectory(dir="/tmp") as directory:
            return _observe(Path(directory), payload, current)
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        pass
    raise ValueError("The offline unittest run or cleanup could not be verified.")
