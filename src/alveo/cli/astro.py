"""Owner-operated, offline check of an explicit Astro snapshot."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def astro(
    npm_cache: Annotated[Path, typer.Option(help="Local npm cache containing _cacache.")],
    files: Annotated[list[str], typer.Option("--file", help="Selected source. Repeat per file.")],
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[
        str | None, typer.Option(help="Run one build with the reviewed digest.")
    ] = None,
) -> None:
    """Verify local npm archives and preview or run a static Astro build."""
    from alveo.providers.runtimes.astro import check

    try:
        emit(check(root, npm_cache, tuple(files), approve_plan))
    except ValueError as exc:
        fail(exc)
