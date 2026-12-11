"""Review, verify and stage custom Powers without activating them."""

import sqlite3
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.registry.lifecycle import BundleInputs, RegistryLifecycle
from alveo.registry.power_authoring import (
    inspect_power,
    load_power_request,
    package_power,
    prepare_power,
    register_power,
)

app = typer.Typer(no_args_is_help=True, help="Review and stage custom local Powers.")
Lock = Annotated[Path, typer.Option("--lock", help="Exact reviewed bundle lock.")]
Trust = Annotated[Path, typer.Option("--trust", help="Independently provisioned owner trust.")]
Signature = Annotated[
    Path | None, typer.Option("--signature", help="External detached Ed25519 signature.")
]
Approve = Annotated[str | None, typer.Option("--approve", help="Exact reviewed preview digest.")]
_ERRORS = (OSError, sqlite3.Error, ValueError)


@app.command()
def validate(request: str, root: ProjectRoot = Path(".")) -> None:
    """Validate the authored Power graph, resource pins and legal notices."""
    try:
        emit(prepare_power(root, load_power_request(root, request)).describe())
    except _ERRORS as exc:
        fail(exc)


@app.command()
def package(
    request: str,
    target: Annotated[Path, typer.Option("--target")],
    root: ProjectRoot = Path("."),
    approve: Approve = None,
) -> None:
    """Preview or stage deterministic tar and lock bytes at a new owner-private location."""
    try:
        plan = prepare_power(root, load_power_request(root, request))
        emit(package_power(plan, target, approval=approve))
    except _ERRORS as exc:
        fail(exc)


@app.command()
def inspect(archive: Path, lock: Lock, trust: Trust, signature: Signature = None) -> None:
    """Verify pinned package provenance and show its inert contents and requests."""
    try:
        emit(inspect_power(BundleInputs(archive, lock, trust, signature)).describe("inspected"))
    except _ERRORS as exc:
        fail(exc)


@app.command("test")
def test_power(
    archive: Path,
    lock: Lock,
    trust: Trust,
    signature: Signature = None,
    plugin_api: Annotated[list[int] | None, typer.Option("--plugin-api")] = None,
    capability: Annotated[list[str] | None, typer.Option("--capability")] = None,
) -> None:
    """Exercise static validation and resolution against the declared host inventory."""
    try:
        result = inspect_power(
            BundleInputs(archive, lock, trust, signature),
            plugin_apis=tuple(plugin_api or (1,)),
            capabilities=tuple(capability) if capability is not None else None,
        )
        emit(result.describe("tested"))
    except _ERRORS as exc:
        fail(exc)


@app.command()
def sign(
    archive: Path,
    lock: Lock,
    trust: Trust,
    signature: Annotated[
        Path,
        typer.Option("--signature", help="Verified external signature over the exact lock file."),
    ],
) -> None:
    """Verify a detached signature produced outside ALVEO over the exact lock bytes."""
    try:
        result = inspect_power(
            BundleInputs(archive, lock, trust, signature), require_signature=True
        )
        emit(result.describe("signature-verified"))
    except _ERRORS as exc:
        fail(exc)


@app.command()
def register(
    archive: Path,
    lock: Lock,
    trust: Trust,
    store: Annotated[Path, typer.Option("--store", help="Owner-private local registry directory.")],
    root: ProjectRoot = Path("."),
    signature: Signature = None,
    approve: Approve = None,
) -> None:
    """Review or record one exact Power revision in this project's inert lock registry."""
    try:
        registry = RegistryLifecycle(root, store)
        emit(
            register_power(
                registry, BundleInputs(archive, lock, trust, signature), approval=approve
            )
        )
    except _ERRORS as exc:
        fail(exc)
