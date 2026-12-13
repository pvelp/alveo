"""Reversible retirement of one owner-managed uv tool in an isolated installation."""

import fcntl
import hashlib
import json
import os
import stat
import tomllib
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from alveo.storage import owner_storage_location
from alveo.storage._atomic import rename_no_replace

_LAUNCHER = Path("bin/alveo")
_TOOL = Path("tools/alveo-cli")
_OLD_LINK = Path(".alveo-launcher")
_OLD_TOOL = Path(".alveo-installation")


def _stamp(path: Path) -> tuple[int, int, int]:
    info = path.lstat()
    if info.st_uid != os.geteuid() or (not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022):
        raise ValueError("An installation entry is outside owner control.")
    return info.st_dev, info.st_ino, info.st_mode


@contextmanager
def _open(path: Path, directory: bool = False) -> Iterator[int]:
    """Pin each component, refusing link substitution before reading."""
    flags = os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for index, part in enumerate(path.parts[1:], start=2):
            mode = (
                flags
                if directory or index < len(path.parts)
                else os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            )
            child = os.open(part, mode, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if not directory and not stat.S_ISREG(info.st_mode):
            raise ValueError("Expected a regular package file.")
        yield fd
        if info.st_ctime_ns != os.fstat(fd).st_ctime_ns or not os.path.samestat(info, path.lstat()):
            raise ValueError("Tool changed during inspection.")
    finally:
        os.close(fd)


def _fingerprint(directory: Path) -> str:
    """Hash the installed generation without dereferencing any virtualenv links."""
    result = hashlib.sha256()
    remaining = 512 * 1024 * 1024
    pending = [directory]
    for _ in range(50000):
        if not pending:
            return result.hexdigest()
        entry = pending.pop()
        stamp = _stamp(entry)
        mode = stamp[2]
        if stat.S_ISDIR(mode):
            children: list[Path] = []
            with _open(entry, True) as fd, os.scandir(fd) as entries:
                for child in entries:
                    if len(children) + len(pending) >= 50000:
                        raise ValueError("Too many tool entries.")
                    children.append(entry / child.name)
            pending.extend(sorted(children))
            value = ""
        elif stat.S_ISLNK(mode):
            value = os.readlink(entry)
        elif stat.S_ISREG(mode):
            with _open(entry) as fd:
                digest = hashlib.sha256()
                while chunk := os.read(fd, 65536):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ValueError("Tool exceeds inspection limits.")
                    digest.update(chunk)
                value = digest.hexdigest()
        else:
            raise ValueError("Unsupported tool entry.")
        if stamp != _stamp(entry):
            raise ValueError("Tool entry changed.")
        result.update(json.dumps([str(entry.relative_to(directory)), stamp, value]).encode())
    raise ValueError("Too many tool entries.")


def _link(path: Path) -> str | None:
    try:
        _stamp(path)
    except FileNotFoundError:
        return None
    return os.readlink(path)


def _tool(base: Path, retired: bool) -> dict[str, object]:
    directory = base / (_OLD_TOOL if retired else _TOOL)
    for path in (base / "tools", base / "bin", directory, directory / "bin"):
        if not stat.S_ISDIR(_stamp(path)[2]):
            raise ValueError("Expected owner-managed tool directories.")
    receipt = directory / "uv-receipt.toml"
    if (
        not stat.S_ISREG(_stamp(receipt)[2])
        or receipt.stat().st_size > 65536
        or not stat.S_ISREG(_stamp(directory / _LAUNCHER)[2])
        or not os.access(directory / _LAUNCHER, os.X_OK)
    ):
        raise ValueError("Unsupported uv installation.")
    with _open(receipt) as fd:
        raw = os.read(fd, 65537)
        if len(raw) > 65536 or len(raw) != os.fstat(fd).st_size:
            raise ValueError("Invalid uv receipt.")
        data = tomllib.loads(raw.decode("utf-8"))["tool"]
    if (
        data["entrypoints"]
        != [{"name": "alveo", "install-path": str(base / _LAUNCHER), "from": "alveo-cli"}]
        or data["requirements"][0]["name"] != "alveo-cli"
    ):
        raise ValueError("Unrecognized ALVEO package ownership.")
    return {
        "path": str(base),
        "identity": _stamp(base),
        "bin": _stamp(base / "bin"),
        "tools": _stamp(base / "tools"),
        "sha256": _fingerprint(directory),
    }


@contextmanager
def _locked(base: Path) -> Iterator[None]:
    path, identity = owner_storage_location(base)
    if base != path:
        raise ValueError("Use the absolute physical path of a private installation.")
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if _stamp(path)[:2] != identity or not os.path.samestat(os.fstat(fd), path.lstat()):
            raise ValueError("Installation changed.")
        yield
    finally:
        os.close(fd)


def _sync(directory: Path) -> None:
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _move(source: Path, target: Path) -> None:
    rename_no_replace(-1, str(source), -1, str(target))
    _sync(target.parent)
    _sync(source.parent)


def package_change(
    base: Path, replacement: Path | None, rollback: str | None, approval: str | None
) -> dict[str, object]:
    """The two no-replace backup slots form the recovery journal under the owner lock."""
    with ExitStack() as stack:
        stack.enter_context(_locked(base))
        target = None
        next_link = None
        if replacement is not None:
            if base.is_relative_to(replacement) or replacement.is_relative_to(base):
                raise ValueError("Use separate uv installations.")
            stack.enter_context(_locked(replacement))
            target = _tool(replacement, False)
            next_link = str(replacement / _TOOL / _LAUNCHER)
            if _link(replacement / _LAUNCHER) != next_link:
                raise ValueError("Unrecognized replacement launcher.")

        retired = os.path.lexists(base / _OLD_TOOL)
        if retired == os.path.lexists(base / _TOOL):
            raise ValueError("Conflicting package generations.")
        old = _tool(base, retired)
        original = str(base / _TOOL / _LAUNCHER)
        launcher = base / _LAUNCHER
        saved = base / _OLD_LINK
        previous = _link(saved)
        current = _link(launcher)
        if previous is None:
            if retired or current != original:
                raise ValueError("Unrecognized active package.")
        elif previous != original or current not in (None, next_link) or (current and not retired):
            raise ValueError("Conflicting launcher state.")

        body = {
            "schema_version": 1,
            "operation": "upgrade" if target else "uninstall",
            "installation": old,
            "replacement": target,
            "launcher": _stamp(saved if previous else launcher),
            "backup": [str(saved), str(base / _OLD_TOOL)],
        }
        digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        returned = base / f".alveo-returned-{digest}"
        parked = _link(returned)
        if parked is not None and (parked != next_link or current == next_link):
            raise ValueError("Conflicting retired launcher.")
        if rollback is not None:
            if current == next_link and current is not None:
                body["activation"] = _stamp(launcher)
            elif parked is not None:
                body["activation"] = _stamp(returned)
            if rollback != digest:
                raise ValueError("Package changed since backup.")
            body.update(operation="rollback", forward_digest=digest)
            digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        report: dict[str, object] = {**body, "digest": digest}
        if approval is None:
            return report
        if approval != digest:
            raise ValueError("Approval does not match the reviewed package.")
        if rollback is not None:
            if previous is None:
                return {**report, "changed": False}
            if current is not None:
                _move(launcher, returned)
            if retired:
                _move(base / _OLD_TOOL, base / _TOOL)
            _move(saved, launcher)
            return {**report, "changed": True}
        if previous is None:
            _move(launcher, saved)
        if not retired:
            _move(base / _TOOL, base / _OLD_TOOL)
        activate = next_link is not None and current != next_link
        if activate and next_link is not None:
            if parked is not None:
                _move(returned, launcher)
            else:
                os.symlink(next_link, launcher)
                _sync(launcher.parent)
        return {**report, "changed": not retired or activate}
