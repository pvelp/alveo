"""Local Evolution proposals and dual-owner procedure transfer."""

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
from alveo.learning.resolution import Adoption, LearningResolver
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
) -> None:
    """Preview a release, adopt with both signatures or resolve a signed selection."""
    try:
        origin = _journal(root, store, authority_sha256, promotion_sha256)
        destination = RegistryLifecycle(target, target_store)

        def signer() -> Signer:
            raw = _read_file(destination.location[0] / "adoption-owner.json", 4096, trusted=True)
            if hashlib.sha256(raw).hexdigest() != owner_sha256:
                raise ValueError("Destination authority changed.")
            return _parsed(raw, Signer)

        resolver = LearningResolver(origin, destination, signer)
        if expires_at is not None and not (pin or export_signature or adoption_signature):
            selection = resolver.preview(expires_at)
            emit(
                {
                    "pin": selection.model_dump(mode="json"),
                    "signing_ascii": selection.signing_bytes().decode(),
                    "adopted": False,
                }
            )
        elif pin and expires_at is None and bool(export_signature) == bool(adoption_signature):
            selection = _parsed(_read_file(pin, 8192), Adoption)
            if export_signature and adoption_signature:
                resolver.adopt(
                    selection, _read_file(export_signature, 64), _read_file(adoption_signature, 64)
                )
                emit({"adopted": True, "pin": selection.model_dump(mode="json")})
            else:
                procedure = resolver.resolve(selection)
                emit(
                    {
                        "pin": selection.model_dump(mode="json"),
                        "procedure": procedure.model_dump(mode="json"),
                    }
                )
        else:
            raise ValueError("Select one operation.")
    except _ERRORS:
        fail(
            ValueError("Check project authority, release, deadline, exact pin and both signatures.")
        )
