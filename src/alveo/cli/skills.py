"""Private, signed Skill and Power promotion commands."""

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Annotated, get_args

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.cli.learning_candidates import Pin, Store, _service
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel
from alveo.learning.experience import ExperienceJournal
from alveo.learning.promotion import (
    Action,
    Command,
    Evidence,
    Observation,
    PromotionAuthority,
    PromotionJournal,
    binding,
)
from alveo.security.intake import _read_file

app = typer.Typer(
    no_args_is_help=True, help="Review and withdraw exact private procedure releases."
)
PolicyPin = Annotated[
    str, typer.Option("--promotion-sha256", help="Owner-reviewed promotion authority file digest.")
]
Packet = Annotated[
    Path | None, typer.Option("--evidence", help="Exact grader evidence packet for evaluation.")
]
_FILE = "promotion-authority.json"
_ERRORS = (ValueError, TypeError, OSError, sqlite3.Error, RecursionError)


def _parsed[T: ConfigModel](raw: bytes, model: type[T]) -> T:
    return model.model_validate_json(json.dumps(decode_document(raw, as_json=True)))


def _journal(root: Path, store: Path, pin: str, promotion_pin: str) -> PromotionJournal:
    feed = ExperienceJournal(root, store)

    def load() -> PromotionAuthority:
        raw = _read_file(feed._store.location[0] / _FILE, 65536, trusted=True)
        if hashlib.sha256(raw).hexdigest() != promotion_pin:
            raise ValueError("The promotion authority pin changed.")
        return _parsed(raw, PromotionAuthority)

    return PromotionJournal(_service(feed, pin), load)


def _evidence(path: Path | None) -> Evidence | None:
    return _parsed(_read_file(path, 1024 * 1024), Evidence) if path else None


@app.command("authority-context")
def authority_context(store: Store, root: ProjectRoot = Path(".")) -> None:
    """Show the registration binding and independent signer document schema."""
    try:
        feed = ExperienceJournal(root, store)
        feed._require_consent()
        scope = binding(feed)
        scope["scope"] = {"tenant_id": feed.scope.tenant_id, "project_id": feed.scope.project_id}
    except _ERRORS:
        fail(ValueError("An owner-registered project and its private journal are required."))
    emit({"filename": _FILE, "binding": scope, "schema": PromotionAuthority.model_json_schema()})


@app.command()
def inspect(
    receipt: str,
    store: Store,
    authority_sha256: Pin,
    promotion_sha256: PolicyPin,
    root: ProjectRoot = Path("."),
) -> None:
    """Inspect local release state with current owner authority and candidate rights."""
    try:
        result = _journal(root, store, authority_sha256, promotion_sha256).inspect(receipt)
    except _ERRORS:
        fail(ValueError("The private release or its current authority could not be verified."))
    emit(result.model_dump(mode="json"))


@app.command()
def preview(
    receipt: str,
    action: str,
    expires_at: int,
    store: Store,
    authority_sha256: Pin,
    promotion_sha256: PolicyPin,
    root: ProjectRoot = Path("."),
    evidence: Packet = None,
    observation: Annotated[str | None, typer.Option("--observation")] = None,
) -> None:
    """Print the exact UTF-8 bytes to review, sign externally and supply to apply."""
    from typing import cast

    if action not in get_args(Action.__value__) or (
        observation is not None and observation not in get_args(Observation.__value__)
    ):
        fail(ValueError("Select a documented promotion action and monitoring outcome."))
    try:
        journal = _journal(root, store, authority_sha256, promotion_sha256)
        result = journal.preview(
            receipt,
            cast("Action", action),
            expires_at,
            _evidence(evidence),
            cast("Observation | None", observation),
        )
    except _ERRORS:
        fail(
            ValueError(
                "The requested private transition, evidence or authority could not be verified."
            )
        )
    typer.echo(result.signing_bytes().decode("ascii"), nl=False)


@app.command()
def apply(
    command: Path,
    signature: Path,
    store: Store,
    authority_sha256: Pin,
    promotion_sha256: PolicyPin,
    root: ProjectRoot = Path("."),
    evidence: Packet = None,
) -> None:
    """Apply one preview with its detached 64-byte Ed25519 signature."""
    try:
        journal = _journal(root, store, authority_sha256, promotion_sha256)
        raw = _read_file(command, 8192)
        parsed = _parsed(raw, Command)
        if raw != parsed.signing_bytes():
            raise ValueError("The signed input differs from canonical preview bytes.")
        result = journal.apply(parsed, _read_file(signature, 64), _evidence(evidence))
    except _ERRORS:
        fail(
            ValueError(
                "The signed private transition or its current authorization could not be verified."
            )
        )
    emit(result.model_dump(mode="json"))
