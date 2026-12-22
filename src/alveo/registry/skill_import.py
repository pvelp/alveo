"""Owner-pinned text intake into a private, inactive registry store."""

import hashlib
import os
import re
from collections.abc import Callable
from contextlib import suppress
from html import unescape
from io import BytesIO
from pathlib import Path, PurePosixPath
from unicodedata import normalize
from urllib.parse import unquote
from uuid import uuid4

from pydantic import TypeAdapter

from alveo.config.models import StableId
from alveo.learning.sanitize import credential_shaped_text
from alveo.storage._atomic import rename_no_replace

from ._local import (
    MANIFEST_LIMIT,
    RegistryError,
    open_registry_file,
    open_registry_root,
    read_bounded,
)
from .lifecycle import _digest, _encoded
from .portable import _LICENSES
from .skills import _SKILL_FILE, _frontmatter, referenced_resources


def _identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def _stamp(info: os.stat_result) -> tuple[int, int, int]:
    return *_identity(info), info.st_ctime_ns


def _private(info: os.stat_result) -> None:
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise RegistryError("Select an existing owner-private Skill store.")


def _check_prose(value: str) -> None:
    # Markdown tokenization can discard unused reference definitions. Check
    # their syntax and literal paths before inspecting the rendered structure.
    decoded = normalize("NFKC", unquote(unescape(value))).replace("\\", "/")
    if (
        any(not c.isprintable() and c not in "\t\r\n" for c in value)
        or re.search(
            r"(?im)^[ \t]*#!|\][ \t]*:|\.\./|(?<!\w)/\S|\b(?:scripts|references|assets)/"
            r"|\.(?:py|sh|bash|zsh|fish|js|mjs|cjs|ts|ps1|bat|cmd|rb|pl|php)\b"
            r"|\b(?:javascript|vbscript):|\b(?:file|data):\S",
            decoded,
        )
        or referenced_resources(value, text_only=True)
        or (decoded != value and referenced_resources(decoded, text_only=True))
    ):
        raise RegistryError("Supply standalone Skill text without paths, references or scripts.")


def _text(raw: bytes, name: str, source: str, license: str) -> str:
    stream = BytesIO(raw)
    metadata = _frontmatter(stream, name)
    if (
        metadata.license != license
        or metadata.metadata.get("source", source) != source
        or metadata.metadata.get("license", license) != license
        or metadata.allowed_tools is not None
    ):
        raise RegistryError("Check the Skill license, source and absence of tool requests.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise RegistryError("Skill instructions must be UTF-8.") from None
    body = stream.read().decode("utf-8")
    if (
        not body.strip()
        or any(not c.isprintable() and c not in "\t\r\n" for c in text.removeprefix("\ufeff"))
        or credential_shaped_text(text)
    ):
        raise RegistryError("Supply nonempty Skill text without credentials or control characters.")
    for field in (
        body,
        metadata.description,
        metadata.compatibility or "",
        *metadata.metadata.keys(),
        *metadata.metadata.values(),
    ):
        _check_prose(field)
    return text


def _matches(parent: int, name: str, expected: bytes) -> bool:
    try:
        before = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return False
    _private(before)
    with open_registry_file(parent, PurePosixPath(name), len(expected)) as stream:
        if (
            before.st_mode & 0o111
            or read_bounded(stream, len(expected)) != expected
            or _stamp(os.fstat(stream.fileno())) != _stamp(before)
            or _stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) != _stamp(before)
        ):
            raise RegistryError("The private Skill record changed. Existing files were preserved.")
    return True


def _publish(parent: int, name: str, data: bytes, check_paths: Callable[[], None]) -> None:
    pending = f".skill-{uuid4().hex}"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    fd = os.open(pending, flags, mode=0o600, dir_fd=parent)
    with os.fdopen(fd, "wb") as staged:
        try:
            staged.write(data)
            staged.flush()
            os.fsync(fd)
            if not _matches(parent, pending, data):
                raise RegistryError("The staged Skill disappeared.")
            check_paths()
            current = os.stat(pending, dir_fd=parent, follow_symlinks=False)
            if not os.path.samestat(current, os.fstat(fd)):
                raise RegistryError("The staged Skill changed before publication.")
            rename_no_replace(parent, pending, parent, name)
            os.fsync(parent)
        finally:
            with suppress(FileNotFoundError):
                leftover = os.stat(pending, dir_fd=parent, follow_symlinks=False)
                if os.path.samestat(leftover, os.fstat(fd)):
                    os.unlink(pending, dir_fd=parent)
    check_paths()
    if not _matches(parent, name, data):
        raise RegistryError("The imported Skill disappeared.")


def import_skill(
    directory: Path,
    *,
    store: Path,
    sha256: str,
    source: str,
    license: str,
    approve_plan: str | None = None,
) -> dict[str, object]:
    """Preview an exact local import, or apply a reviewed digest without activating the Skill."""
    try:
        TypeAdapter(StableId).validate_python(source)
    except ValueError:
        raise RegistryError("Supply a registry source ID.") from None
    if credential_shaped_text(source) or license not in _LICENSES:
        raise RegistryError("Supply a safe registry source ID and supported license.")
    directory, store = directory.absolute(), store.absolute()
    if directory.anchor != "/" or store.anchor != "/" or directory == store:
        raise RegistryError("Select separate local Skill and private store directories.")
    with open_registry_root(directory) as root, open_registry_root(store) as parent:
        origin, destination = os.fstat(root), os.fstat(parent)
        _private(destination)
        if os.path.samestat(origin, destination):
            raise RegistryError("Select a separate private Skill store.")
        with os.scandir(root) as entries:
            first = next(entries, None)
            if first is None or first.name != _SKILL_FILE.name or next(entries, None):
                raise RegistryError("The Skill directory must contain only SKILL.md.")
        with open_registry_file(root, _SKILL_FILE, MANIFEST_LIMIT) as stream:
            original = os.fstat(stream.fileno())
            raw = read_bounded(stream, MANIFEST_LIMIT)
        if original.st_mode & 0o111 or hashlib.sha256(raw).hexdigest() != sha256:
            raise RegistryError("Expected a non-executable Skill with the pinned SHA-256.")
        text = _text(raw, directory.name, source, license)
        name = f"skill-{sha256}.json"
        record = {
            "schema_version": 1,
            "name": directory.name,
            "sha256": sha256,
            "source": source,
            "license": license,
            "active": False,
            "permissions": [],
        }
        data = _encoded({**record, "text": text})
        plan = {**record, "directory": str(directory), "destination": str(store / name)}
        digest = _digest([plan, _stamp(origin), _stamp(original), _identity(destination)])

        def check_paths() -> None:
            with open_registry_root(directory) as current, open_registry_root(store) as target:
                _private(os.fstat(target))
                if (
                    not os.path.samestat(destination, os.fstat(target))
                    or _stamp(origin) != _stamp(os.fstat(current))
                    or _stamp(original)
                    != _stamp(os.stat("SKILL.md", dir_fd=current, follow_symlinks=False))
                ):
                    raise RegistryError("A reviewed Skill path changed. Preview again.")

        exists = _matches(parent, name, data)
        check_paths()
        if approve_plan is None:
            return {**plan, "digest": digest, "status": "preview"}
        if approve_plan != digest:
            raise RegistryError("The reviewed Skill import plan changed. Preview again.")
        if not exists:
            _publish(parent, name, data, check_paths)
        return {**plan, "digest": digest, "status": "imported"}
