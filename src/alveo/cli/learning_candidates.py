"""Owner-local previews and approved private candidate intake."""

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Annotated, Literal

import typer
from pydantic import Field, StringConstraints

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel
from alveo.domain.roles import SchemaV1
from alveo.learning.candidate import CandidateError, CandidateJournal, SourceRights
from alveo.learning.experience import ExperienceJournal, _digest
from alveo.security.intake import _read_file
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyRule,
    PolicyScope,
    Principal,
    Resource,
)
from alveo.storage import ProjectScope, owner_storage_location

app = typer.Typer(no_args_is_help=True, help="Prepare and inspect private Evolution candidates.")
Store = Annotated[Path, typer.Option("--store", help="Existing owner-private project journal.")]
Pin = Annotated[
    str,
    typer.Option(
        "--authority-sha256", help="Exact owner-reviewed SHA-256 of candidate-authority.json."
    ),
]
_FILE = "candidate-authority.json"
_Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Decision = Literal["allow", "deny"]


class _Binding(ConfigModel):
    scope: ProjectScope
    registration_instance: _Digest
    registration_sha256: _Digest
    store_sha256: _Digest


class _Decisions(ConfigModel):
    platform: _Decision
    user_org: _Decision
    project: _Decision
    role: _Decision
    skills_powers: _Decision
    task: _Decision


class _Authority(ConfigModel):
    schema_version: SchemaV1
    binding: _Binding
    prepare: _Decisions
    source_rights: Annotated[tuple[SourceRights, ...], Field(max_length=128, strict=False)]


def _binding(feed: ExperienceJournal) -> _Binding:
    location = feed._store.location
    if owner_storage_location(location[0]) != location:
        raise CandidateError("The selected candidate journal directory changed.")
    return _Binding(
        scope=feed.scope,
        registration_instance=feed._instance,
        registration_sha256=feed._require_consent(),
        store_sha256=_digest([str(location[0]), location[1]]),
    )


def _service(feed: ExperienceJournal, pin: str) -> CandidateJournal:
    if re.fullmatch(r"[a-f0-9]{64}", pin) is None:
        raise CandidateError("An exact SHA-256 for the approved local authority is required.")
    principal = Principal(
        actor_id="local-candidate-owner",
        tenant_id=feed.scope.tenant_id,
        project_id=feed.scope.project_id,
    )

    def load() -> _Authority:
        binding = _binding(feed)
        try:
            raw = _read_file(feed._store.location[0] / _FILE, 64 * 1024, trusted=True)
        except (ValueError, OSError):
            raise CandidateError(
                "The owner-provisioned candidate authority is unavailable."
            ) from None
        if hashlib.sha256(raw).hexdigest() != pin:
            raise CandidateError("The private candidate authority differs from its approved pin.")
        try:
            authority = _Authority.model_validate_json(
                json.dumps(decode_document(raw, as_json=True))
            )
        except (ValueError, RecursionError):
            raise CandidateError("Invalid candidate authority document.") from None
        if binding != authority.binding:
            raise CandidateError("The authority belongs to a different registration or journal.")
        return authority

    def policy() -> PolicyContext:
        authority = load()
        resource = Resource(
            tenant_id=principal.tenant_id,
            project_id=principal.project_id,
            object_id="learning-candidates",
            version=feed._instance,
            audience="private-project",
        )
        scope = PolicyScope(
            principal, resource, Action(capability="learning", operation="prepare-candidate")
        )
        rules = {
            layer: (PolicyRule("owner-candidate-" + layer, scope, Disposition(disposition)),)
            for layer, disposition in authority.prepare.model_dump().items()
        }
        return PolicyContext(revision=pin, **rules)

    return CandidateJournal(feed, principal, policy, lambda: load().source_rights)


@app.command("authority-context")
def authority_context(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Show the binding and document schema needed to provision private intake authority."""
    try:
        feed = ExperienceJournal(root, store)
        binding = _binding(feed)
    except (ValueError, OSError, sqlite3.Error):
        fail(CandidateError("A registered, opted-in project and its private journal are required."))
    emit(
        {
            "authority_filename": _FILE,
            "binding": binding.model_dump(mode="json"),
            "schema": _Authority.model_json_schema(),
        }
    )


@app.command()
def prepare(
    candidate: Path,
    store: Store,
    authority_sha256: Pin,
    root: ProjectRoot = Path("."),
    approve: Annotated[
        str | None, typer.Option("--approve", help="Record the exact reviewed receipt ID.")
    ] = None,
) -> None:
    """Preview a bounded proposal or record an exact private review draft."""
    try:
        service = _service(ExperienceJournal(root, store), authority_sha256)
        raw = _read_file(candidate, 65536)
        result = service.preview(raw) if approve is None else service.submit(raw, expected=approve)
    except CandidateError as exc:
        fail(exc)
    except (ValueError, OSError, sqlite3.Error):
        fail(CandidateError("Cannot verify the proposal, consent or its private source."))
    emit(
        {
            **result.model_dump(mode="json"),
            "operation": "preview" if approve is None else "recorded",
        }
    )


@app.command()
def inspect(
    receipt: str, store: Store, authority_sha256: Pin, root: ProjectRoot = Path(".")
) -> None:
    """Inspect one private intake decision using current consent and exact source rights."""
    try:
        result = _service(ExperienceJournal(root, store), authority_sha256).inspect(receipt)
    except CandidateError as exc:
        fail(exc)
    except (ValueError, OSError, sqlite3.Error):
        fail(CandidateError("Cannot verify the receipt, consent or its private source."))
    emit(result.model_dump(mode="json"))
