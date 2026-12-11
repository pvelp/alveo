"""Read redacted effects from the current owner-private run journal."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.project import _lock_project
from alveo.cli._output import ProjectRoot, emit, fail
from alveo.orchestration.runs import _project
from alveo.security.audit import AuditError, AuditJournal
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal
from alveo.storage import LocalEventStore

app = typer.Typer(no_args_is_help=True, help="Read redacted effect decisions and outcomes.")


@app.command("read")
def read_audit(
    store: Annotated[Path, typer.Option("--store", help="Existing owner-private run journal.")],
    root: ProjectRoot = Path("."),
    after_sequence: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int, typer.Option(min=1, max=100)] = 50,
) -> None:
    """Read one bounded audit page for a registered project."""
    try:
        project = _project(root)
        scope = project.scope
        owner = Principal(
            actor_id="local-audit-owner", tenant_id=scope.tenant_id, project_id=scope.project_id
        )
        roster = AuthorityRoster(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            assignments=(
                AuthorityAssignment(owner, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
            ),
        )
        with _lock_project(project.root):
            if _project(project.root) != project:
                raise AuditError("The audit project registration changed.")
            journal = AuditJournal(LocalEventStore(store, create=False))
            page = journal.page(
                scope,
                owner,
                roster,
                registration_instance=project.registration_instance,
                after_sequence=after_sequence,
                limit=limit,
            )
    except (OSError, sqlite3.Error, ValueError) as exc:
        fail(exc)
    emit(
        {
            "schema_version": 1,
            "after_sequence": page.after_sequence,
            "entries": [entry.model_dump(mode="json") for entry in page.entries],
        }
    )
