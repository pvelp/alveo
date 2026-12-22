"""Signed transitions for one owner-local, inert, exact-version procedure release."""

import json
import time
from collections.abc import Callable
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.learning.candidate import CandidateJournal
from alveo.learning.evaluate import (
    ComponentPin,
    EvaluationPlan,
    RunObservation,
    compare,
    paired_summary,
)
from alveo.learning.experience import ExperienceJournal, _digest
from alveo.learning.sanitize import Procedure
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.registry.revocation import require_available
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Principal
from alveo.storage import EventInput, ProjectScope, owner_storage_location

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type Receipt = Annotated[str, StringConstraints(pattern=r"^candidate-[a-f0-9]{64}$")]
type Revision = Annotated[str, StringConstraints(pattern=r"^promotion-[a-f0-9]{64}$")]
type Domain = Literal["alveo.private-promotion.v1", "alveo.private-promotion.v2"]
type Action = Literal[
    "assess", "review", "evaluate", "approve", "promote", "monitor", "rollback", "revoke"
]
type State = Literal[
    "pending-review",
    "assessed",
    "reviewed",
    "evaluated",
    "evaluation-failed",
    "approved",
    "released-private",
    "monitored",
    "rolled-back",
    "revoked",
]
type Observation = Literal["healthy", "withdraw-recommended"]
type Version = Annotated[
    str, StringConstraints(min_length=1, max_length=64, pattern=r"^[0-9A-Za-z.+-]+$")
]


class Signer(ConfigModel):
    actor: StableId
    key: Digest


class PromotionAuthority(ConfigModel):
    schema_version: SchemaV1
    scope: ProjectScope
    registration_instance: Digest
    registration_sha256: Digest
    store_sha256: Digest
    artifact_id: StableId
    kind: Literal["skill", "power"]
    version: Version
    baseline_sha256: Digest
    baseline_skills: Annotated[
        tuple[ComponentPin, ...],
        Field(max_length=16, strict=False, exclude_if=lambda pins: not pins),
    ] = ()
    # Do not add a byte to the signed representation of pre-operator policies.
    review_mode: Literal["service", "operator"] = Field(
        default="service", exclude_if=lambda mode: mode == "service"
    )
    reviewer: Signer
    grader: Signer
    human: Signer
    release: Signer

    @model_validator(mode="after")
    def separate_duties(self) -> Self:
        assignments = (
            (self.reviewer, AuthorityRole.REVIEWER, IdentityKind.SERVICE),
            (self.grader, AuthorityRole.REVIEWER, IdentityKind.SERVICE),
            (self.human, AuthorityRole.HUMAN_APPROVER, IdentityKind.HUMAN),
            (self.release, AuthorityRole.RELEASE, IdentityKind.SERVICE),
        )
        AuthorityRoster(
            tenant_id=self.scope.tenant_id,
            project_id=self.scope.project_id,
            assignments=tuple(
                AuthorityAssignment(
                    Principal(
                        actor_id=s.actor,
                        tenant_id=self.scope.tenant_id,
                        project_id=self.scope.project_id,
                    ),
                    r,
                    k,
                )
                for s, r, k in assignments
            ),
        )
        if len({s.key for s, _, _ in assignments}) != 4:
            raise ValueError("Promotion duties require independently provisioned signing keys.")
        return self

    @property
    def domain(self) -> Domain:
        return (
            "alveo.private-promotion.v2"
            if self.review_mode == "operator"
            else "alveo.private-promotion.v1"
        )

    def signer(self, action: Action) -> Signer:
        transition(self.domain, action)
        if action in ("assess", "monitor") or (
            action == "review" and self.review_mode == "service"
        ):
            return self.reviewer
        if action == "evaluate":
            return self.grader
        if action == "promote":
            return self.release
        return self.human

    @property
    def stream(self) -> str:
        return "learning-promotion-" + _digest(
            [self.registration_instance, self.kind, self.artifact_id, self.version]
        )


def binding(feed: ExperienceJournal) -> dict[str, object]:
    feed._check_registration()
    location = feed._store.location
    if owner_storage_location(location[0]) != location:
        raise ValueError("The journal location changed.")
    return {
        "scope": feed.scope,
        "registration_instance": feed._instance,
        "registration_sha256": feed._consent_sha256,
        "store_sha256": _digest([str(location[0]), location[1]]),
    }


class Evidence(ConfigModel):
    plan: EvaluationPlan
    observations: Annotated[tuple[RunObservation, ...], Field(max_length=2560, strict=False)]


class Command(ConfigModel):
    domain: Domain = "alveo.private-promotion.v1"
    authority_sha256: Digest
    receipt: Receipt
    procedure_sha256: Digest
    previous: Revision | None
    action: Action
    actor: StableId
    expires_at: Annotated[int, Field(ge=1, le=253402300799)]
    evidence_sha256: Digest | None
    observation: Observation | None
    result: State

    def signing_bytes(self) -> bytes:
        return json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode("ascii")


class Record(ConfigModel):
    command: Command
    signature: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{128}$")]

    @property
    def revision(self) -> str:
        return "promotion-" + _digest(self.model_dump(mode="json"))


class Status(ConfigModel):
    receipt: Receipt
    state: State
    revision: Revision | None
    active_sha256: Digest | None


def _verify(command: Command, signer: Signer, signature: bytes) -> None:
    if command.actor != signer.actor:
        raise ValueError("A signature from the assigned authority is required.")
    verify_signature(command.signing_bytes(), signer, signature)


def verify_signature(payload: bytes, signer: Signer, signature: bytes) -> None:
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        raise ValueError(
            "Promotion verification requires the registry installation extra."
        ) from None
    if len(signature) != 64:
        raise ValueError("A signature from the assigned authority is required.")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(signer.key)).verify(signature, payload)
    except (InvalidSignature, ValueError):
        raise ValueError("The assigned authority signature is invalid.") from None


type Transition = tuple[tuple[State, ...], State]
_LEGACY: dict[Action, Transition] = {
    "review": (("pending-review",), "reviewed"),
    "evaluate": (("reviewed",), "evaluated"),
    "approve": (("evaluated",), "approved"),
    "promote": (("approved",), "released-private"),
    "monitor": (("released-private",), "monitored"),
    "rollback": (("released-private", "monitored"), "rolled-back"),
    "revoke": (("reviewed", "evaluated", "approved", "released-private", "monitored"), "revoked"),
}


_OPERATOR: dict[Action, Transition] = {
    "assess": (("pending-review",), "assessed"),
    "evaluate": (("assessed",), "evaluated"),
    "review": (("evaluated",), "approved"),
    "promote": _LEGACY["promote"],
    "monitor": _LEGACY["monitor"],
    "rollback": _LEGACY["rollback"],
    "revoke": (("assessed", "evaluated", "approved", "released-private", "monitored"), "revoked"),
}


def transition(domain: Domain, action: Action) -> Transition:
    """Use one protocol for live checks and historical lifecycle observations."""
    protocols = {"alveo.private-promotion.v1": _LEGACY, "alveo.private-promotion.v2": _OPERATOR}
    try:
        return protocols[domain][action]
    except KeyError:
        raise ValueError("This action is unavailable under the selected review policy.") from None


class PromotionJournal:
    def __init__(self, candidates: CandidateJournal, authority: Callable[[], PromotionAuthority]):
        self.candidates = candidates
        self.feed = candidates._feed
        self.load = authority

    def _authority(self) -> PromotionAuthority:
        policy = self.load()
        if any(getattr(policy, k) != v for k, v in binding(self.feed).items()):
            raise ValueError(
                "Promotion authority belongs to a different project registration or store."
            )
        return policy

    def _history(self, policy: PromotionAuthority) -> list[Record]:
        rows = self.feed._store.read_events(self.feed.scope, correlation_id=policy.stream, limit=9)
        history: list[Record] = []
        pin = _digest(policy.model_dump(mode="json"))
        for row in rows:
            record = Record.model_validate_json(row.payload_json)
            cmd = record.command
            last = history[-1] if history else None
            previous = last.revision if last else None
            previous_state: State = last.command.result if last else "pending-review"
            allowed, result = transition(policy.domain, cmd.action)
            if (
                cmd.domain != policy.domain
                or (cmd.evidence_sha256 is not None) != (cmd.action == "evaluate")
                or (cmd.observation is not None) != (cmd.action == "monitor")
                or row.kind != "learning.private-promotion"
                or row.event_id != record.revision
                or row.actor_id != cmd.actor
                or row.causation_id != (previous or cmd.receipt)
                or cmd.previous != previous
                or cmd.authority_sha256 != pin
                or (
                    last
                    and (
                        last.command.receipt != cmd.receipt
                        or last.command.procedure_sha256 != cmd.procedure_sha256
                    )
                )
                or previous_state not in allowed
                or (
                    cmd.result != result
                    and not (cmd.action == "evaluate" and cmd.result == "evaluation-failed")
                )
            ):
                raise ValueError("The exact signed promotion history could not be verified.")
            _verify(cmd, policy.signer(cmd.action), bytes.fromhex(record.signature))
            history.append(record)
        return history

    def _status(self, receipt: str, history: list[Record]) -> Status:
        if not history:
            return Status(
                receipt=receipt, state="pending-review", revision=None, active_sha256=None
            )
        last = history[-1]
        if last.command.receipt != receipt:
            raise ValueError("This version is bound to another immutable candidate.")
        state = last.command.result
        return Status(
            receipt=receipt,
            state=state,
            revision=last.revision,
            active_sha256=last.command.procedure_sha256
            if state == "released-private"
            or (state == "monitored" and last.command.observation == "healthy")
            else None,
        )

    def _source(self, policy: PromotionAuthority, receipt: str) -> tuple[str, str, Procedure]:
        result = self.candidates._inspect_locked(receipt)
        proc = result.procedure
        if (
            result.status != "pending-review"
            or proc is None
            or (proc.kind, proc.id, proc.version)
            != (policy.kind, policy.artifact_id, policy.version)
        ):
            raise ValueError(
                "An exact sanitized candidate for the approved release slot is required."
            )
        row = self.feed._store.get_event(self.feed.scope, receipt)
        if row is None or row.actor_id in {
            policy.reviewer.actor,
            policy.grader.actor,
            policy.human.actor,
            policy.release.actor,
        }:
            raise ValueError("Promotion signers must be independent of the recorded writer.")
        digest = _digest(proc.model_dump(mode="json"))
        if proc.required_skills:
            registry = RegistryLifecycle(self.feed.root, self.feed._store.location[0])
            require_available(registry, digest, proc.required_skills)
        return digest, row.actor_id, proc

    def inspect(self, receipt: str) -> Status:
        with _lock_project(self.feed.root):
            policy = self._authority()
            status = self._status(receipt, self._history(policy))
            if self._authority() != policy:
                raise ValueError("Promotion authority changed.")
            if status.state not in ("revoked", "rolled-back"):
                self._source(policy, receipt)
            return status

    def _command(
        self,
        policy: PromotionAuthority,
        history: list[Record],
        receipt: str,
        action: Action,
        expires_at: int,
        evidence: Evidence | None,
        observation: Observation | None,
    ) -> Command:
        status = self._status(receipt, history)
        allowed, state = transition(policy.domain, action)
        now = time.time()
        if status.state not in allowed or not now < expires_at <= now + 86400:
            raise ValueError("The requested promotion transition or signing window is unavailable.")
        if (evidence is not None) != (action == "evaluate") or (observation is not None) != (
            action == "monitor"
        ):
            raise ValueError("The transition requires exactly its own evidence.")
        if action in ("revoke", "rollback"):
            digest = history[-1].command.procedure_sha256
        else:
            digest, writer, procedure = self._source(policy, receipt)
            if evidence:
                plan = evidence.plan
                if (
                    plan.candidate.sha256 != digest
                    or plan.candidate.kind != policy.kind
                    or plan.baseline.sha256 != policy.baseline_sha256
                    or plan.candidate.dependencies != procedure.required_skills
                    or plan.baseline.dependencies != policy.baseline_skills
                    or plan.baseline.permissions
                    or plan.baseline.executables
                    or plan.candidate.permissions
                    or plan.candidate.executables
                    or plan.grader_id != policy.grader.actor
                    or plan.candidate_author_id != writer
                    or self.feed.scope not in plan.training_projects
                ):
                    raise ValueError(
                        "Evaluation evidence is outside the authorized artifact or actor binding."
                    )
                if not compare(plan, evidence.observations).passed:
                    state = "evaluation-failed"
        if action == "promote" and history[-1].command.expires_at <= time.time():
            raise ValueError("The human approval expired.")
        if self._authority() != policy:
            raise ValueError("Promotion authority changed.")
        if action not in ("revoke", "rollback") and self._source(policy, receipt)[0] != digest:
            raise ValueError("Candidate authority changed during the transition.")
        return Command(
            domain=policy.domain,
            authority_sha256=_digest(policy.model_dump(mode="json")),
            receipt=receipt,
            procedure_sha256=digest,
            previous=status.revision,
            action=action,
            actor=policy.signer(action).actor,
            expires_at=expires_at,
            evidence_sha256=_digest(evidence.model_dump(mode="json")) if evidence else None,
            observation=observation,
            result=state,
        )

    def review_summary(
        self, receipt: str, expires_at: int, evidence: Evidence
    ) -> dict[str, object]:
        """Display only the comparison bound to the exact command the operator will sign."""
        with _lock_project(self.feed.root):
            policy = self._authority()
            if policy.review_mode != "operator":
                raise ValueError("Final operator review requires an operator policy.")
            history = self._history(policy)
            command = self._command(policy, history, receipt, "review", expires_at, None, None)
            evaluation = history[-1].command
            if evaluation.evidence_sha256 != _digest(evidence.model_dump(mode="json")):
                raise ValueError("The submitted comparison differs from the signed evaluation.")
            result = compare(evidence.plan, evidence.observations)
            digest, _, procedure = self._source(policy, receipt)
            if (
                not result.passed
                or digest != command.procedure_sha256
                or evidence.plan.candidate.sha256 != digest
                or policy.baseline_sha256 != evidence.plan.baseline.sha256
                or self._authority() != policy
            ):
                raise ValueError("The reviewed procedure or its evidence changed.")
            return {
                "operator": policy.human.actor,
                "assessor": policy.reviewer.actor,
                "grader": policy.grader.actor,
                "procedure": procedure.model_dump(mode="json"),
                "procedure_sha256": digest,
                "baseline_sha256": policy.baseline_sha256,
                "evaluation_sha256": evaluation.evidence_sha256,
                "comparison": paired_summary(evidence.plan, result),
                "expires_at": command.expires_at,
                "decision": "approve-private-release",
                "signing_ascii": command.signing_bytes().decode("ascii"),
            }

    def preview(
        self,
        receipt: str,
        action: Action,
        expires_at: int,
        evidence: Evidence | None = None,
        observation: Observation | None = None,
    ) -> Command:
        with _lock_project(self.feed.root):
            policy = self._authority()
            return self._command(
                policy, self._history(policy), receipt, action, expires_at, evidence, observation
            )

    def apply(self, command: Command, signature: bytes, evidence: Evidence | None = None) -> Status:
        with _lock_project(self.feed.root):
            head = self.feed._store.head_sequence(self.feed.scope)
            policy = self._authority()
            _verify(command, policy.signer(command.action), signature)
            history = self._history(policy)
            record = Record(command=command, signature=signature.hex())
            if history and history[-1] == record:
                replay_evidence = _digest(evidence.model_dump(mode="json")) if evidence else None
                if replay_evidence != command.evidence_sha256:
                    raise ValueError("The evidence differs from the signed transition.")
                if self._authority() != policy:
                    raise ValueError("Promotion authority changed.")
                if command.action not in ("rollback", "revoke"):
                    self._source(policy, command.receipt)
                return self._status(command.receipt, history)
            expected = self._command(
                policy,
                history,
                command.receipt,
                command.action,
                command.expires_at,
                evidence,
                command.observation,
            )
            if expected != command:
                raise ValueError("The signed promotion request is stale or differently bound.")
            deadline = command.expires_at
            if command.action == "promote":
                deadline = min(deadline, history[-1].command.expires_at)
            self.feed._store.append(
                self.feed.scope,
                EventInput(
                    event_id=record.revision,
                    actor_id=command.actor,
                    kind="learning.private-promotion",
                    correlation_id=policy.stream,
                    causation_id=command.previous or command.receipt,
                    payload=record.model_dump(mode="json"),
                ),
                expected_sequence=head,
                timeout_seconds=min(5, deadline - time.time()),
            )
            return self._status(command.receipt, [*history, record])
