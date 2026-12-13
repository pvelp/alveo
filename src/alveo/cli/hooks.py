"""Review declarative hooks in an existing owner-provisioned run journal."""

import hmac
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Annotated

import typer
import yaml

from alveo.bootstrap.project import _lock_project
from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import _read_manifest, decode_document
from alveo.orchestration.events import HookError, HookJournal, HookPolicy
from alveo.orchestration.runs import _Project, _project
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal
from alveo.storage import LocalEventStore, ProjectScope

app = typer.Typer(no_args_is_help=True, help="Review and replay owner-approved journal hooks.")
Store = Annotated[Path, typer.Option("--store", help="Existing private run journal directory.")]


def _local_roles(scope: ProjectScope) -> tuple[Principal, Principal, AuthorityRoster]:
    owner = Principal(
        actor_id="local-hook-owner", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    coordinator = Principal(
        actor_id="local-hook-coordinator", tenant_id=scope.tenant_id, project_id=scope.project_id
    )
    roster = AuthorityRoster(
        tenant_id=scope.tenant_id,
        project_id=scope.project_id,
        assignments=(
            AuthorityAssignment(owner, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
            AuthorityAssignment(coordinator, AuthorityRole.COORDINATOR, IdentityKind.SERVICE),
        ),
    )
    return owner, coordinator, roster


@contextmanager
def _registered(root: Path, store: Path) -> Iterator[tuple[_Project, HookJournal]]:
    canonical_root = root.resolve(strict=True)
    with _lock_project(canonical_root):
        project = _project(canonical_root, provider=None)
        yield (
            project,
            HookJournal(
                LocalEventStore(store, create=False),
                registration_instance=project.registration_instance,
            ),
        )


@app.command()
def configure(
    settings: Path,
    store: Store,
    root: ProjectRoot = Path("."),
    approve_plan: Annotated[str | None, typer.Option("--approve-plan")] = None,
) -> None:
    """Preview hook rules or commit an exact reviewed revision as the local owner."""
    try:
        with _registered(root, store) as (project, journal):
            policy = HookPolicy.model_validate(
                decode_document(
                    _read_manifest(settings), as_json=settings.suffix.lower() == ".json"
                )
            )
            preview = journal.preview(project.scope, policy)
            bound_digest = sha256(
                json.dumps(
                    [project.registration_instance, project.registration_digest, preview["digest"]]
                ).encode()
            ).hexdigest()
            if approve_plan is None:
                emit({**preview, "digest": bound_digest})
                return
            if (
                _project(project.root, provider=project.provider) != project
                or not approve_plan.isascii()
                or not hmac.compare_digest(approve_plan, bound_digest)
            ):
                raise HookError("The project or hook preview changed before approval.")
            owner, _, roster = _local_roles(project.scope)
            revision = journal.configure(
                project.scope, policy, owner, roster, str(preview["digest"])
            )
            journal.attach_project(project.scope, project.registration_digest, revision)
    except (OSError, ValueError, RecursionError, sqlite3.Error, yaml.YAMLError) as exc:
        fail(exc)
    emit({"policy_revision": revision, "status": "configured"})


@app.command()
def status(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Show the committed hook revision and replay checkpoint."""
    try:
        with _registered(root, store) as (project, journal):
            result = journal.status(project.scope)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(asdict(result))


@app.command()
def replay(
    store: Store,
    root: ProjectRoot = Path("."),
    limit: Annotated[int, typer.Option("--limit", min=1, max=64)] = 64,
) -> None:
    """Process a bounded page of committed events as the local owner coordinator."""
    try:
        with _registered(root, store) as (project, journal):
            _, coordinator, roster = _local_roles(project.scope)
            result = journal.replay(project.scope, coordinator, roster, limit=limit)
    except (OSError, ValueError, sqlite3.Error) as exc:
        fail(exc)
    emit(asdict(result))
