"""Owner approval for one verified patch in the registered checkout."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail


def accept(
    store: Annotated[Path, typer.Option(help="Private team journal on the checkout volume.")],
    task: Annotated[str, typer.Option(help="Task ID or request in a verified integration.")],
    root: ProjectRoot = Path("."),
    feature: Annotated[
        str | None, typer.Option(help="Exact Spec Kit feature path for repeated task numbers.")
    ] = None,
    complete: Annotated[
        bool,
        typer.Option(
            "--complete",
            help="Include the integrated Spec Kit tasks in this preview and approval.",
        ),
    ] = False,
    approve_plan: Annotated[
        str | None, typer.Option(help="Apply the entire reviewed patch to this checkout.")
    ] = None,
) -> None:
    """Preview or apply an integrated patch. Keep tasks open by default."""
    from alveo.orchestration.chat_accept import accept_patch

    try:
        emit(accept_patch(root, store, task, approve_plan, feature=feature, complete=complete))
    except (OSError, sqlite3.Error):
        fail(ValueError("Check the project, private backup and journal before continuing."))
    except ValueError as exc:
        fail(exc)
