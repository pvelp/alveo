"""Owner-reviewed web behavior and optional private browser observations."""

import sys
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def checks(
    root: ProjectRoot = Path("."),
    files: Annotated[
        list[str] | None, typer.Option("--file", help="Selected source. Repeat per file.")
    ] = None,
    profile: Annotated[
        str, typer.Option(help="Static web files, or a react or next production build.")
    ] = "web",
    store: Annotated[
        Path | None, typer.Option(help="Private tool and image store outside the project.")
    ] = None,
    screenshots: Annotated[
        bool, typer.Option("--screenshots", help="Keep four private PNGs after a passing run.")
    ] = False,
    approve_plan: Annotated[
        str | None, typer.Option(help="Run the reviewed offline snapshot and behavior.")
    ] = None,
) -> None:
    """Draft a test from path, optional actions and expect JSON on stdin. Add files to run."""
    from alveo.providers.runtimes.visual_checks import check

    try:
        if sys.stdin.isatty():
            raise ValueError("Supply the expected behavior as JSON on stdin.")
        raw = sys.stdin.buffer.read(24_001)
        emit(check(raw, root, tuple(files or ()), profile, store, screenshots, approve_plan))
    except OSError:
        fail(ValueError("Check the selected sources and private store."))
    except ValueError as exc:
        fail(exc)
