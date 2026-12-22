"""Read-only local prerequisites for learning transfer. No trust or journal writes."""

from pathlib import Path
from typing import Annotated

import typer

from alveo.bootstrap.project import registered_manifest, registration_status
from alveo.cli._output import ProjectRoot, emit
from alveo.cli.learning_candidates import Store, _Authority, _Binding
from alveo.cli.skills import _ERRORS, _parsed
from alveo.config.models import ConfigModel
from alveo.learning.experience import _digest, _registered_scope
from alveo.learning.promotion import PromotionAuthority, Signer
from alveo.learning.resolution import require_owner
from alveo.security.intake import _read_file
from alveo.storage import owner_storage_location

_PROJECT_FIXES = {
    "source-registration": 'Inspect the source with alveo status --root "$SOURCE".',
    "target-registration": 'Inspect the destination with alveo status --root "$TARGET".',
    "source-store": "Select the source's existing private journal directory with --store.",
    "target-store": "Select the destination's existing private directory with --target-store.",
    "shared-project": "Choose two distinct project registrations.",
    "shared-store": "Choose separate owner-only journal directories.",
    "source-learning": "Confirm the source owner's learning opt-in before continuing.",
}


def _guide(
    blockers: list[str], missing: set[str], policy: PromotionAuthority | None, *, same_owner: bool
) -> None:
    """Render fixed instructions only. Never interpolate caller paths or trust documents."""
    mode = "one owner" if same_owner else "independent owners"
    typer.echo(f"Evolution setup ({mode}). No release checked or transfer authorized.")
    # A wrong project or journal makes any instructions for its trust files unreliable.
    if any(reason in _PROJECT_FIXES for reason in blockers):
        for reason in blockers:
            if reason in _PROJECT_FIXES:
                typer.echo(f"- [{reason}] {_PROJECT_FIXES[reason]}")
        typer.echo("Repeat this check before configuring trust.")
        return
    if blockers:
        owner = (
            "Verify that the destination actor and public key exactly match the source "
            "human approver."
            if same_owner
            else "Verify that the destination actor and public key are independent of "
            "all four source signers."
        )
        source = '--root "$SOURCE" --store "$SOURCE_STORE"'
        candidate = (
            "Review candidate-authority.json in the source journal against "
            f"alveo learning candidate authority-context {source}"
        )
        promotion = (
            "Review promotion-authority.json in the source journal against "
            f"alveo skills authority-context {source}"
        )
        fixes = {
            "candidate-authority.json": candidate,
            "candidate-binding": candidate,
            "candidate-rights": "Check source licenses and preparation permissions with the "
            "source owner. Respect denied rights.",
            "promotion-authority.json": promotion,
            "promotion-binding": promotion,
            "adoption-owner.json": "Check adoption-owner.json in the destination journal. " + owner,
            "same-owner": owner,
            "independent-owner": owner,
        }
        typer.echo(
            "Use separate reviewer, grader, human and release identities and public keys. "
            "Keep private keys outside ALVEO."
        )
        for reason in blockers:
            status = ""
            if reason.endswith(".json"):
                status = "Missing. " if reason in missing else "Invalid or inaccessible. "
            typer.echo(f"- [{reason}] {status}{fixes[reason]}")
        if missing & {"candidate-authority.json", "promotion-authority.json"}:
            typer.echo(
                "For a verified chat lesson, preview incomplete templates with "
                f'alveo learning chat-lessons {source} --setup "$SOURCE_SHA"'
            )
        typer.echo("Repeat this check after correcting the setup.")
        return

    if policy and policy.review_mode == "operator":
        typer.echo("The operator signs the final review after independent assessment and grading.")
    else:
        typer.echo("The service review, grading and human approval remain separate.")
    typer.echo(
        "Preview a privately released version. Set SOURCE, SOURCE_STORE, TARGET and TARGET_STORE "
        "to the checked locations. Independently verify the SHA-256 values for "
        "candidate-authority.json (AUTHORITY), promotion-authority.json (PROMOTION) and "
        "adoption-owner.json (OWNER). Set DEADLINE to a Unix timestamp within the next 24 hours."
    )
    typer.echo(
        'alveo learning transfer --root "$SOURCE" --store "$SOURCE_STORE" '
        '--target "$TARGET" --target-store "$TARGET_STORE" '
        '--authority-sha256 "$AUTHORITY" --promotion-sha256 "$PROMOTION" '
        '--owner-sha256 "$OWNER" --expires-at "$DEADLINE"' + (" --same-owner" if same_owner else "")
    )


def check_transfer(
    store: Store,
    target: Annotated[Path, typer.Option(help="Destination project.")],
    target_store: Annotated[Path, typer.Option(help="Destination journal.")],
    root: ProjectRoot = Path("."),
    same_owner: Annotated[
        bool, typer.Option("--same-owner", help="Check shared human ownership.")
    ] = False,
    guide: Annotated[
        bool, typer.Option("--guide", help="Show the next setup steps instead of JSON.")
    ] = False,
) -> None:
    """Check local setup only. Never open event databases or confer transfer authority."""
    blockers: list[str] = []
    missing: set[str] = set()

    def registration(path: Path, side: str) -> dict[str, object] | None:
        try:
            status = registration_status(path)
            manifest, _, digest = registered_manifest(path)
            if digest != status.get("registration_sha256"):
                raise ValueError("Registration changed.")
            if side == "source" and not (manifest.learning and manifest.learning.enabled):
                blockers.append("source-learning")
            return status
        except _ERRORS:
            blockers.append(f"{side}-registration")
            return None

    def private(path: Path, side: str) -> tuple[Path, tuple[int, int]] | None:
        try:
            return owner_storage_location(path)
        except _ERRORS:
            blockers.append(f"{side}-store")
            return None

    def document[T: ConfigModel](path: Path, model: type[T], limit: int = 65536) -> T | None:
        try:
            return _parsed(_read_file(path, limit, trusted=True), model)
        except _ERRORS as exc:
            if isinstance(exc, FileNotFoundError):
                missing.add(path.name)
            blockers.append(path.name)
            return None

    source = registration(root, "source")
    destination = registration(target, "target")
    origin = private(store, "source")
    recipient = private(target_store, "target")
    if source and destination and source["root"] == destination["root"]:
        blockers.append("shared-project")
    if origin and recipient and origin[1] == recipient[1]:
        blockers.append("shared-store")

    policy = None
    if origin and source and "source-learning" not in blockers:
        binding = _Binding(
            scope=_registered_scope(source),
            registration_instance=str(source["registration_instance"]),
            registration_sha256=str(source["registration_sha256"]),
            store_sha256=_digest([str(origin[0]), origin[1]]),
        )
        candidate = document(origin[0] / "candidate-authority.json", _Authority)
        if candidate:
            if candidate.binding != binding:
                blockers.append("candidate-binding")
            if not candidate.source_rights or "deny" in candidate.prepare.model_dump().values():
                blockers.append("candidate-rights")
        policy = document(origin[0] / "promotion-authority.json", PromotionAuthority)
        if policy and any(getattr(policy, k) != v for k, v in binding):
            blockers.append("promotion-binding")
    if recipient and destination:
        owner = document(recipient[0] / "adoption-owner.json", Signer, 4096)
        if owner and policy:
            try:
                require_owner(policy, owner, same_owner=same_owner)
            except ValueError:
                blockers.append("same-owner" if same_owner else "independent-owner")
    if guide:
        _guide(blockers, missing, policy, same_owner=same_owner)
        return
    emit(
        {
            "state": "blocked" if blockers else "needs-verified-preview",
            "blockers": blockers,
            "authorized": False,
            "release_checked": False,
        }
    )
