"""Operator-approved Python and web test observations in disposable, offline local containers."""

import base64
import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from importlib.resources import files as resources
from pathlib import Path
from tempfile import TemporaryDirectory

from alveo.config.loader import _json_mapping
from alveo.storage import StorageLocation

from . import web_tools
from .code_contract import _scope, _screen
from .codex_client import _run

_IMAGE = (
    "ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:"
    "46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a"
)

# Only the summary reaches the host. Redirect at descriptor level before discovery,
# including output from imports and child processes. Code under test shares the Python
# interpreter with unittest, so this is review evidence, never authority to accept.
_DISCOVERY = """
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
"""
_RUNNER = (
    _DISCOVERY
    + """result = unittest.TestResult()
suite.run(result)
ok = (expected == result.testsRun > 0 and result.wasSuccessful()
      and not result.skipped and not result.expectedFailures)
status = 'passed' if ok else 'failed'
os.write(report, f'{status} {result.testsRun}\\n'.encode())
"""
)

_PROBE_RUNNER = (
    _DISCOVERY
    + """
class Observation(unittest.TestResult):
    assertions = 0

    def addFailure(self, test, err):
        self.assertions += isinstance(err[1], AssertionError)
        super().addFailure(test, err)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.assertions += isinstance(err[1], AssertionError)
        super().addSubTest(test, subtest, err)

result = Observation()
suite.run(result)
status = 'failed'
if (expected == result.testsRun > 0 and not result.errors and not result.skipped
        and not result.unexpectedSuccesses and not result.expectedFailures):
    if result.wasSuccessful():
        status = 'passed'
    elif result.assertions == len(result.failures) > 0:
        status = 'assertion'
os.write(report, f'{status} {result.testsRun}\\n'.encode())
"""
)

_CONFINEMENT = (
    "--interactive",
    "--pull=never",
    "--network=none",
    "--read-only",
    "--user=65534:65534",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--log-driver=none",
    "--cpus=1",
)

_COMMAND = (
    *_CONFINEMENT,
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
_PROBE_COMMAND = (*_COMMAND[:-1], _PROBE_RUNNER)


def probe_identity() -> str:
    digest = hashlib.sha256("\0".join(_PROBE_COMMAND).encode()).hexdigest()
    return f"unittest-probe {_IMAGE} command-sha256:{digest}"


def _web_command() -> tuple[str, ...]:
    package = resources("alveo.providers.runtimes")
    runner = package.joinpath("web_runner.cjs").read_text(encoding="utf-8")
    bootstrap = package.joinpath("web_bootstrap.cjs").read_text(encoding="utf-8")
    entry = (
        f"const packages = {json.dumps(web_tools.manifest(), sort_keys=True)};\n"
        f"const runner = {json.dumps(runner)};\n" + bootstrap
    )
    return (
        *_CONFINEMENT,
        "--memory=768m",
        "--memory-swap=768m",
        "--pids-limit=80",
        "--ulimit=core=0:0",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=160m,mode=1777",
        "--workdir=/tmp",
        "--entrypoint=/usr/local/bin/node",
        web_tools.IMAGE,
        "-e",
        entry,
    )


_BUILD_LIMIT = 12 * 1024 * 1024
_ASSET = re.compile(
    r"(?:[a-zA-Z0-9_@~-][a-zA-Z0-9_@.~-]*/)*[a-zA-Z0-9_@~-][a-zA-Z0-9_@.~-]*"
    r"\.(?:html|js|mjs|css|txt|json|svg|png|jpe?g|ico|webp|avif|woff2?|ttf|gif|xml|webmanifest)"
)


def _frontend_command(phase: str, *, capture: bool = False) -> tuple[str, ...]:
    browser = phase == "browser"
    stage = "browser" if browser else "build"
    package = resources("alveo.providers.runtimes")
    runner = package.joinpath(f"frontend_{stage}.cjs").read_text(encoding="utf-8")
    bootstrap = package.joinpath("frontend_bootstrap.cjs").read_text(encoding="utf-8")
    entry = (
        f"const packages = {json.dumps(web_tools.manifest(phase), sort_keys=True)};\n"
        f"const stage = {json.dumps(stage)};\n"
        f"const capture = {json.dumps(browser and capture)};\n"
        f"const runner = {json.dumps(runner)};\n" + bootstrap
    )
    # Only the native Next compiler needs executable mappings on its ephemeral filesystem.
    memory = "2560m" if phase == "next" else "1280m"
    temp = "768m" if phase == "next" else "384m"
    native = (
        "--tmpfs=/opt/alveo-native:rw,exec,nosuid,nodev,size=256m,mode=0700,uid=65534,gid=65534",
    )
    return (
        *_CONFINEMENT,
        f"--memory={memory}",
        f"--memory-swap={memory}",
        "--pids-limit=192",
        "--ulimit=core=0:0",
        "--shm-size=256m",
        f"--tmpfs=/tmp:rw,noexec,nosuid,nodev,size={temp},mode=1777",
        *(native if phase == "next" else ()),
        "--workdir=/tmp",
        "--entrypoint=/usr/bin/node" if browser else "--entrypoint=/usr/local/bin/node",
        web_tools.BROWSER if browser else web_tools.IMAGE,
        "-e",
        entry,
    )


_commands: ContextVar[dict[str, tuple[tuple[str, ...], str]] | None] = ContextVar(
    "testbox_commands", default=None
)
type WebPayloads = dict[tuple[tuple[str, bytes], ...], bytes]
_web_payloads: ContextVar[WebPayloads | None] = ContextVar("web_payloads", default=None)
_REUSE_LIMIT = 16 * 1024 * 1024


@contextmanager
def command_scope(payloads: WebPayloads | None = None) -> Iterator[None]:
    """Keep command digests request-local and prepared web tools session-local."""
    token = _commands.set({})
    tools = _web_payloads.set(payloads)
    try:
        yield
    finally:
        _web_payloads.reset(tools)
        _commands.reset(token)


def _encoded_tools(store: Path, expected: StorageLocation | None) -> bytes:
    """Revalidate before reusing one encoding keyed by the exact public tool bytes."""
    archives = web_tools.archives(store, expected)
    cache = _web_payloads.get()
    key = tuple(archives.items())
    if cache is not None and key in cache:
        return cache[key]
    if cache is not None:
        cache.clear()
    data = json.dumps({name: base64.b64encode(raw).decode("ascii") for name, raw in key}).encode()
    if cache is not None and sum(map(len, archives.values())) <= _REUSE_LIMIT:
        cache[key] = data
    return data


def profile_identity(profile: str) -> str:
    """Bind the engine, isolation options, tool pins and entry program."""
    if profile == "web":
        image, command = web_tools.IMAGE, _web_command()
    elif profile in web_tools.FRONTENDS:
        image = f"{web_tools.IMAGE} {web_tools.BROWSER}"
        command = (*_frontend_command(profile), *_frontend_command("browser"))
    elif profile == "unittest":
        image, command = _IMAGE, _COMMAND
    else:
        raise ValueError("Select the unittest, web, react or next profile.")
    commands = _commands.get()
    previous = commands.get(profile) if commands is not None else None
    if previous is not None and previous[0] == command:
        digest = previous[1]
    else:
        digest = hashlib.sha256("\0".join(command).encode()).hexdigest()
        if commands is not None:
            commands[profile] = command, digest
    return f"{profile} {image} command-sha256:{digest}"


def _docker() -> str:
    # Never resolve a project executable from PATH or use a configured remote context.
    for candidate in ("/usr/bin/docker", "/opt/homebrew/bin/docker", "/usr/local/bin/docker"):
        if os.access(candidate, os.X_OK):
            return str(Path(candidate).resolve(strict=True))
    raise ValueError


def _command(root: Path) -> tuple[str, ...]:
    return (_docker(), "--config", str(root), "--host", "unix:///var/run/docker.sock")


def preflight(
    profile: str, *, store: Path | None = None, expected: StorageLocation | None = None
) -> None:
    """A missing local engine or cached image should not consume a one-shot approval."""
    profile_identity(profile)
    if profile in web_tools.FRONTENDS:
        if not store or not web_tools._present() or not web_tools._present(web_tools.BROWSER):
            raise ValueError(f"Prepare offline tools with alveo team web --profile {profile}.")
        if profile == "next":
            web_tools.check_native()
        for stage in (profile, "browser"):
            web_tools.archives(store, expected, profile=stage)
        return
    if profile == "web":
        if not store or not web_tools._present():
            raise ValueError("Prepare offline tools with alveo team web first.")
        web_tools.archives(store, expected)
        return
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


def _container(
    root: Path,
    payload: bytes,
    current: Callable[[], None],
    entry: tuple[str, ...],
    timeout: int,
    *,
    build: bool = False,
) -> bytes:
    command = _command(root)

    def invoke(*args: str, data: bytes = b"", timeout: int = 10) -> bytes:
        code, out, diagnostics = _run(
            (*command, *args),
            root,
            {"HOME": str(root)},
            data,
            time.monotonic() + timeout,
            **({"stdout_limit": _BUILD_LIMIT} if build and data else {}),
        )
        # Docker can warn about unsupported resource limits and still exit successfully.
        if code or diagnostics:
            raise ValueError
        return out

    current()
    target = "alveo-test-" + uuid.uuid4().hex
    try:
        created = invoke("create", "--name", target, *entry)
        if not re.fullmatch(rb"[0-9a-f]{64}\n", created):
            raise ValueError
        target = created.decode().strip()
        current()
        out = invoke(
            "start",
            "--attach",
            "--interactive",
            target,
            data=payload,
            timeout=timeout,
        )
    finally:
        if invoke("rm", "--force", target) != (target + "\n").encode():
            raise ValueError
    current()
    return out


def _observe(
    root: Path, payload: bytes, current: Callable[[], None], profile: str = "unittest"
) -> dict[str, object]:
    web = profile == "web"
    out = _container(root, payload, current, _web_command() if web else _COMMAND, 60 if web else 30)
    return _summary(out)


def _summary(out: bytes) -> dict[str, object]:
    summary = re.fullmatch(rb"(passed|failed) (0|[1-9][0-9]{0,5})\n", out)
    if not summary or out == b"passed 0\n":
        raise ValueError
    return {"status": summary[1].decode(), "tests": int(summary[2])}


def _validate_assets(assets: dict[str, bytes]) -> None:
    if not assets.get("index.html") or len(assets) > 512:
        raise ValueError("Check the static export.")
    total = 0
    for name, data in assets.items():
        total += len(data)
        if len(name) > 512 or not _ASSET.fullmatch(name) or total > 8 * 1024 * 1024:
            raise ValueError("Check static file types, names and sizes.")


def _assets(output: bytes) -> dict[str, bytes]:
    if len(output) > _BUILD_LIMIT:
        raise ValueError
    data = json.loads(output.decode(), object_pairs_hook=_json_mapping)
    if (
        not isinstance(data, dict)
        or len(data) > 512
        or not all(isinstance(v, str) for v in data.values())
    ):
        raise ValueError("Expected bounded static output.")
    assets = {name: base64.b64decode(value, validate=True) for name, value in data.items()}
    _validate_assets(assets)
    return assets


def _phase(
    phase: str,
    body: dict[str, object],
    store: Path,
    current: Callable[[], None],
    expected: StorageLocation | None,
) -> bytes:
    capture = phase == "browser" and body.get("capture") is True
    entry = _frontend_command(phase, capture=capture)
    archives = web_tools.archives(store, expected, profile=phase)
    payload = bytearray()
    for package in web_tools.packages(phase):
        raw = archives[package.name]
        payload.extend(len(raw).to_bytes(4, "big"))
        payload.extend(raw)
    if len(payload) > 128 * 1024 * 1024:
        raise ValueError
    payload.extend(json.dumps(body).encode())
    with TemporaryDirectory(dir="/tmp") as directory:
        return _container(
            Path(directory),
            bytes(payload),
            current,
            entry,
            135,
            build=phase != "browser" or capture,
        )


def run_browser(
    assets: dict[str, bytes],
    scenarios: dict[str, list[dict[str, str]]],
    *,
    store: Path,
    current: Callable[[], None],
    expected: StorageLocation | None = None,
    save: Callable[[bytes], None] | None = None,
) -> dict[str, object]:
    from .scenarios import parse

    _validate_assets(assets)
    if (
        parse(
            {
                name: json.dumps(steps, ensure_ascii=False, separators=(",", ":"))
                for name, steps in scenarios.items()
            }
        )
        != scenarios
    ):
        raise ValueError
    encoded = {name: base64.b64encode(raw).decode() for name, raw in assets.items()}
    body: dict[str, object] = {"assets": encoded, "scenarios": scenarios}
    if save is not None:
        if len(scenarios) != 1:
            raise ValueError("Select exactly one scenario for private screenshots.")
        body["capture"] = True
    out = _phase("browser", body, store, current, expected)
    header, separator, frames = out.partition(b"\n")
    result = _summary(header + separator)
    if result["tests"] != 4 * len(scenarios):
        raise ValueError("Incomplete browser results.")
    if save is not None and result["status"] == "passed":
        save(frames)
    elif frames:
        raise ValueError("Unexpected browser output.")
    return result


def _validate_files(files: dict[str, str], profile: str, current: Callable[[], None]) -> None:
    if not isinstance(files, dict) or not files or not callable(current):
        raise ValueError
    _scope(tuple(files), profile=profile)
    remaining = 48 * 1024
    for source in files.values():
        if not isinstance(source, str) or len(source) > remaining:
            raise ValueError
        remaining -= len(source.encode())
        if remaining < 0:
            raise ValueError
        _screen(source)


def run_probe(
    files: dict[str, str], *, current: Callable[[], None]
) -> tuple[dict[str, object], bool]:
    """Run a single mutant with the ordinary unittest confinement and no retry."""
    try:
        _validate_files(files, "unittest", current)
        payload = json.dumps(files, ensure_ascii=False).encode()
        with TemporaryDirectory(dir="/tmp") as directory:
            out = _container(Path(directory), payload, current, _PROBE_COMMAND, 30)
        if assertion := re.fullmatch(rb"assertion ([1-9][0-9]{0,5})\n", out):
            return {"status": "failed", "tests": int(assertion[1])}, True
        return _summary(out), False
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        pass
    raise ValueError("The offline unittest probe or cleanup could not be verified.")


def run_tests(
    files: dict[str, str],
    profile: str,
    *,
    current: Callable[[], None],
    store: Path | None = None,
    expected: StorageLocation | None = None,
) -> dict[str, object]:
    """The coordinator owns the approval, exact snapshot, live grant and one-shot claim."""
    profile_identity(profile)
    try:
        _validate_files(files, profile, current)
        if profile in web_tools.FRONTENDS:
            from .scenarios import parse

            if store is None:
                raise ValueError
            scenarios = parse(files)
            sources = {name: value for name, value in files.items() if name not in scenarios}
            output = _phase(
                profile, {"profile": profile, "files": sources}, store, current, expected
            )
            if output.strip() == b"failed":
                return {"status": "failed", "tests": 0}
            return run_browser(
                _assets(output), scenarios, store=store, current=current, expected=expected
            )
        if profile == "web":
            if store is None:
                raise ValueError
            tools = _encoded_tools(store, expected)
            payload = b"".join(
                (b'{"files": ', json.dumps(files).encode(), b', "archives": ', tools, b"}")
            )
        else:
            payload = json.dumps(files, ensure_ascii=False).encode()
        with TemporaryDirectory(dir="/tmp") as directory:
            return _observe(Path(directory), payload, current, profile)
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        pass
    raise ValueError(f"The offline {profile} run or cleanup could not be verified.")
