"""Preview owner-selected, inert registry authoring proposals."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.registry_authoring import preview_registry_authoring

app = typer.Typer(no_args_is_help=True, help="Compile inert role and team proposals.")


@app.callback()
def authoring() -> None:
    """Author versioned reusable definitions."""


@app.command()
def preview(
    file: Annotated[str, typer.Argument(help="Proposal file relative to the project root.")],
    root: ProjectRoot = Path("."),
    catalog: Annotated[
        str | None, typer.Option("--catalog", help="Separate owner-reviewed pin file.")
    ] = None,
    capability: Annotated[
        list[str] | None,
        typer.Option("--capability", help="Declare an available host capability for this preview."),
    ] = None,
) -> None:
    """Compile proposed definitions and show blocked requirements as JSON."""
    try:
        result = preview_registry_authoring(
            root, file, catalog=catalog, capabilities=tuple(capability or ())
        )
    except (OSError, ValueError) as exc:
        fail(exc)
    emit(result.to_dict())
    if result.status == "blocked":
        raise typer.Exit(1)
