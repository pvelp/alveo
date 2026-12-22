"""Local Evolution proposals and signed procedure transfer."""

import hashlib
from pathlib import Path
from typing import Annotated

import typer

from alveo.cli._output import ProjectRoot, emit, fail
from alveo.cli.learning_candidates import Pin, Store, _service
from alveo.cli.skills import _ERRORS, Packet, PolicyPin, _evidence, _journal, _parsed
from alveo.learning.experience import ExperienceJournal
from alveo.learning.improve import propose
from alveo.learning.promotion import Signer
from alveo.learning.resolution import Adoption, LearningResolver, OwnerAdoption
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.security.intake import _read_file


def improve(
    baseline: Path,
    store: Store,
    authority_sha256: Pin,
    root: ProjectRoot = Path("."),
    evidence: Packet = None,
    discover: Annotated[
        bool,
        typer.Option("--discover", help="Include related accepted tasks with reviewed rights."),
    ] = False,
    delivery: Annotated[
        str | None,
        typer.Option("--delivery", help="Suggest lessons for one verified scheduler acceptance."),
    ] = None,
) -> None:
    """Propose a patch version from private feedback. Compare exact grader runs if supplied."""
    try:
        feed = ExperienceJournal(root, store)
        report = propose(
            feed,
            _service(feed, authority_sha256),
            _read_file(baseline, 65536),
            _evidence(evidence),
            discover=discover,
            delivery=delivery,
        )
    except _ERRORS:
        fail(ValueError("Check baseline rights, feedback on reviewed sources and evaluation pins."))
    emit(report)


def transfer(
    store: Store,
    authority_sha256: Pin,
    promotion_sha256: PolicyPin,
    target: Annotated[Path, typer.Option(help="Destination project.")],
    target_store: Annotated[Path, typer.Option(help="Destination journal.")],
    owner_sha256: Annotated[
        str, typer.Option(help="Trusted digest of destination adoption-owner.json.")
    ],
    root: ProjectRoot = Path("."),
    expires_at: Annotated[
        int | None, typer.Option(help="Preview for this Unix deadline within a day.")
    ] = None,
    pin: Annotated[Path | None, typer.Option(help="Exact reviewed adoption pin.")] = None,
    export_signature: Annotated[
        Path | None, typer.Option(help="Detached source signature.")
    ] = None,
    adoption_signature: Annotated[
        Path | None, typer.Option(help="Detached target signature.")
    ] = None,
    same_owner: Annotated[
        bool, typer.Option("--same-owner", help="One human owns both projects.")
    ] = False,
    owner_signature: Annotated[
        Path | None, typer.Option(help="Joint export and acceptance signature for --same-owner.")
    ] = None,
) -> None:
    """Preview, adopt or resolve a private release. Defaults to two independent owners."""
    try:
        if same_owner:
            if export_signature or adoption_signature:
                raise ValueError("Use only a joint owner signature.")
        elif owner_signature or bool(export_signature) != bool(adoption_signature):
            raise ValueError("Independent approvals are required.")
        if (pin is None) == (expires_at is None) or (
            not pin and (owner_signature or export_signature)
        ):
            raise ValueError("Choose exactly one transfer operation.")
        origin = _journal(root, store, authority_sha256, promotion_sha256)
        destination = RegistryLifecycle(target, target_store)

        def signer() -> Signer:
            raw = _read_file(destination.location[0] / "adoption-owner.json", 4096, trusted=True)
            if hashlib.sha256(raw).hexdigest() != owner_sha256:
                raise ValueError("Destination authority changed.")
            return _parsed(raw, Signer)

        resolver = LearningResolver(origin, destination, signer, same_owner=same_owner)
        if expires_at is not None:
            selection = resolver.preview(expires_at)
            emit(
                {
                    "pin": selection.model_dump(mode="json"),
                    "signing_ascii": selection.signing_bytes().decode(),
                    "adopted": False,
                }
            )
            return
        if pin is None:
            raise ValueError("Missing reviewed selection.")
        raw = _read_file(pin, 8192)
        selection = _parsed(raw, OwnerAdoption) if same_owner else _parsed(raw, Adoption)
        if isinstance(selection, OwnerAdoption) and owner_signature:
            resolver.adopt_owned(selection, _read_file(owner_signature, 64))
        elif isinstance(selection, Adoption) and export_signature and adoption_signature:
            resolver.adopt(
                selection, _read_file(export_signature, 64), _read_file(adoption_signature, 64)
            )
        else:
            procedure = resolver.resolve(selection)
            emit(
                {
                    "pin": selection.model_dump(mode="json"),
                    "procedure": procedure.model_dump(mode="json"),
                }
            )
            return
        emit({"adopted": True, "pin": selection.model_dump(mode="json")})
    except _ERRORS:
        fail(
            ValueError(
                "Check project authority, release, deadline, exact pin and required signatures."
            )
        )
