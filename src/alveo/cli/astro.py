"""Owner-operated, offline check of an explicit Astro snapshot."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def astro(
    npm_cache: Annotated[Path, typer.Option(help="Local npm cache containing _cacache.")],
    files: Annotated[list[str], typer.Option("--file", help="Selected source. Repeat per file.")],
    root: ProjectRoot = Path("."),
    collections: Annotated[
        bool,
        typer.Option(
            "--collections",
            help="Check populated and empty collections with private JSON on stdin.",
        ),
    ] = False,
    store: Annotated[
        Path | None, typer.Option(help="Existing private web tools directory for --collections.")
    ] = None,
    approve_plan: Annotated[
        str | None, typer.Option(help="Run the selected builds with the reviewed digest.")
    ] = None,
) -> None:
    """Verify local npm archives and preview or run a static Astro build."""
    from alveo.providers.runtimes.astro import check
    from alveo.providers.runtimes.astro_collections import read_check

    try:
        if collections != (store is not None) or (collections and sys.stdin.isatty()):
            raise ValueError("Use --collections with --store and a private JSON check on stdin.")
        assertions = read_check(sys.stdin.buffer.read(8193)) if collections else None
        emit(check(root, npm_cache, tuple(files), approve_plan, checks=assertions, store=store))
    except ValueError as exc:
        fail(exc)
