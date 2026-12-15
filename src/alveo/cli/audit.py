"""Read redacted effects from the current owner-private run journal."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.project import _lock_project
from alveo.cli._output import JsonOutput, ProjectRoot, emit, fail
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


@app.command("release")
def release(
    plan: Annotated[Path, typer.Argument(help="Reviewed release plan JSON.")],
    store: Annotated[Path, typer.Option(help="Existing owner-private coordinator journal.")],
    policy_sha256: Annotated[
        str, typer.Option("--policy-sha256", help="Independently reviewed plan file SHA-256.")
    ],
    approvals: Annotated[
        Path | None, typer.Option(help="Detached signed owner decisions in JSON.")
    ] = None,
    root: ProjectRoot = Path("."),
    profile: Annotated[
        str | None, typer.Option(help="Require core, core-codex or full qualification.")
    ] = None,
    campaign: Annotated[
        Path | None, typer.Option(help="Private signed evidence directory for live profiles.")
    ] = None,
    record_verification: Annotated[
        bool,
        typer.Option(
            "--record-verification", help="Record a private receipt on successful verification."
        ),
    ] = False,
) -> None:
    """Verify release evidence and emit a private preparation record without publishing."""
    from pydantic import TypeAdapter, ValidationError

    from alveo.config.loader import decode_document
    from alveo.quality.evidence import Approval
    from alveo.quality.release import ReleaseAssembler
    from alveo.security.intake import _read_file

    try:
        decisions: tuple[Approval, ...] = ()
        if approvals is not None:
            decisions = tuple(
                TypeAdapter(list[Approval]).validate_python(
                    decode_document(_read_file(approvals, 1024 * 1024), as_json=True)
                )
            )
        assembler = ReleaseAssembler(root, LocalEventStore(store, create=False))
        result = assembler.prepare(
            _read_file(plan, 1024 * 1024),
            policy_sha256=policy_sha256,
            approvals=decisions,
            record_verification=record_verification,
            profile=profile,
            campaign=campaign,
        )
    except (OSError, sqlite3.Error, RecursionError, ValidationError):
        fail(ValueError("Release files or evidence are missing, malformed or inaccessible."))
    except ValueError as exc:
        fail(exc)
    emit(result)
    if result["status"] != "prepared":
        raise typer.Exit(2)


@app.command("readiness")
def readiness(
    profile: Annotated[str, typer.Option(help="core, core-codex or full.")] = "full",
    campaign: Annotated[Path | None, typer.Option(help="Absolute evidence directory.")] = None,
    campaign_sha256: Annotated[
        str | None, typer.Option(help="Reviewed campaign file SHA-256.")
    ] = None,
    candidate: Annotated[str | None, typer.Option(help="Reviewed candidate SHA-256.")] = None,
    json_output: JsonOutput = False,
) -> None:
    """List required live checks or verify an explicit campaign without running any host."""
    from alveo.quality.live import evidence_readiness

    try:
        report = evidence_readiness(profile, campaign, campaign_sha256, candidate)
    except ImportError:
        fail(ValueError("Install the registry extra for live verification."))
    except ValueError as exc:
        fail(exc)
    if json_output:
        emit(report)
    else:
        rows = report["observations"]
        typer.echo(
            f"{profile} · live evidence {report['evidence_status']} · "
            f"{report['verified']}/{len(rows)} verified"
        )
        for name, row in rows.items():
            typer.echo(f"{name} {row['version']} · {row['evidence']}")
            typer.echo("  " + ", ".join(row["checks"]))
        if report["expires_at"]:
            from datetime import UTC, datetime

            expiry = datetime.fromtimestamp(report["expires_at"], UTC)
            typer.echo(f"Earliest expiry {expiry.isoformat()}")
        typer.echo("Read-only check. No hosts started or release authorized.")
    if report["evidence_status"] == "incomplete":
        raise typer.Exit(1)
