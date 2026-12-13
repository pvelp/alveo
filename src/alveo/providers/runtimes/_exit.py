"""Observe process exit without releasing the process group leader's PID."""

import ctypes
import os
import sys
from collections.abc import Callable


class _DarwinSiginfo(ctypes.Structure):
    # Darwin LP64 sys/signal.h: siginfo_t, including its reserved tail.
    _fields_ = [
        ("signo", ctypes.c_int),
        ("error", ctypes.c_int),
        ("code", ctypes.c_int),
        ("pid", ctypes.c_int),
        ("uid", ctypes.c_uint),
        ("status", ctypes.c_int),
        ("addr", ctypes.c_void_p),
        ("value", ctypes.c_void_p),
        ("band", ctypes.c_long),
        ("reserved", ctypes.c_ulong * 7),
    ]


def exit_probe() -> Callable[[int], bool] | None:
    """Return a non-reaping probe, or refuse to launch without one."""
    waitid = getattr(os, "waitid", None)
    if waitid is not None:
        return lambda pid: waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
    # Some macOS Python 3.12 builds expose the flags but omit the wrapper.
    if sys.platform != "darwin" or ctypes.sizeof(_DarwinSiginfo) != 104:
        return None
    native = getattr(ctypes.CDLL(None, use_errno=True), "waitid", None)
    if native is None:
        return None
    native.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.POINTER(_DarwinSiginfo), ctypes.c_int]
    native.restype = ctypes.c_int

    def exited(pid: int) -> bool:
        info = _DarwinSiginfo()
        flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
        if native(os.P_PID, pid, ctypes.byref(info), flags) != 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        if info.pid not in (0, pid):
            raise ChildProcessError("Unexpected child identity.")
        return int(info.pid) == pid

    return exited
