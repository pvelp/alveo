"""Owner-reviewed transfers of declarative private registry bundles."""

import sqlite3
from pathlib import Path
from typing import Annotated, Literal

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.registry.lifecycle import BundleInputs
from alveo.registry.portable import PortableRegistry, ShareGrant

app = typer.Typer(
    no_args_is_help=True, help="Exchange screened inert definitions between exact owner scopes."
)
Store = Annotated[Path, typer.Option("--store", help="Existing owner-private registry directory.")]
Lock = Annotated[Path, typer.Option("--lock", help="Reviewed immutable input bundle lock.")]
Trust = Annotated[
    Path, typer.Option("--trust", help="Independent owner-provisioned bundle intake trust.")
]
Grant = Annotated[
    str, typer.Option("--grant-sha256", help="SHA-256 of the fixed owner sharing grant.")
]
Approve = Annotated[
    str | None,
    typer.Option("--approve", help="Stage one exact preview into a fresh private directory."),
]
Signature = Annotated[
    Path | None, typer.Option("--signature", help="Detached binary signature over the exact lock.")
]


@app.command()
def context(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Show this registration binding and the schema for both owner grant files."""
    try:
        service = PortableRegistry(root, store)
    except (ValueError, OSError, sqlite3.Error):
        fail(ValueError("A registered project and its private registry store are required."))
    emit(
        {
            "binding": service.binding,
            "schema": ShareGrant.model_json_schema(),
            "export_grant": "portable-export-authority.json",
            "import_grant": "portable-import-authority.json",
        }
    )


def _transfer(
    operation: Literal["export", "import"],
    root: Path,
    store: Path,
    archive: Path,
    lock: Path,
    trust: Path,
    signature: Path | None,
    grant: str,
    approve: str | None,
) -> None:
    try:
        service = PortableRegistry(root, store)
        action = service.export if operation == "export" else service.import_bundle
        result = action(BundleInputs(archive, lock, trust, signature), grant, approve=approve)
    except (ValueError, OSError, sqlite3.Error):
        fail(
            ValueError("Cannot verify the sharing grant, licensed definitions or new destination.")
        )
    emit(result)


@app.command("export")
def export_bundle(
    archive: Path,
    lock: Lock,
    trust: Trust,
    store: Store,
    grant_sha256: Grant,
    root: ProjectRoot = Path("."),
    signature: Signature = None,
    approve: Approve = None,
) -> None:
    """Prepare a destination-bound archive and lock for detached origin signing."""
    _transfer("export", root, store, archive, lock, trust, signature, grant_sha256, approve)


@app.command("import")
def import_bundle(
    archive: Path,
    lock: Lock,
    trust: Trust,
    store: Store,
    grant_sha256: Grant,
    signature: Annotated[Path, typer.Option("--signature")],
    root: ProjectRoot = Path("."),
    approve: Approve = None,
) -> None:
    """Verify an origin-signed transfer and stage its inert definition closure."""
    _transfer("import", root, store, archive, lock, trust, signature, grant_sha256, approve)
