"""One optional, process-bound lease. The chat journal alone authorizes work."""

import fcntl
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alveo.bootstrap._workspace_store import _store_dir
from alveo.bootstrap.project import _identity, _publish_registration, _read_managed_file
from alveo.orchestration.chat_delivery import replay
from alveo.orchestration.chat_events import ChatLog, chat_history
from alveo.orchestration.chat_protocol import Board, Grant
from alveo.orchestration.foreground import Resume, Start, Watch, coordinate, watch
from alveo.orchestration.group_advance import cursor
from alveo.orchestration.runs import _digest
from alveo.storage import StorageLocation

# A single byte of advisory state after an immutable header. No PID signaling,
# prompts, credentials, task content or second recovery journal.
_STATES = (
    "idle",
    "starting",
    "waiting",
    "stopping",
    "stopped",
    "expired",
    "blocked",
    "reconcile",
    "stale",
    "patch",
    "combined-failure",
    "refresh",
    "exhausted",
    "applied",
    "cancelled",
    "failed",
    "deferred",
    "running",
)
_LIVE = {"starting", "waiting", "stopping", "running"}
_GUIDANCE = {
    "reconcile": "Check team chat --status. Never resend an uncertain action.",
    "blocked": "Review the stopped grant with team resume --decisions.",
    "stale": "Review the changed scope and prepare a new plan.",
    "refresh": "Return to the original chat for fresh host observations. No message was sent.",
    "patch": "Inspect the patch with team resume --decisions before accepting.",
    "expired": "Check the journal and use --detach --resume for the same group if still needed.",
    "stopped": "Use --detach --resume to continue the same group.",
    "exhausted": "Review the failed attempt. No more repairs are authorized.",
}


class _Stop(Exception):
    pass


@dataclass(frozen=True)
class _Lease:
    location: StorageLocation
    key: str
    fd: int

    @property
    def header(self) -> bytes:
        return b"alveo-continuation-v1 " + self.key.encode() + b"\n"

    def update(self, directory: int, state: str | None = None) -> str:
        data, info = _read_managed_file(directory, ".runner-" + self.key, private=True)
        if (
            not data
            or not info
            or info[:2] != _identity(self.fd)
            or data[:-1] != self.header
            or data[-1] >= len(_STATES)
        ):
            raise ValueError("Check the original continuation lease.")
        previous = _STATES[data[-1]]
        if state is None:
            return previous
        if previous == "stopping" and state in ("waiting", "running"):
            raise _Stop("stopped")
        if state != previous:
            if os.pwrite(self.fd, bytes([_STATES.index(state)]), len(self.header)) != 1:
                raise ValueError("Cannot record coordinator state.")
            os.fsync(self.fd)
        return state


@contextmanager
def _lease(
    location: StorageLocation, key: str, *, create: bool
) -> Iterator[tuple[_Lease | None, bool, int]]:
    with _store_dir(location[0], location) as directory:
        name = ".runner-" + key
        raw, _ = _read_managed_file(directory, name, private=True)
        if raw is None:
            if not create:
                yield None, False, directory
                return
            _publish_registration(directory, _Lease(location, key, -1).header + b"\x00", name=name)
        fd = os.open(name, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            lease = _Lease(location, key, fd)
            lease.update(directory)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                active = False
            except BlockingIOError:
                active = True
            yield lease, active, directory
        finally:
            os.close(fd)


def _launch(root: Path, lease: _Lease, start: Start, seconds: int, baseline: Watch) -> None:
    store, (device, inode) = lease.location
    payload = json.dumps(
        [
            str(root),
            str(store),
            device,
            inode,
            lease.key,
            start.model_dump(),
            seconds,
            baseline.model_dump(),
        ]
    ).encode()
    if len(payload) > 32768:
        raise ValueError("Long continuation path.")
    process = subprocess.Popen(
        [sys.executable, "-I", "-m", "alveo.orchestration.continuation", str(lease.fd)],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        pass_fds=(lease.fd,),
        start_new_session=True,
        cwd="/",
        env={"PATH": os.defpath, "HOME": str(Path.home()), "UV_OFFLINE": "1"},
    )
    assert process.stdin
    with process.stdin:
        process.stdin.write(payload)


def _selection(log: ChatLog, board: Board, request: Resume) -> tuple[str, str, Grant]:
    claim = board.grants.get(request.group)
    if (
        not claim
        or not claim.grant
        or claim.project != board.project
        or request.coordinator != board.coordinator
        or claim.coordinator != request.coordinator
    ):
        raise ValueError("Check the original group.")
    position = cursor(log, request.group)
    if isinstance(request, Start) and request.cursor != position:
        raise ValueError("Stale group position.")
    return _digest([log.binding, request.group]), position, claim.grant


def foreground(root: Path, store: Path, request: Resume) -> Iterator[dict[str, object]]:
    """Retain the same process lock while releasing project locks between steps."""
    fd = -1
    try:
        with chat_history(root, store) as log:
            board = replay(log)
            key, position, grant = _selection(log, board, request)
            start = Start(coordinator=request.coordinator, group=request.group, cursor=position)
            baseline = watch(log, board, request.group)
            with _lease(log.location, key, create=True) as (lease, active, directory):
                if active or not lease:
                    raise ValueError("Coordinator already active.")
                fd = os.dup(lease.fd)
                lease.update(directory, "starting")
        runner = _Lease(log.location, key, fd)
        for row in _drive(root, store, runner, start, baseline):
            if grant.itinerary and not isinstance(request, Start):
                row = {**row, "wave": grant.itinerary.wave, "waves": grant.itinerary.waves}
            yield row
    finally:
        if fd >= 0:
            os.close(fd)


def control(
    root: Path,
    store: Path,
    request: Resume,
    action: Literal["detach", "stop", "status"],
    seconds: int = 900,
) -> dict[str, object]:
    if not 1 <= seconds <= 3600:
        raise ValueError("Select 1–3600 seconds.")
    root, store = root.absolute(), store.absolute()
    with chat_history(root, store) as log:
        board = replay(log)
        key, position, _ = _selection(log, board, request)
        if action == "detach" and request.group in board.stopped:
            raise ValueError("Stale or revoked group.")
        with _lease(log.location, key, create=action == "detach") as (lease, active, directory):
            state = "idle"
            if lease:
                state = lease.update(directory)
                if action == "detach":
                    if active:
                        state = "already-running"
                    else:
                        start = Start(
                            coordinator=request.coordinator, group=request.group, cursor=position
                        )
                        state = lease.update(directory, "starting")
                        _launch(root, lease, start, seconds, watch(log, board, request.group))
                        active = True
                elif action == "stop" and active and state in _LIVE:
                    state = lease.update(directory, "stopping")
                elif not active and state in _LIVE:
                    state = "reconcile"
            return {
                "state": state,
                "active": active,
                "accepted": False,
                "next_action": _GUIDANCE.get(state),
            }


def _worker(fd: int) -> None:
    root, store, device, inode, key, body, seconds, snapshot = json.loads(
        sys.stdin.buffer.read(32769)
    )
    if type(seconds) is not int or not 1 <= seconds <= 3600 or fd < 3:
        raise ValueError
    start = Start.model_validate(body)
    lease = _Lease((Path(store), (device, inode)), key, fd)
    deadline = time.monotonic() + seconds
    # Backstop a stuck executor. An interrupted reservation remains uncertain.
    signal.alarm(seconds + 5)

    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with chat_history(Path(root), Path(store)) as log:
        if log.location != lease.location or _digest([log.binding, start.group]) != key:
            raise ValueError
    for _ in _drive(
        Path(root), Path(store), lease, start, Watch.model_validate(snapshot), deadline
    ):
        pass


def _drive(
    root: Path,
    store: Path,
    lease: _Lease,
    start: Start,
    baseline: Watch,
    deadline: float | None = None,
) -> Iterator[dict[str, object]]:
    def update(state: str | None = None) -> str:
        with _store_dir(store, lease.location) as directory:
            return lease.update(directory, state)

    def guard() -> None:
        if deadline is not None and time.monotonic() >= deadline:
            raise _Stop("expired")
        if update() not in ("starting", "waiting", "running"):
            raise _Stop("stopped")

    try:
        guard()
        update("running")
        for row in coordinate(root, store, start, guard=guard, baseline=baseline):
            state = str(row["state"])
            update(state if state in _STATES else "reconcile")
            yield row
    except _Stop as exc:
        yield {"state": update(str(exc)), "accepted": False}
    except (OSError, sqlite3.Error, ValueError, RecursionError, KeyError, TypeError):
        update("reconcile")
        if deadline is None:
            raise


if __name__ == "__main__":
    _worker(int(sys.argv[1]))
