"""Explicit foreground coordinator for one existing grant."""

import json
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, fail
from alveo.config.loader import _json_mapping, _reject_json_constant


def coordinate(
    store: Annotated[
        Path | None, typer.Option(help="Private journal. Defaults to the one from start.")
    ] = None,
    root: ProjectRoot = Path("."),
    chat: Annotated[
        bool,
        typer.Option("--chat", help="Progress approved work to the next chat or owner action."),
    ] = False,
    resume: Annotated[
        bool, typer.Option("--resume", help="Recover from coordinator and group JSON only.")
    ] = False,
    detach: Annotated[
        bool, typer.Option("--detach", help="Continue this grant locally after this chat closes.")
    ] = False,
    status: Annotated[
        bool, typer.Option("--status", help="Read local runner state for coordinator and group.")
    ] = False,
    stop: Annotated[
        bool, typer.Option("--stop", help="Stop before the next step. Does not revoke the grant.")
    ] = False,
    seconds: Annotated[
        int | None, typer.Option(min=1, max=3600, help="Detached lifetime, default 900 seconds.")
    ] = None,
) -> None:
    """Run one approved group locally. Supply coordinator, group and cursor JSON on stdin.

    Wait for recorded turns, then stop at host or owner decisions. Ctrl-C stops this process.
    Revoke the group separately with team chat. No host calls.
    """
    from alveo.bootstrap.discovery import _root_path
    from alveo.bootstrap.start_environment import default_store
    from alveo.orchestration.continuation import control, foreground
    from alveo.orchestration.foreground import Resume, Start

    try:
        if (
            sum((detach, status, stop, chat)) > 1
            or (seconds is not None and not detach)
            or (resume and (status or stop or chat))
        ):
            raise ValueError
        if store is None:
            store = default_store(_root_path(root))
        if sys.stdin.isatty():
            raise ValueError
        limit = 65536 if chat else 4096
        raw = sys.stdin.buffer.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        body = json.loads(
            raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        if chat:
            from alveo.orchestration.chat_cycle import Cycle, progress

            response = progress(root, store, Cycle.model_validate(body))
            typer.echo(json.dumps(response, sort_keys=True))
            return
        if detach or status or stop:
            request = (
                Start.model_validate(body) if detach and not resume else Resume.model_validate(body)
            )
            response = control(
                root,
                store,
                request,
                "detach" if detach else "status" if status else "stop",
                seconds or 900,
            )
            typer.echo(json.dumps(response, sort_keys=True))
            return
        request = Resume.model_validate(body) if resume else Start.model_validate(body)
        for row in foreground(root, store, request):
            typer.echo(json.dumps(row, sort_keys=True))
    except KeyboardInterrupt:
        typer.echo(json.dumps({"state": "interrupted", "accepted": False}))
        raise typer.Exit(130) from None
    except (OSError, sqlite3.Error, ValueError, RecursionError, KeyError, TypeError):
        fail(
            ValueError(
                "Check the original journal, group and current cursor with team chat --status."
            )
        )
