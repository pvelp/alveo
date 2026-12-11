"""Owner-local Evolution observation from pinned, reviewed Learning Loop sources."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.learning.evolution import EvolutionJournal
from alveo.learning.imports import COLLAB, NATIVE, CaptureGrant

app = typer.Typer(
    no_args_is_help=True,
    help="Observe reviewed Learning Loop evidence in the private project journal.",
)
Store = Annotated[Path, typer.Option("--store", help="Existing owner-private task journal.")]
Grant = Annotated[
    str, typer.Option("--authority-sha256", help="Exact pin of evolution-authority.json.")
]


@app.command()
def context(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Show this project's registration binding and owner grant schema."""
    try:
        journal = EvolutionJournal(root, store)
        binding = journal.binding()
    except (ValueError, OSError, sqlite3.Error):
        fail(ValueError("A registered project and its existing private journal are required."))
    emit(
        {
            "binding": binding,
            "file": "evolution-authority.json",
            "schema": CaptureGrant.model_json_schema(),
            "revisions": {"native": NATIVE, "collaborative": COLLAB},
        }
    )


@app.command()
def capture(
    store: Store,
    authority_sha256: Grant,
    root: ProjectRoot = Path("."),
    approve: Annotated[
        str | None, typer.Option("--approve", help="Record the exact reviewed observation.")
    ] = None,
) -> None:
    """Preview or record a redacted gate, Operation or final Evolution receipt."""
    try:
        journal = EvolutionJournal(root, store)
        result = (
            journal.preview(authority_sha256)
            if approve is None
            else journal.capture(authority_sha256, approve=approve)
        )
    except (ValueError, OSError, sqlite3.Error):
        fail(ValueError("The exact private Evolution observation or authority changed."))
    emit(
        {
            **result.model_dump(mode="json", exclude_none=True),
            "digest": result.digest,
            "operation": "preview" if approve is None else "recorded",
        }
    )
    if result.outcome in ("unauthorized", "invalid-import"):
        raise typer.Exit(1)
