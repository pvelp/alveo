"""Owner-local, signed selection of an inert Evolution release."""

import fcntl
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from alveo.bootstrap.project import _identity, _project_root
from alveo.config.models import ConfigModel
from alveo.learning.experience import _digest
from alveo.learning.promotion import (
    Digest,
    PromotionAuthority,
    PromotionJournal,
    Signer,
    verify_signature,
)
from alveo.learning.sanitize import Procedure
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.registry.revocation import require_available
from alveo.storage import EventInput, LocalEventStore, ProjectScope


class _Pin(ConfigModel):
    slot_sha256: Digest
    release_sha256: Digest
    procedure_sha256: Digest
    destination: Digest
    owner_sha256: Digest
    expires_at: Annotated[int, Field(ge=1, le=253402300799)]

    def signing_bytes(self) -> bytes:
        return _digest(self.model_dump(mode="json")).encode("ascii")


class Adoption(_Pin):
    domain: Literal["alveo.learning-adoption.v1"] = "alveo.learning-adoption.v1"


class OwnerAdoption(_Pin):
    domain: Literal["alveo.learning-owner-adoption.v1"] = "alveo.learning-owner-adoption.v1"
    source: Digest


def require_owner(policy: PromotionAuthority, owner: Signer, *, same_owner: bool) -> None:
    if same_owner:
        if owner != policy.human:
            raise ValueError("Both registrations must identify the same human approver and key.")
        return
    identities = (policy.human, policy.grader, policy.reviewer, policy.release)
    if any(s.key == owner.key or s.actor == owner.actor for s in identities):
        raise ValueError("The destination requires an independently provisioned signer.")


type Signature = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{128}$")]


class _Selection(ConfigModel):
    pin: Adoption
    export_signature: Signature
    adoption_signature: Signature


class _OwnerSelection(ConfigModel):
    pin: OwnerAdoption
    owner_signature: Signature


class LearningResolver:
    """Trusted coordinator. Only the resolved procedure crosses into project context.

    Resolve the target owner independently of incoming requests. Keep promotion
    records in the source, including all references to experience and evaluation.
    """

    def __init__(
        self,
        source: PromotionJournal,
        target: RegistryLifecycle,
        owner: Callable[[], Signer],
        *,
        same_owner: bool = False,
    ) -> None:
        self.source = source
        self.origin = RegistryLifecycle(source.feed.root, source.feed._store.location[0])
        self.target = target
        self.owner = owner
        self.same_owner = same_owner
        self.scope = ProjectScope(tenant_id="local-learning", project_id=target.scope_id)
        if self.origin.root.samefile(target.root) or self.origin.location[1] == target.location[1]:
            raise ValueError("Selection requires separate project registrations and stores.")

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with _project_root(self.origin.root) as origin, _project_root(self.target.root) as target:
            # Lock the same descriptors we compared, in a stable order even under aliases.
            if _identity(origin) == _identity(target):
                raise ValueError("Selection requires separate project registrations.")
            for fd in sorted((origin, target), key=_identity):
                fcntl.flock(fd, fcntl.LOCK_EX)
            yield

    def _release(self, expiry: int) -> tuple[Adoption | OwnerAdoption, Procedure, Signer, Signer]:
        policy = self.source._authority()
        owner = self.owner()
        require_owner(policy, owner, same_owner=self.same_owner)
        history = self.source._history(policy)
        if not history:
            raise ValueError("No approved release.")
        receipt = history[-1].command.receipt
        digest = self.source._status(receipt, history).active_sha256
        if digest is None:
            raise ValueError("Release unavailable or withdrawn.")
        release = next(row for row in history if row.command.action == "promote")
        if self.source._authority() != policy or self.owner() != owner:
            raise ValueError("The selection authority changed.")
        current, writer, procedure = self.source._source(policy, receipt)
        if current != digest or owner.actor == writer:
            raise ValueError("Selection requires the approved procedure and an independent owner.")
        if not procedure.required_skills:
            # The promotion journal already checks the source registry for Power dependencies.
            require_available(self.origin, digest)
        require_available(self.target, digest, procedure.required_skills)
        if self.source._authority() != policy or self.owner() != owner:
            raise ValueError("The selection authority changed.")
        fields = _Pin(
            slot_sha256=_digest([procedure.kind, procedure.id, procedure.version]),
            release_sha256=_digest(release.model_dump(mode="json")),
            procedure_sha256=digest,
            destination=self.target.scope_id,
            owner_sha256=_digest(owner.model_dump(mode="json")),
            expires_at=expiry,
        )
        pin: Adoption | OwnerAdoption
        if self.same_owner:
            pin = OwnerAdoption(**fields.model_dump(), source=self.origin.scope_id)
        else:
            pin = Adoption(**fields.model_dump())
        return pin, procedure, policy.human, owner

    def preview(self, expires_at: int) -> Adoption | OwnerAdoption:
        with self._locked():
            now = time.time()
            if not now < expires_at <= now + 86400:
                raise ValueError("Select an approval window within one day.")
            return self._release(expires_at)[0]

    def _check(self, selection: _Selection | _OwnerSelection) -> Procedure:
        pin, procedure, human, owner = self._release(selection.pin.expires_at)
        if selection.pin != pin:
            raise ValueError("The release or adoption authority changed.")
        if isinstance(selection, _OwnerSelection):
            verify_signature(pin.signing_bytes(), human, bytes.fromhex(selection.owner_signature))
        else:
            verify_signature(pin.signing_bytes(), human, bytes.fromhex(selection.export_signature))
            verify_signature(
                pin.signing_bytes(), owner, bytes.fromhex(selection.adoption_signature)
            )
        return procedure

    def adopt(self, pin: Adoption, export: bytes, accept: bytes) -> None:
        """Commit a single immutable version pin without replacing any run's locks."""
        self._commit(
            _Selection(pin=pin, export_signature=export.hex(), adoption_signature=accept.hex())
        )

    def adopt_owned(self, pin: OwnerAdoption, signature: bytes) -> None:
        """Accept both sides of this exact pair with one domain-separated owner signature."""
        self._commit(_OwnerSelection(pin=pin, owner_signature=signature.hex()))

    def _commit(self, selection: _Selection | _OwnerSelection) -> None:
        with self._locked():
            pin = selection.pin
            slot = "learning-lock-" + pin.slot_sha256
            self._check(selection)
            now = time.time()
            if not now < pin.expires_at <= now + 86400:
                raise ValueError("The adoption signing window is unavailable.")
            store = LocalEventStore(self.target.location[0], expected_location=self.target.location)
            store.append(
                self.scope,
                EventInput(
                    event_id=slot,
                    actor_id="learning-adoption",
                    kind="learning.adopted",
                    correlation_id=slot,
                    payload=selection.model_dump(mode="json"),
                ),
                timeout_seconds=min(5, pin.expires_at - time.time()),
            )

    def resolve(self, pin: Adoption | OwnerAdoption) -> Procedure:
        """Check withdrawal and all required signatures at every use of a frozen pin."""
        with self._locked():
            slot = "learning-lock-" + pin.slot_sha256
            store = LocalEventStore(
                self.target.location[0], create=False, expected_location=self.target.location
            )
            row = store.get_event(self.scope, slot)
            if (
                row is None
                or row.kind != "learning.adopted"
                or row.actor_id != "learning-adoption"
                or row.correlation_id != slot
            ):
                raise ValueError("No approved local selection.")
            model = _OwnerSelection if self.same_owner else _Selection
            selection = model.model_validate_json(row.payload_json)
            if selection.pin != pin:
                raise ValueError("Select the exact approved pin.")
            return self._check(selection)

    def resolve_for_role(self, pin: Adoption | OwnerAdoption, role: str) -> str:
        """Return only the signed inert instruction for a trusted caller's selected role."""
        from alveo.learning.sanitize import PROFESSIONAL_RULES

        procedure = self.resolve(pin)
        rule = PROFESSIONAL_RULES.get(role)
        if (
            not rule
            or procedure.kind != "skill"
            or procedure.required_skills
            or procedure.patches != (rule,)
        ):
            raise ValueError("Require a reviewed procedure for this profession.")
        return rule
