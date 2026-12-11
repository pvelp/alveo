"""Atomic publication that preserves any existing destination."""

import ctypes
import os
import sys


class AtomicRenameUnavailable(OSError):
    """The platform provides no supported no-replace rename."""


def rename_no_replace(source_fd: int, source: str, target_fd: int, target: str) -> None:
    """Rename relative to pinned directories, or fail without overwriting the target."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin" and hasattr(libc, "renameatx_np"):
        rename = libc.renameatx_np
        flags = 4  # RENAME_EXCL
    elif sys.platform == "linux" and hasattr(libc, "renameat2"):
        rename = libc.renameat2
        flags = 1  # RENAME_NOREPLACE
    else:
        raise AtomicRenameUnavailable("Atomic no-replace rename is unavailable.")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(source_fd, os.fsencode(source), target_fd, os.fsencode(target), flags) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
