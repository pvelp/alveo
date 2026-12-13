"""Review owner-local Skill and Power lock changes."""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.domain.roles import DefinitionRef
from alveo.registry.lifecycle import (
    BundleInputs,
    CatalogBundleInputs,
    LockKind,
    LockPlan,
    RegistryLifecycle,
    read_package_catalog,
)

app = typer.Typer(no_args_is_help=True, help="Review local Skill and Power lock revisions.")
Store = Annotated[Path, typer.Option("--store", help="Owner-private local registry directory.")]
Approve = Annotated[str | None, typer.Option("--approve", help="Exact reviewed lock plan digest.")]


def _change(
    root: Path,
    store: Path,
    approve: str | None,
    prepare: Callable[[RegistryLifecycle], LockPlan],
    inputs: BundleInputs | None = None,
) -> None:
    try:
        service = RegistryLifecycle(root, store)
        if approve is not None and (saved := service.replay(approve)) is not None:
            emit(saved)
            return
        plan = prepare(service)
        emit(
            service.preview(plan)
            if approve is None
            else service.apply(plan, approve, inputs=inputs)
        )
    except (OSError, sqlite3.Error, ValueError) as exc:
        fail(exc)


@app.command("inspect")
def inspect_locks(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Show the active lock generation and exact package pins."""
    try:
        emit(RegistryLifecycle(root, store).inspect())
    except (OSError, sqlite3.Error, ValueError) as exc:
        fail(exc)


@app.command("install")
def install(
    archive: Path,
    lock: Annotated[Path, typer.Option("--lock")],
    trust: Annotated[Path, typer.Option("--trust")],
    store: Store,
    root: ProjectRoot = Path("."),
    signature: Annotated[Path | None, typer.Option("--signature")] = None,
    approve: Approve = None,
) -> None:
    """Preview a pinned local package or commit its reviewed lock plan."""
    inputs = BundleInputs(archive, lock, trust, signature)
    _change(root, store, approve, lambda service: service.plan_install(inputs), inputs)


@app.command("remove")
def remove(
    kind: LockKind,
    namespace: str,
    package: str,
    version: str,
    store: Store,
    root: ProjectRoot = Path("."),
    approve: Approve = None,
) -> None:
    """Preview removal of an exact active Skill or Power revision."""
    _change(
        root,
        store,
        approve,
        lambda service: service.plan_remove(
            kind, DefinitionRef(namespace=namespace, id=package, version=version)
        ),
    )


@app.command("rollback")
def rollback(
    revision: str, store: Store, root: ProjectRoot = Path("."), approve: Approve = None
) -> None:
    """Preview an earlier lock generation under current revocations."""
    _change(root, store, approve, lambda service: service.plan_rollback(revision))


@app.command("revoke")
def revoke(
    sha256: str, store: Store, root: ProjectRoot = Path("."), approve: Approve = None
) -> None:
    """Preview revoking an exact content digest in this registry."""
    _change(root, store, approve, lambda service: service.plan_revoke(sha256))


CatalogPin = Annotated[
    str, typer.Option("--catalog-sha256", help="Reviewed package catalog SHA-256.")
]


@app.command("catalog")
def list_catalog(
    catalog: Path,
    catalog_sha256: CatalogPin,
    store: Store,
    root: ProjectRoot = Path("."),
    query: str = "",
) -> None:
    """List matching exact revisions in a reviewed local package catalog."""
    try:
        service = RegistryLifecycle(root, store)
        manifest = read_package_catalog(catalog, catalog_sha256, service.audience)
        emit({"source": manifest.id, "packages": manifest.search(query)})
    except (OSError, sqlite3.Error, ValueError) as exc:
        fail(exc)


@app.command("install-from-catalog")
def install_from_catalog(
    catalog: Path,
    kind: LockKind,
    namespace: str,
    package: str,
    version: str,
    catalog_sha256: CatalogPin,
    trust: Annotated[
        Path, typer.Option("--trust", help="Separately reviewed package trust policy.")
    ],
    store: Store,
    root: ProjectRoot = Path("."),
    approve: Approve = None,
    git_tree: Annotated[
        str | None,
        typer.Option(help="Verify the root catalog and package files against this Git tree ID."),
    ] = None,
) -> None:
    """Preview or install a signed exact revision from a reviewed local package catalog."""
    try:
        service = RegistryLifecycle(root, store)
        inputs = CatalogBundleInputs.select(
            catalog,
            catalog_sha256,
            kind,
            DefinitionRef(namespace=namespace, id=package, version=version),
            trust,
            service.audience,
            git_tree,
        )
        _change(root, store, approve, lambda service: service.plan_install(inputs), inputs)
    except (OSError, sqlite3.Error, ValueError) as exc:
        fail(exc)
