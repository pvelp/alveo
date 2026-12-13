"""Expose the same bootstrap artifacts to people and agent runtimes."""

from pathlib import Path
from typing import Annotated, Literal

import typer

from alveo.bootstrap.agent import (
    BootstrapKind,
    BootstrapRuntime,
    draft_manifest,
    draft_report,
)
from alveo.bootstrap.agent import guide as read_guide
from alveo.bootstrap.lifecycle import apply_backup, backup_report
from alveo.bootstrap.ownership import (
    InstructionAction,
    InstructionPath,
    compile_detach,
    instruction_handoff,
)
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


@app.command()
def backup(
    root: ProjectRoot = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    approve_plan: Annotated[str | None, typer.Option("--approve-plan")] = None,
) -> None:
    """Back up the active project registration locally, including private configuration."""
    try:
        plan = compile_detach(root)
        report = backup_report(plan)
        if dry_run:
            emit(report)
            return
        if approve_plan is None:
            raise ValueError(
                "Preview the backup with --dry-run and supply its digest with --approve-plan."
            )
        changed = apply_backup(plan, approve_plan)
        emit({**report, "changed": changed})
    except (OSError, ValueError) as exc:
        fail(exc)


@app.command()
def instructions(
    target: Annotated[InstructionPath, typer.Option("--target")],
    action: Annotated[InstructionAction, typer.Option("--action")],
    root: ProjectRoot = Path("."),
    dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
    approve_plan: Annotated[str | None, typer.Option("--approve-plan")] = None,
) -> None:
    """Stage an exact managed block edit for your editor. The original stays untouched."""
    try:
        if not dry_run and approve_plan is None:
            raise ValueError("Review --dry-run and supply the digest with --approve-plan.")
        emit(
            instruction_handoff(
                root, target, action, approved_digest=None if dry_run else approve_plan
            )
        )
    except (OSError, ValueError) as exc:
        fail(exc)


@app.command()
def package(
    action: Literal["upgrade", "uninstall"],
    installation: Annotated[Path, typer.Option(help="Private base with tools/ and bin/ from uv.")],
    replacement: Annotated[
        Path | None, typer.Option(help="Separate staged uv installation.")
    ] = None,
    rollback: Annotated[str | None, typer.Option(help="Original forward digest to undo.")] = None,
    approve_plan: Annotated[str | None, typer.Option("--approve-plan")] = None,
) -> None:
    """Preview or approve a reversible change to a dedicated ALVEO installation."""
    from alveo.bootstrap.lifecycle import manage_package

    try:
        emit(manage_package(action, installation, replacement, rollback, approve_plan))
    except (OSError, ValueError) as exc:
        fail(exc)
