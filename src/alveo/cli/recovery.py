"""Owner-local backup and inert restoration of a scoped run."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.orchestration.recovery import backup_run, restore_run

app = typer.Typer(no_args_is_help=True, help="Capture and restore private run checkpoints.")
Store = Annotated[Path, typer.Option("--store", help="Private source journal directory.")]
Destination = Annotated[
    Path, typer.Option("--destination", help="New directory inside an owner-private parent.")
]


@app.command()
def backup(
    run_id: str, store: Store, destination: Destination, root: ProjectRoot = Path(".")
) -> None:
    """Capture a scoped SQLite snapshot and its exact referenced artifact generation."""
    try:
        manifest = backup_run(root, store, run_id, destination)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit({"manifest": manifest.model_dump(mode="json"), "digest": manifest.digest})


@app.command()
def restore(
    packet: Path,
    destination: Destination,
    reviewed_digest: Annotated[str, typer.Option("--reviewed-digest")],
    root: ProjectRoot = Path("."),
) -> None:
    """Verify a reviewed packet and restore an inert copy for reconciliation."""
    try:
        result = restore_run(root, packet, destination, reviewed_digest=reviewed_digest)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(result.model_dump(mode="json"))
