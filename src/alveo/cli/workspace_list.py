"""List verified Workspace identities from the selected private store."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, emit

WorkspaceStore = Annotated[
    Path,
    typer.Option(
        "--store",
        envvar="ALVEO_WORKSPACE_STORE",
        help="Existing owner-private directory for Workspace bindings.",
    ),
]


def register(app: typer.Typer) -> None:
    @app.command("list")
    def list_command(store: WorkspaceStore, json_output: JsonOutput = False) -> None:
        """List Workspace IDs and check their bound roots without selecting a Workspace."""
        from alveo.bootstrap.workspace_list import list_workspaces

        report = list_workspaces(store)
        if json_output:
            emit(report)
        else:
            for entry in report["workspaces"]:
                typer.echo(f"{entry['workspace_id']}  {entry['status']}")
            if not report["complete"]:
                typer.echo("Incomplete list. Check the private store and its bindings.", err=True)
            elif not report["workspaces"]:
                typer.echo("No Workspaces bound in this store.")
        if not report["complete"]:
            raise typer.Exit(2)
