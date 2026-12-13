"""Explicit, owner-local Workspace inspection and adoption."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, emit, fail
from alveo.cli.workspace_list import WorkspaceStore
from alveo.config.workspace import BusinessArtifact


def register(app: typer.Typer) -> None:
    @app.command("inventory")
    def inventory_command(
        workspace_id: str,
        store: WorkspaceStore,
        project: Annotated[str, typer.Option()],
        root: Annotated[str, typer.Option(help="One logical root ID.")],
        read: Annotated[
            list[str] | None, typer.Option(help="Exact local text document to inspect.")
        ] = None,
        previous: Annotated[
            Path | None, typer.Option(help="Prior JSON report for comparison.")
        ] = None,
        json_output: JsonOutput = False,
    ) -> None:
        """Inspect one reviewed local source. Document reads require --read per file."""
        from alveo.bootstrap.inventory import inventory

        try:
            report = inventory(store, workspace_id, project, root, read or [], previous)
        except (ValueError, OSError):
            fail(ValueError("Cannot verify inventory scope, access or previous report."))
        emit(report)

    @app.command("migrate")
    def migrate_command(
        workspace_id: str,
        store: WorkspaceStore,
        project: Annotated[str, typer.Option()],
        root: Annotated[str, typer.Option(help="One logical root ID.")],
        artifact: Annotated[BusinessArtifact, typer.Option()],
        path: Annotated[str, typer.Option(help="Existing relative Markdown path.")],
        backup: Annotated[bool, typer.Option("--backup")] = False,
        rollback: Annotated[bool, typer.Option("--rollback")] = False,
        approve_plan: Annotated[str | None, typer.Option("--approve-plan")] = None,
        json_output: JsonOutput = False,
    ) -> None:
        """Review and approve --backup first, then attach in place or --rollback."""
        from alveo.bootstrap.migration import migrate

        try:
            report = migrate(
                store,
                workspace_id,
                project,
                root,
                artifact,
                path,
                backup=backup,
                rollback=rollback,
                approval=approve_plan,
            )
        except (ValueError, OSError):
            fail(
                ValueError(
                    "Migration conflict. Verify ownership, links, space, Git, backup and approval."
                )
            )
        emit(report)
