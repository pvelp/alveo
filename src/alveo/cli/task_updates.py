"""Inspect an authorized owner-local canonical task handoff."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.providers.specs.task_updates import inspect_speckit_task_completion

app = typer.Typer(no_args_is_help=True, help="Inspect reviewed canonical task changes.")
Store = Annotated[Path, typer.Option("--store", help="Private project event directory.")]


@app.command("inspect")
def inspect_handoff(
    handoff_id: Annotated[str, typer.Argument(help="Recorded task handoff ID.")],
    store: Store,
    root: ProjectRoot = Path("."),
    json_output: JsonOutput = False,
) -> None:
    """Check a handoff against the current canonical task file."""
    try:
        result = inspect_speckit_task_completion(root, store, handoff_id)
    except (OSError, sqlite3.Error, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo(f"Task handoff {result['state']}")
        if result.get("reason") == "verification-required":
            typer.echo("The coordinator must supply the current verification proof.")
    emit(result)
    if result["state"] == "stale":
        raise typer.Exit(1)
