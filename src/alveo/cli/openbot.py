"""Inspect or preview additive declarations for the pinned OpenBot package format."""

from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, emit, fail
from alveo.providers.runtimes.openbot_package import (
    export_package,
    merge_artifact,
    preview_agent,
)

app = typer.Typer(no_args_is_help=True, help="Inspect local CopilotKit OpenBot packages.")
Release = Annotated[Path, typer.Option("--release-checkout", help="Pinned upstream source root.")]
Tenant = Annotated[str, typer.Option("--tenant", help="Expected package tenant ID.")]


@app.command()
def inspect(
    package: Path, release_checkout: Release, tenant: Tenant, json_output: JsonOutput = False
) -> None:
    """Verify release identity and report the package inventory."""
    try:
        inventory = export_package(release_checkout.absolute(), package.absolute(), tenant)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("OpenBot package inventory")
    emit(asdict(inventory))


@app.command()
def preview(
    package: Path,
    release_checkout: Release,
    tenant: Tenant,
    role: Annotated[str, typer.Option("--role", help="New static ALVEO role ID.")],
    json_output: JsonOutput = False,
) -> None:
    """Preview a new built-in role declaration without granting gateway tools."""
    try:
        root = package.absolute()
        release = release_checkout.absolute()
        plan = preview_agent(release, root, tenant, role)
        change = merge_artifact(release, root, plan, plan.digest)
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("OpenBot declaration preview")
    emit(
        {
            "tenant": tenant,
            "release_commit": plan.preimage.release_commit,
            "digest": plan.digest,
            "path": change.path,
            "contents": change.contents.decode("utf-8") if change.contents is not None else None,
        }
    )
