"""Foreground coordinator bridge for a single explicitly selected office request."""

import json
import os
import secrets
import sqlite3
import stat
import sys
import tempfile
import time
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any

import typer

from alveo.cli._output import ProjectRoot, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def _event(**value: Any) -> None:
    print(json.dumps(value, sort_keys=True), flush=True)


def _parse(raw: bytes) -> dict[str, Any]:
    value = json.loads(
        raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
    )
    if not isinstance(value, dict):
        raise ValueError
    return value


def _metadata() -> dict[str, Any]:
    line = sys.stdin.buffer.readline(32769)
    if not line.endswith(b"\n") or len(line) > 32768:
        raise ValueError
    return _parse(line)


def _read(directory: int, initial: bytes, session: str) -> dict[str, Any] | None:
    # Browser saves can atomically replace the slot. Never follow links or open
    # a request for writing from the host, even on a malformed selection.
    fd = os.open("request.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or info.st_size > 2048
        ):
            raise ValueError
        raw = stream.read(2049)
        if raw == initial:
            return None
        if abs(time.time() - info.st_mtime) > 15 or len(raw) != info.st_size:
            raise ValueError
    value = _parse(raw)
    if (
        set(value) != {"session", "selection"}
        or value["session"] != session
        or not isinstance(value["selection"], dict)
    ):
        raise ValueError
    return value["selection"]


def _receive(root: Path, store: Path, feature: str | None, folder: Path) -> dict[str, Any]:
    from alveo.cli.office import _new
    from alveo.ui.office import render, snapshots

    session = secrets.token_hex(24)
    feed = snapshots(root, store, True, feature=feature)
    data = {**next(feed), "session": session}
    if not data.get("chat"):
        raise ValueError
    script = files("alveo.ui").joinpath("controls.js").read_text(encoding="utf-8")
    page = render(data)
    if page.count("/*CONTROLS*/") != 1:
        raise ValueError
    with _new(folder / "office.html") as html:
        html.write(page.replace("/*CONTROLS*/", script))
    with _new(folder / "request.json") as slot:
        initial = json.dumps({"session": session, "state": "empty"}, separators=(",", ":"))
        slot.write(initial)
    deadline = time.monotonic() + 300
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with _new(folder / "live.office.json") as stream:
            first = True
            while time.monotonic() < deadline:
                if (
                    not os.path.samestat(folder.lstat(), os.fstat(directory))
                    or folder.stat().st_mode & 0o077
                ):
                    raise ValueError
                stat_feed = os.fstat(stream.fileno())
                if stat_feed.st_nlink != 1 or not os.path.samestat(
                    (folder / "live.office.json").lstat(), stat_feed
                ):
                    raise ValueError
                stream.seek(0)
                stream.write(json.dumps(data))
                stream.truncate()
                stream.flush()
                if first:
                    _event(state="follow", office=str(folder / "office.html"), expires_in=300)
                    first = False
                data = {**next(feed), "session": session}
                selection = _read(directory, initial.encode(), session)
                if selection is not None and time.monotonic() < deadline:
                    return selection
    finally:
        os.close(directory)
    raise ValueError


def controls(
    store: Annotated[Path | None, typer.Option(help="Original private journal.")] = None,
    root: ProjectRoot = Path("."),
    feature: Annotated[
        str | None, typer.Option(help="Original Spec Kit feature for task controls.")
    ] = None,
) -> None:
    """Pair a live office with the original authenticated coordinator over private stdin.

    The host supplies fresh observations, then repeats them with explicit approval.
    A reserved response requires the host to deliver and observe the call exactly once.
    """
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.start_environment import default_store
    from alveo.orchestration.office_controls import Host, Selection, Transaction

    try:
        root = _root_path(root)
        store = store or default_store(root)
        with tempfile.TemporaryDirectory(prefix="alveo-office-") as directory:
            folder = Path(directory).resolve()
            if folder.is_relative_to(root) or folder.is_relative_to(store.absolute()):
                raise ValueError
            choice = Selection.model_validate(_receive(root, store, feature, folder))
        op = Transaction(root, store, feature, choice)
        _event(state="selected", role=choice.role, action=choice.action, task=choice.task)
        _event(**op.prepare(Host.model_validate(_metadata())))
        confirmation = _metadata()
        digest = confirmation.pop("approve", None)
        if not isinstance(digest, str):
            raise ValueError
        _event(**op.confirm(Host.model_validate(confirmation), digest))
    except (ValueError, OSError, sqlite3.Error, RecursionError, KeyError, TypeError):
        fail(
            ValueError("Office session ended. Check the original host and journal before retrying.")
        )
