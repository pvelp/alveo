"""Inspect or preview additive declarations for the pinned OpenBot package format."""

from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import JsonOutput, emit, fail
from alveo.providers.runtimes.openbot_package import (
    apply_agent,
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


@app.command()
def apply(
    package: Path,
    release_checkout: Release,
    tenant: Tenant,
    role: Annotated[str, typer.Option("--role", help="Reviewed static ALVEO role ID.")],
    confirm: Annotated[str, typer.Option("--confirm", help="Exact reviewed preview digest.")],
    json_output: JsonOutput = False,
) -> None:
    """Create one built-in agent in an owner-controlled offline package snapshot."""
    try:
        receipt = apply_agent(
            release_checkout.absolute(), package.absolute(), tenant, role, confirm
        )
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output:
        typer.echo("OpenBot local package update")
    emit(
        {
            "tenant": tenant,
            "status": "created" if receipt else "already-present",
            "receipt": asdict(receipt) if receipt else None,
        }
    )


@app.command("verify-registration")
def verify_bot(profile: Path, json_output: JsonOutput = False) -> None:
    """Check a manually registered private observer against the running OpenBot v2 API."""
    from alveo.config.loader import decode_document
    from alveo.providers.runtimes.openbot import Registration, verify_registration
    from alveo.server.auth import _read_private

    try:
        raw = _read_private(profile.absolute(), 64 * 1024)
        decode_document(raw, as_json=True)
        binding = Registration.model_validate_json(raw)
    except (OSError, ValueError, RecursionError):
        fail(ValueError("Select an owner-private permanent OpenBot registration profile."))
    try:
        receipt = verify_registration(binding)
    except ValueError as exc:
        fail(exc)
    if not json_output:
        typer.echo("Verified CopilotKit OpenBot registration and grants")
    emit(receipt)
