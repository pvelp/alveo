"""Inspect runtime compatibility without invoking runtime processes."""

import typer

from alveo.cli._output import JsonOutput, emit
from alveo.providers.runtimes.profiles import runtime_profiles

app = typer.Typer(no_args_is_help=True, help="Inspect runtime compatibility.")


@app.command()
def profiles(json_output: JsonOutput = False) -> None:
    """List supported runtime modes and their current qualification status."""
    if not json_output:
        typer.echo("Runtime qualification")
    emit({"profiles": [report.to_dict() for report in runtime_profiles()]})
