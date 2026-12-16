"""One owner-selected offline check. Its aggregate is review evidence only."""

import hashlib
import io
import re
import subprocess
import tarfile
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from . import testbox
from .code_contract import _scope, _screen
from .codex_client import _run

_IMAGE = re.compile(
    r"[a-z0-9][a-z0-9._-]*(?::[0-9]+)?(?:/[a-z0-9][a-z0-9._-]*)*"
    r"(?::[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127})?@sha256:[a-f0-9]{64}"
)
_BOOTSTRAP = r"""
umask 077
manifest=$1
shift
verify() {
    printf '%s' "$manifest" | while read -r digest file; do
        [ -f "$file" ] || exit 1
        while :; do
            [ ! -L "$file" ] || exit 1
            case "$file" in
                */*) file=${file%/*} ;;
                *) break ;;
            esac
        done
    done || return 1
    printf '%s' "$manifest" | /usr/bin/sha256sum --strict --status -c -
}
/bin/tar -xf - && verify || exit 125
"$@" </dev/null
status=$?
verify || exit 125
printf '\nalveo-project-exit %s\n' "$status"
"""
_ENTRY = (
    *testbox._CONFINEMENT,
    "--memory=512m",
    "--memory-swap=512m",
    "--pids-limit=64",
    "--ulimit=core=0:0",
    "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
    "--workdir=/tmp",
    "--no-healthcheck",
    "--entrypoint=/bin/sh",
)


def identity() -> str:
    """Bind the runner implementation and confinement defaults."""
    payload = Path(__file__).read_bytes().replace(b"\r\n", b"\n") + "\0".join(_ENTRY).encode()
    return "project command-sha256:" + hashlib.sha256(payload).hexdigest()


def _pin(image: str) -> None:
    if not isinstance(image, str) or len(image) > 320 or not _IMAGE.fullmatch(image):
        raise ValueError("Select a local image pinned by SHA-256.")
    _screen(image.partition("@")[0])


def validate(image: str, argv: tuple[str, ...]) -> None:
    _pin(image)
    if not isinstance(argv, tuple) or not 1 <= len(argv) <= 32:
        raise ValueError("Select a fixed executable and arguments.")
    for arg in argv:
        if not isinstance(arg, str) or not re.fullmatch(r"[a-zA-Z0-9_./:=,+@-]{1,256}", arg):
            raise ValueError("Check project test arguments.")
        _screen(arg)
    if not re.fullmatch(
        r"/(?:(?:usr/(?:local/)?)?bin|opt(?:/[a-zA-Z0-9_-]+)+)/[a-zA-Z0-9_.+-]+", argv[0]
    ) or argv[0].split("/")[-1] in {
        ".",
        "..",
        "sh",
        "bash",
        "zsh",
        "dash",
        "ash",
        "env",
        "busybox",
    }:
        raise ValueError("Select an absolute test executable inside the image.")


def preflight(image: str) -> None:
    """Check only the local Docker engine. Reject implicit writable mounts."""
    _pin(image)
    try:
        with TemporaryDirectory(dir="/tmp") as directory:
            root = Path(directory)
            command = (
                *testbox._command(root),
                "image",
                "inspect",
                "--format",
                "{{.Id}} {{json .Config.Volumes}}",
                image,
            )
            code, out, err = _run(command, root, {"HOME": directory}, b"", time.monotonic() + 10)
            if code == 0 and not err and re.fullmatch(rb"sha256:[a-f0-9]{64} (?:null|\{\})\n", out):
                return
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        pass
    raise ValueError("Check the pinned local image and ensure it declares no volumes.")


def _archive(files: dict[str, str]) -> tuple[bytes, str]:
    if not isinstance(files, dict) or not files:
        raise ValueError
    _scope(tuple(files), profile="project")
    stream = io.BytesIO()
    lines = []
    remaining = 48 * 1024
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, source in sorted(files.items()):
            if not isinstance(source, str) or len(source) > remaining:
                raise ValueError
            data = source.encode()
            remaining -= len(data)
            if remaining < 0:
                raise ValueError
            _screen(source)
            lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o400
            archive.addfile(info, io.BytesIO(data))
    return stream.getvalue(), "".join(lines)


def _counts(suite: ET.Element, depth: int = 0) -> dict[str, int]:
    if depth > 12 or suite.tag not in {"testsuites", "testsuite"}:
        raise ValueError
    counts = dict(tests=0, skipped=0, failures=0, errors=0, disabled=0)
    metadata = {"name", "id", "package", "timestamp", "time", "hostname", "assertions", "file"}
    if (suite.text or "").strip() or set(suite.attrib) - counts.keys() - metadata:
        raise ValueError
    for child in suite:
        if (child.text or "").strip() or (child.tail or "").strip():
            raise ValueError
        if child.tag != "testcase":
            nested = _counts(child, depth + 1)
            for key, n in nested.items():
                counts[key] += n
            continue
        name = child.get("name", "").strip()
        if (
            not name
            or len(child) > 1
            or child.get("status", "run") not in {"run", "passed", "success"}
            or child.get("result", "completed") not in {"completed", "passed", "success"}
            or set(child.attrib)
            - {
                "name",
                "time",
                "classname",
                "file",
                "line",
                "status",
                "result",
                "failure",
                "assertions",
            }
            or ("failure" in child.attrib and (not len(child) or child[0].tag != "failure"))
            # A JS file with no tests can appear as a single synthetic Node testcase.
            or (child.get("classname") == "test" and child.get("file", "").endswith("/" + name))
        ):
            raise ValueError
        counts["tests"] += 1
        for outcome in child:
            field = {"skipped": "skipped", "failure": "failures", "error": "errors"}.get(
                outcome.tag
            )
            if field is None or len(outcome) or (outcome.tail or "").strip():
                raise ValueError
            counts[field] += 1
    if not counts["tests"] or any(suite.get(k, str(v)) != str(v) for k, v in counts.items()):
        raise ValueError
    return counts


def _summary(xml: bytes, code: int) -> dict[str, object]:
    if len(xml) > 256 * 1024 or code not in {0, 1}:
        raise ValueError
    # Decode strictly before rejecting declarations, including alternate encodings.
    text = xml.decode("utf-8")
    if "\x00" in text or "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError
    try:
        counts = _counts(ET.fromstring(text))
    except ET.ParseError:
        raise ValueError from None
    failed = bool(counts["failures"] or counts["errors"] or counts["skipped"])
    if code and not failed:
        raise ValueError
    return {"status": "failed" if failed else "passed", "tests": counts["tests"]}


def run(
    image: str, argv: tuple[str, ...], files: dict[str, str], *, current: Callable[[], None]
) -> dict[str, object]:
    """The owner binds these arguments separately. Never interpolate them into the script."""
    try:
        validate(image, argv)
        payload, manifest = _archive(files)
        current()
        preflight(image)
        entry = (*_ENTRY, image, "-c", _BOOTSTRAP, "alveo-check", manifest, *argv)
        with TemporaryDirectory(dir="/tmp") as directory:
            result = testbox._container(Path(directory), payload, current, entry, 60)
        xml, _, code = result.rpartition(b"\nalveo-project-exit ")
        if code not in {b"0\n", b"1\n"}:
            raise ValueError
        return _summary(xml, int(code))
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        pass
    raise ValueError("The offline project check or its report could not be verified.")
