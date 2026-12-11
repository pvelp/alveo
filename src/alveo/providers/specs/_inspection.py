"""Bounded read helpers for local specification provider roots."""

import hashlib
import json
import os
import re
import stat
from pathlib import PurePosixPath

import yaml

from alveo.bootstrap.discovery import _SKIP_DIRECTORIES, _directory, _read
from alveo.config.loader import (
    _json_mapping,
    _load_yaml,
    _reject_json_constant,
    _validate_text,
)
from alveo.domain.canonical import Authority as Authority
from alveo.domain.canonical import CanonicalArtifactRef as CanonicalArtifactRef

_ARTIFACT_LIMIT = 1024 * 1024
_METADATA_LIMIT = 64 * 1024
_MAX_ENTRIES = 4096
_MAX_DEPTH = 10
_MAX_READ_BYTES = 16 * 1024 * 1024
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}")
_FORBIDDEN_PATH_PARTS = (_SKIP_DIRECTORIES - {"build", "dist", "vendor"}) | {".git"}


class AlternateProviderError(ValueError):
    """The selected provider could not be inspected with the local read-only contract."""


def local_path(value: str, label: str) -> PurePosixPath:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 4096
        or not value.isprintable()
        or "\\" in value
        or ":" in value
        or any(
            part.lower() in _FORBIDDEN_PATH_PARTS or part in {"", ".", ".."}
            for part in value.split("/")
        )
    ):
        raise AlternateProviderError(f"Expected a safe project-relative {label} path.")
    return PurePosixPath(value)


def label_value(value: object, path: PurePosixPath) -> str:
    if not isinstance(value, str) or not _LABEL.fullmatch(value):
        raise AlternateProviderError(f"Invalid provider metadata in {path}.")
    return value


def reference(
    path: PurePosixPath, data: bytes, kind: str, authority: Authority
) -> CanonicalArtifactRef:
    return CanonicalArtifactRef(kind, path.as_posix(), hashlib.sha256(data).hexdigest(), authority)


def object_metadata(data: bytes, path: PurePosixPath) -> dict[str, object]:
    try:
        text = data.decode("utf-8-sig")
        record: object = (
            json.loads(text, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant)
            if path.suffix == ".json"
            else _load_yaml(text)
        )
        _validate_text(record)
        if isinstance(record, dict):
            return record
    except (ValueError, RecursionError, yaml.YAMLError):
        pass
    raise AlternateProviderError(f"Invalid provider metadata in {path}.")


class LocalInspection:
    """One read-only inspection within a root directory descriptor."""

    def __init__(self, descriptor: int) -> None:
        self._root = descriptor
        self._entries_left = _MAX_ENTRIES
        self._bytes_left = _MAX_READ_BYTES

    def data(self, path: PurePosixPath, *, limit: int = _ARTIFACT_LIMIT) -> bytes | None:
        try:
            # Enforce both budgets at the file read rather than after allocating the input.
            data = _read(self._root, path, min(limit, self._bytes_left))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise AlternateProviderError(f"Cannot safely read provider artifact {path}.") from None
        self._bytes_left -= len(data)
        return data

    def metadata(
        self, path: PurePosixPath, *, limit: int = _METADATA_LIMIT
    ) -> tuple[dict[str, object], bytes] | None:
        data = self.data(path, limit=limit)
        return (object_metadata(data, path), data) if data is not None else None

    def exists(self, path: PurePosixPath) -> bool:
        try:
            with _directory(self._root, path.parent.parts) as fd:
                os.stat(path.name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return False
        except OSError:
            raise AlternateProviderError(f"Cannot safely inspect provider path {path}.") from None
        return True

    def require_directory(self, path: PurePosixPath) -> None:
        try:
            with _directory(self._root, path.parts):
                pass
        except OSError:
            raise AlternateProviderError(f"Cannot safely open provider directory {path}.") from None

    def entries(self, path: PurePosixPath) -> tuple[tuple[str, int], ...]:
        """List only a named provider directory, returning lstat file types."""
        try:
            with _directory(self._root, path.parts) as fd, os.scandir(fd) as entries:
                result = []
                for item in entries:
                    self._entries_left -= 1
                    if self._entries_left < 0:
                        raise AlternateProviderError("Provider inspection exceeds its entry limit.")
                    if item.name.startswith("."):
                        continue
                    local_path(item.name, "artifact")
                    result.append((item.name, item.stat(follow_symlinks=False).st_mode))
                return tuple(sorted(result))
        except FileNotFoundError:
            return ()
        except OSError:
            raise AlternateProviderError(f"Cannot safely list provider directory {path}.") from None

    def folders(self, path: PurePosixPath, *, skip: str | None = None) -> tuple[PurePosixPath, ...]:
        folders = []
        for name, mode in self.entries(path):
            if name == skip:
                continue
            if stat.S_ISLNK(mode):
                raise AlternateProviderError(f"Cannot safely inspect provider path {path / name}.")
            if stat.S_ISDIR(mode):
                folders.append(path / name)
        return tuple(folders)

    def matching_files(
        self, path: PurePosixPath, *, name: str | None = None
    ) -> tuple[PurePosixPath, ...]:
        """Find named artifacts beneath a selected provider tree without following links."""
        result = []
        pending = [(path, 0)]
        while pending:
            directory, depth = pending.pop()
            for item, mode in self.entries(directory):
                child = directory / item
                if (name is None and child.suffix == ".md") or item == name:
                    result.append(child)
                elif stat.S_ISDIR(mode):
                    if depth == _MAX_DEPTH:
                        raise AlternateProviderError("Provider inspection exceeds its depth limit.")
                    pending.append((child, depth + 1))
                elif stat.S_ISLNK(mode):
                    raise AlternateProviderError(f"Cannot safely inspect provider path {child}.")
        return tuple(sorted(result))
