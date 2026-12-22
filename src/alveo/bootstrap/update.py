"""One reviewed local wheel, installed offline into a fresh dedicated uv slot."""

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from alveo.bootstrap.lifecycle import manage_package
from alveo.storage.backup import _open

_WHEEL = re.compile(r"alveo_cli-([0-9][0-9a-z.]{0,63})-py3-none-any\.whl")
_LIMIT = 128 * 1024 * 1024


def _directory(path: Path, *, system: bool = False) -> tuple[int, int]:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise ValueError("Use absolute physical paths for local updates.")
    info = path.lstat()
    owners = {0, os.geteuid()} if system else {os.geteuid()}
    if not stat.S_ISDIR(info.st_mode) or info.st_uid not in owners or info.st_mode & 0o022:
        raise ValueError("Use an owner-controlled directory for local updates.")
    return info.st_dev, info.st_ino


def _file(path: Path, *, executable: bool = False) -> bytes:
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Use an absolute physical file path.")
    with _open(path) as fd:
        info = os.fstat(fd)
        if (
            info.st_uid not in ({0, os.geteuid()} if executable else {os.geteuid()})
            or info.st_mode & 0o022
            or not 0 < info.st_size <= _LIMIT
            or (executable and not os.access(path, os.X_OK))
        ):
            raise ValueError("Untrusted update input or unsupported file size.")
        with os.fdopen(fd, "rb", closefd=False) as source:
            data = source.read(_LIMIT + 1)
        if len(data) != info.st_size:
            raise ValueError("Update input changed during inspection.")
        return data


def _binary(path: Path) -> dict[str, str]:
    _directory(path.parent, system=True)
    return {"path": str(path), "sha256": hashlib.sha256(_file(path, executable=True)).hexdigest()}


def _cache(path: Path) -> tuple[int, int]:
    identity = _directory(path)
    if not _file(path / "CACHEDIR.TAG").startswith(b"Signature: 8a477f597d28d172789f06886806bc55"):
        raise ValueError("Supply a prepared offline uv cache.")
    return identity


def _dedicated(base: Path) -> None:
    allowed = {"bin": {"alveo"}, "tools": {"alveo-cli", ".gitignore", ".lock"}}
    for directory, names in allowed.items():
        with _open(base / directory, directory=True) as fd, os.scandir(fd) as entries:
            if any(entry.name not in names for entry in entries):
                raise ValueError("A local wheel update requires a dedicated uv installation.")


def _run(slot: Path, stage: str, *args: str | Path, cache: Path | None = None) -> bytes:
    env = {
        "HOME": str(slot),
        "TMPDIR": str(slot),
        "PATH": "",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "UV_OFFLINE": "1",
    }
    if cache is not None:
        env.update(
            UV_CACHE_DIR=str(cache),
            UV_TOOL_DIR=str(slot / "tools"),
            UV_TOOL_BIN_DIR=str(slot / "bin"),
        )
    try:
        return subprocess.run(
            args,
            cwd=slot,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
            timeout=120 if cache else 30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError(
            f"Offline {stage} failed. Preserve the slot and use a fresh path."
        ) from None


def _health(slot: Path, version: str) -> None:
    command = slot / "bin/alveo"
    if _run(slot, "version check", command, "--version").strip() != f"alveo {version}".encode():
        raise ValueError("Installed CLI version differs from the reviewed wheel.")
    try:
        report = json.loads(_run(slot, "doctor", command, "doctor", "--json"))
    except (ValueError, RecursionError):
        raise ValueError("Installed CLI doctor failed.") from None
    if (
        not isinstance(report, dict)
        or report.get("alveo") != version
        or report.get("service_required") is not False
    ):
        raise ValueError("Installed CLI doctor did not confirm the reviewed local version.")


def update_wheel(
    base: Path,
    slot: Path,
    wheel: Path,
    sha256: str,
    uv: Path,
    cache: Path,
    approval: str | None,
) -> dict[str, object]:
    """Bind the owner decision before writing, then pin the actual switch before health checks."""
    name = _WHEEL.fullmatch(wheel.name)
    if not name or not re.fullmatch("[0-9a-f]{64}", sha256):
        raise ValueError("Supply an ALVEO wheel and its reviewed lowercase SHA-256.")
    _directory(wheel.parent)
    data = _file(wheel)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError("The wheel differs from the reviewed SHA-256.")
    if uv.name != "uv":
        raise ValueError("Specify the absolute physical path of your trusted uv executable.")
    python = Path(sys.executable).resolve(strict=True)
    if (
        os.path.lexists(slot)
        or slot.is_relative_to(base)
        or base.is_relative_to(slot)
        or cache.is_relative_to(base)
        or base.is_relative_to(cache)
        or slot.is_relative_to(cache)
    ):
        raise ValueError("Choose a fresh destination outside the current installation and cache.")
    destination = _directory(slot.parent)
    cached = _cache(cache)
    # Only the existing package manager may decide whether this is an active uv installation.
    old = manage_package("uninstall", base, None, None, None)
    backups = old["backup"]
    if not isinstance(backups, list) or any(os.path.lexists(path) for path in backups):
        raise ValueError("Finish the previous installation recovery first.")
    _dedicated(base)
    current = {key: old[key] for key in ("installation", "launcher", "backup")}
    version = name.group(1)
    installer = _binary(uv)
    interpreter = _binary(python)
    body = {
        "schema_version": 1,
        "operation": "update",
        **current,
        "wheel": {"path": str(wheel), "sha256": sha256, "version": version},
        "uv": installer,
        "python": interpreter,
        "offline_cache": {"path": str(cache), "identity": cached},
        "destination": {"path": str(slot), "parent_identity": destination},
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    report: dict[str, object] = {**body, "digest": digest}
    if approval is None:
        return report
    if approval != digest:
        raise ValueError("Approval does not match the reviewed local update.")
    _stage(
        slot, destination, wheel, data, sha256, uv, installer, python, interpreter, cache, cached
    )
    switch = manage_package("upgrade", base, slot, None, None)
    if any(switch[key] != value for key, value in current.items()):
        raise ValueError("Active installation changed during staging.")
    _dedicated(slot)
    _health(slot, version)
    _dedicated(base)
    forward = str(switch["digest"])
    try:
        result = manage_package("upgrade", base, slot, None, forward)
    except ValueError:
        raise ValueError(
            "Activation unconfirmed. Keep both slots and preview recovery from a separate CLI: "
            + json.dumps(
                ["alveo", "update", str(slot), "--installation", str(base), "--rollback", forward]
            )
        ) from None
    return {**report, "changed": result["changed"], "switch": result}


def _stage(
    slot: Path,
    destination: tuple[int, int],
    wheel: Path,
    data: bytes,
    sha256: str,
    uv: Path,
    installer: dict[str, str],
    python: Path,
    interpreter: dict[str, str],
    cache: Path,
    cached: tuple[int, int],
) -> None:
    """Create one new dedicated installation without touching other launchers."""
    parent = os.open(slot.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(parent)
        if (info.st_dev, info.st_ino) != destination or _directory(slot.parent) != destination:
            raise ValueError("The destination changed after review.")
        os.mkdir(slot.name, mode=0o700, dir_fd=parent)
    finally:
        os.close(parent)
    installed = slot / wheel.name
    with installed.open("xb") as target:
        target.write(data)
    if _binary(uv) != installer or _binary(python) != interpreter or _cache(cache) != cached:
        raise ValueError("Installer, Python or cache changed after review.")
    _run(
        slot,
        "install",
        uv,
        "--offline",
        "--no-config",
        "tool",
        "install",
        "--no-build",
        "--no-python-downloads",
        "--python",
        python,
        "--keyring-provider",
        "disabled",
        "--link-mode",
        "copy",
        "--compile-bytecode",
        f"alveo-cli @ {installed.as_uri()}#sha256={sha256}",
        cache=cache,
    )
