"""Expose the same bootstrap artifacts to people and agent runtimes."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.agent import (
    BootstrapKind,
    BootstrapRuntime,
    draft_manifest,
    draft_report,
)
from alveo.bootstrap.agent import guide as read_guide
from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
from alveo.config.models import RuntimeId, SpecProviderId

app = typer.Typer(no_args_is_help=True, help="Prepare and inspect project bootstrap inputs.")


@app.command()
def guide(
    runtime: Annotated[BootstrapRuntime, typer.Option("--runtime")],
    json_output: JsonOutput = False,
) -> None:
    """Read packaged native bootstrap instructions and manual manifest examples."""
    try:
        material = read_guide(runtime)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("ALVEO bootstrap guide")
    emit(material)


@app.command()
def draft(
    project_id: str,
    kind: Annotated[BootstrapKind, typer.Option("--kind")],
    runtime: Annotated[RuntimeId | None, typer.Option("--runtime")] = None,
    provider: Annotated[SpecProviderId | None, typer.Option("--provider")] = None,
    root: ProjectRoot = Path("."),
    preview: Annotated[
        bool, typer.Option("--preview", help="Include the read-only setup plan.")
    ] = (False),
) -> None:
    """Create a validated manifest draft and optionally show its setup plan."""
    try:
        manifest = draft_manifest(project_id, kind, runtime=runtime, provider=provider)
        emit(draft_report(manifest, preview_root=root if preview else None))
    except (OSError, ValueError) as exc:
        fail(exc)
