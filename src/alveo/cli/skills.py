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
    Path | None,
    typer.Option(
        "--evidence", help="Exact grader evidence for evaluation or a final review summary."
    ),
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
    summary: Annotated[
        bool,
        typer.Option(
            "--summary",
            help="Show the operator review with the signed comparison. Requires --evidence.",
        ),
    ] = False,
) -> None:
    """Print signing bytes or a read-only operator review summary."""
    from typing import cast

    if action not in get_args(Action.__value__) or (
        observation is not None and observation not in get_args(Observation.__value__)
    ):
        fail(ValueError("Select a documented promotion action and monitoring outcome."))
    try:
        journal = _journal(root, store, authority_sha256, promotion_sha256)
        if summary:
            packet = _evidence(evidence)
            if action != "review" or observation is not None or packet is None:
                raise ValueError("Expected review with its evaluation packet.")
            emit(journal.review_summary(receipt, expires_at, packet))
            return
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


@app.command()
def adopt(
    store: Store,
    authority_sha256: Pin,
    promotion_sha256: PolicyPin,
    target: Annotated[Path, typer.Option(help="Destination project checkout.")],
    target_store: Annotated[Path, typer.Option(help="Destination private journal.")],
    owner_sha256: Annotated[
        str,
        typer.Option(
            "--owner-sha256", help="Pin adoption-authority.json in the destination journal."
        ),
    ],
    root: ProjectRoot = Path("."),
    expires_at: Annotated[
        int | None, typer.Option(help="Preview for signing before this Unix time.")
    ] = None,
    selection: Annotated[Path | None, typer.Option(help="Saved adoption preview.")] = None,
    export_signature: Annotated[
        Path | None, typer.Option(help="Source owner's detached signature.")
    ] = None,
    adoption_signature: Annotated[
        Path | None, typer.Option(help="Target owner's detached signature.")
    ] = None,
) -> None:
    """Preview, countersign or resolve a private, non-executable Skill or Power selection."""
    from alveo.learning.promotion import Signer
    from alveo.learning.resolution import Adoption, LearningResolver
    from alveo.registry.lifecycle import RegistryLifecycle

    if (selection is None) == (expires_at is None):
        fail(ValueError("Choose --expires-at for preview or --selection for adoption or lookup."))
    if (export_signature is None) != (adoption_signature is None) or (
        selection is None and export_signature is not None
    ):
        fail(ValueError("Provide both detached signatures with a reviewed selection."))

    try:
        source = _journal(root, store, authority_sha256, promotion_sha256)
        destination = RegistryLifecycle(target, target_store)

        def owner() -> Signer:
            raw = _read_file(
                destination.location[0] / "adoption-authority.json", 4096, trusted=True
            )
            if hashlib.sha256(raw).hexdigest() != owner_sha256:
                raise ValueError("Destination authority changed.")
            return _parsed(raw, Signer)

        resolver = LearningResolver(source, destination, owner)
        if selection is None:
            assert expires_at is not None
            pin = resolver.preview(expires_at)
            emit(
                {
                    "pin": pin.model_dump(mode="json"),
                    "signing_text": pin.signing_bytes().decode("ascii"),
                }
            )
            return
        saved = decode_document(_read_file(selection, 8192), as_json=True)
        if not isinstance(saved, dict) or set(saved) != {"pin", "signing_text"}:
            raise ValueError("Invalid adoption preview.")
        pin = Adoption.model_validate(saved["pin"])
        if saved["signing_text"] != pin.signing_bytes().decode("ascii"):
            raise ValueError("Adoption preview changed.")
        if adoption_signature is not None and export_signature is not None:
            resolver.adopt(
                pin, _read_file(export_signature, 64), _read_file(adoption_signature, 64)
            )
            emit({"status": "adopted", "procedure_sha256": pin.procedure_sha256, "permissions": []})
        else:
            procedure = resolver.resolve(pin)
            emit(
                {
                    "status": "current",
                    "procedure": procedure.model_dump(mode="json"),
                    "permissions": [],
                }
            )
    except _ERRORS:
        fail(ValueError("Cannot verify the private release, current ownership or signatures."))
