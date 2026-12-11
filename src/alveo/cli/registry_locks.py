"""Review owner-local Skill and Power lock changes."""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.domain.roles import DefinitionRef
from alveo.registry.lifecycle import BundleInputs, LockKind, LockPlan, RegistryLifecycle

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
        emit(plan.to_dict() if approve is None else service.apply(plan, approve, inputs=inputs))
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
