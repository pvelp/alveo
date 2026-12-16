"""Owner-controlled inputs for isolated project and Astro checks."""

import os
import re
import stat
from pathlib import Path
from typing import Literal
from unicodedata import normalize
from urllib.parse import unquote

from alveo.bootstrap._workspace_store import _store_dir
from alveo.storage import StorageLocation


def read_private(
    expected: StorageLocation, name: Literal["astro.json", "project-check.json"]
) -> bytes:
    store = expected[0]
    with _store_dir(store) as fd:
        directory = os.fstat(fd)
        if (directory.st_dev, directory.st_ino) != expected[1]:
            raise ValueError
        child = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(child, "rb") as stream:
            meta = os.fstat(child)
            if (
                not stat.S_ISREG(meta.st_mode)
                or meta.st_uid != os.geteuid()
                or meta.st_nlink != 1
                or meta.st_mode & 0o077
                or meta.st_size > 8192
            ):
                raise ValueError
            raw = stream.read(8193)
            if len(raw) != meta.st_size or os.fstat(child).st_ctime_ns != meta.st_ctime_ns:
                raise ValueError
            return raw


def check_prompt(prompt: str, *paths: Path) -> None:
    """Block known local paths even when a selected source or review contains them."""
    for text in (prompt, unquote(prompt)):
        text = normalize("NFKC", text).casefold().replace("\\", "/")
        if any(normalize("NFKC", str(p)).casefold() in text for p in paths) or re.search(
            r"/(?:users|home|private/tmp|private/var/folders|var/folders|tmp|root)/|file://", text
        ):
            raise ValueError("Remove host paths from the selected message before sharing.")
