"""Rooted local file and safe structure handling for read-only registry operations."""

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import IO, BinaryIO

import yaml

from alveo.bootstrap.discovery import _directory, _safe_relative
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel

MANIFEST_LIMIT = 1024 * 1024


class RegistryError(ValueError):
    """A safe-to-display registry read or resolution failure."""


@contextmanager
def open_registry_root(root: Path) -> Iterator[int]:
    absolute = root.absolute()
    if len(absolute.parts) < 2 or ".." in absolute.parts or not str(absolute).isprintable():
        raise RegistryError("Select an explicit local registry directory.")
    try:
        with _directory(None, absolute.parts[1:]) as descriptor:
            yield descriptor
    except OSError:
        raise RegistryError("Cannot safely open the registry directory.") from None


def resource_path(name: str) -> PurePosixPath:
    if (
        not isinstance(name, str)
        or not name
        or len(name) > 4096
        or not name.isprintable()
        or any(not part or part.startswith(".") for part in name.split("/"))
    ):
        raise RegistryError("Expected a visible relative resource path inside the registry root.")
    try:
        return _safe_relative(name)
    except ValueError:
        raise RegistryError(
            "Expected a safe relative resource path inside the registry root."
        ) from None


@contextmanager
def open_registry_file(root_fd: int, relative: PurePosixPath, limit: int) -> Iterator[BinaryIO]:
    try:
        with _directory(root_fd, relative.parent.parts) as directory_fd:
            fd = os.open(
                relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd
            )
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                    raise RegistryError(
                        "Registry file must be regular, have one link and fit the size limit."
                    )
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    yield stream
            finally:
                os.close(fd)
    except OSError:
        raise RegistryError("Cannot safely open the requested registry file.") from None


def read_bounded(stream: IO[bytes], limit: int) -> bytes:
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise RegistryError("Registry file exceeded its size limit.")
    return data


def decode_definition[T: ConfigModel](
    data: bytes, model: type[T], *, label: str, as_json: bool = False
) -> T:
    try:
        return model.model_validate(decode_document(data, as_json=as_json))
    except (ValueError, RecursionError, yaml.YAMLError):
        raise RegistryError(f"Invalid {label}. Check its UTF-8 manifest and schema.") from None
