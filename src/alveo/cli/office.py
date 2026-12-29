"""Export a standalone, private team office."""

import json
import os
import secrets
import sqlite3
import sys
from pathlib import Path
from typing import Annotated, TextIO

import typer

from alveo.cli._output import ProjectRoot, fail
from alveo.ui.office import example, render, snapshots


def _new(path: Path) -> TextIO:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    return os.fdopen(fd, "w", encoding="utf-8")


def office(
    output: Annotated[Path, typer.Option(help="New standalone HTML file.")],
    root: ProjectRoot = Path("."),
    store: Annotated[Path | None, typer.Option(help="Private team journal.")] = None,
    feature: Annotated[
        str | None, typer.Option(help="Show ready IDs from this Spec Kit feature.")
    ] = None,
    demo: Annotated[bool, typer.Option("--demo", help="Use a labeled fictional team.")] = False,
    watch: Annotated[
        bool, typer.Option("--watch", help="Refresh a private sibling JSON file until Ctrl-C.")
    ] = False,
    measurements: Annotated[
        bool,
        typer.Option(
            "--measurements", help="Include anonymous paired JSON from stdin in the HTML."
        ),
    ] = False,
    snapshot: Annotated[
        bool,
        typer.Option("--snapshot", help="Also write a private snapshot for switching projects."),
    ] = False,
) -> None:
    """Explore a snapshot of your project team in a pixel-art office."""
    if (
        store is None
        and not any((demo, watch, snapshot, measurements, feature))
        and output.suffix.lower() == ".html"
    ):
        from alveo.bootstrap.universal import workspace

        try:
            view = workspace(root, {"action": "office-view"}, optional=True)
            if view:
                with _new(output) as stream:
                    stream.write(view["result"]["html"])
                typer.echo(f"Private workspace snapshot: {output}")
                return
        except (ValueError, OSError) as exc:
            fail(exc)
    if (
        demo == (store is not None)
        or (demo and feature is not None)
        or output.suffix.lower() != ".html"
        or sum((demo, watch, snapshot)) > 1
    ):
        fail(ValueError("Choose --store [--watch | --snapshot] or --demo and a new HTML file."))
    metrics = None
    if measurements:
        from alveo.ui.measurements import measurements as summarize

        try:
            if demo or sys.stdin.isatty():
                raise ValueError
            metrics = summarize(sys.stdin.buffer.read(4_194_305))
        except (ValueError, RecursionError, OSError):
            fail(ValueError("Supply valid anonymous measurement pairs on stdin with --store."))
    try:
        feed = (
            snapshots(root, store, watch, feature=feature)
            if store is not None
            else iter([example()])
        )
        data = next(feed)
        updates = output.with_suffix(".office.json")
        if (watch or snapshot) and os.path.lexists(updates):
            raise FileExistsError
        if watch:
            data["session"] = secrets.token_hex(16)
        page = render({**data, "measurements": metrics} if metrics else data)
        with _new(output) as file:
            file.write(page)
        typer.echo(f"Open {output} in your browser. This is a local snapshot.")
        if snapshot:
            with _new(updates) as stream:
                json.dump({**data, "session": secrets.token_hex(16)}, stream)
            typer.echo(f"Select {updates} from another office to view this snapshot.")
        if watch:
            with _new(updates) as stream:
                typer.echo(f"Choose Follow and select {updates}. Stop with Ctrl-C.")
                while True:
                    if os.fstat(stream.fileno()).st_nlink != 1 or not os.path.samestat(
                        updates.lstat(), os.fstat(stream.fileno())
                    ):
                        raise ValueError("Updates file changed.")
                    stream.seek(0)
                    stream.write(json.dumps(data))
                    stream.truncate()
                    stream.flush()
                    data = {**next(feed), "session": data["session"]}
    except KeyboardInterrupt:
        if not watch:
            raise
    except FileExistsError:
        fail(ValueError("Choose a new office filename. Existing files are preserved."))
    except (OSError, sqlite3.Error, ValueError):
        fail(ValueError("Check the registered project, private journal and output directory."))
