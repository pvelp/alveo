"""Local effect claims and reconciliation for already-qualified effect adapters."""

import fcntl
import hashlib
import json
import os
import re
from collections.abc import Callable
from contextlib import nullcontext, suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, StringConstraints, TypeAdapter, ValidationError

from alveo.bootstrap.discovery import _directory, _read, _safe_relative
from alveo.bootstrap.project import _lock_project
from alveo.config.models import ConfigModel
from alveo.orchestration.events import HookError, HookJournal
from alveo.orchestration.packages import PackageError, require_admissible_package
from alveo.orchestration.scheduler import LeaseToken, TaskPhase, TaskState, project_task
from alveo.security.approvals import (
    ApprovalError,
    ApprovalGrant,
    ApprovalLedger,
    EffectAuthority,
    EffectIntent,
    _effect_id,
    _project_scope,
    _recorded_payload,
    _utc,
)
from alveo.security.audit import AuditError, bind_effect_audit, verify_effect_audit
from alveo.security.authority import AuthorityRole, authorize_action
from alveo.security.policy import Action, Disposition, PolicyScope, Principal, Resource
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    IdempotencyConflict,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StorageError,
    StoredEvent,
    WriteDeadlineExceeded,
    owner_storage_location,
)
from alveo.storage._atomic import rename_no_replace

type _Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type _Reference = Annotated[str, StringConstraints(min_length=1)]
_CLAIM = "effect.dispatch-claimed"
_UNKNOWN = "effect.dispatch-unknown"
_NOT_APPLIED = "effect.not-applied"
_CONSUMED = "effect.consumed"
_RETIRED = "effect.retired-prepared"
_TRANSITIONS = frozenset({_CLAIM, _UNKNOWN, _NOT_APPLIED, _CONSUMED, _RETIRED})
_CAS_ATTEMPTS = 4
_INTENT = TypeAdapter(EffectIntent)
_LOCAL_FILE_REPLACE = Action(capability="local-file", operation="replace")
_LOCAL_FILE_LIMIT = 1024 * 1024


class EffectError(ValueError):
    """The effect transition is unavailable under the committed state or authority."""


class EffectPhase(StrEnum):
    PREPARED = "prepared"
    RETIRED = "retired"
    CLAIMED = "claimed"
    UNKNOWN = "unknown"
    NOT_APPLIED = "not-applied"
    APPLIED = "applied"


class ReceiverOutcome(StrEnum):
    APPLIED = "applied"
    NOT_APPLIED = "not-applied"


class DispatchBinding(ConfigModel):
    lease: LeaseToken
    admission_digest: _Digest
    max_attempts: Annotated[int, Field(gt=0, le=32)] = 2

    @property
    def context_revision(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def payload(self) -> dict[str, JsonValue]:
        data: dict[str, JsonValue] = self.model_dump(mode="json")
        return data


@dataclass(frozen=True, slots=True)
class LocalFilePlan:
    """Content and receiver identity observed before a local replacement is approved."""

    scope: ProjectScope
    root: Path
    path: PurePosixPath
    root_identity: tuple[int, int]
    parent_identity: tuple[int, int]
    preimage: str | None
    postimage: str

    @classmethod
    def capture(
        cls, scope: ProjectScope, root: Path, path: str, replacement: bytes
    ) -> "LocalFilePlan":
        if not isinstance(replacement, bytes) or len(replacement) > _LOCAL_FILE_LIMIT:
            raise EffectError("The replacement requires bounded file contents.")
        plan = cls._current(scope, root, path, hashlib.sha256(replacement).hexdigest())
        if plan.preimage == plan.postimage:
            raise EffectError("The replacement matches the current file.")
        return plan

    @classmethod
    def recover(
        cls, intent: EffectIntent, binding: DispatchBinding, root: Path, path: str
    ) -> "LocalFilePlan":
        """Recover from the durable intent and independently selected receiver path."""
        current = cls._current(binding.lease.scope, root, path, intent.payload_digest)
        version = intent.scope.resource.version
        plan = replace(current, preimage=None if version == "absent" else version)
        _match_local_plan(intent, binding, plan)
        return plan

    @classmethod
    def _current(
        cls, scope: ProjectScope, root: Path, path: str, postimage: str
    ) -> "LocalFilePlan":
        try:
            relative = _safe_relative(path)
            if relative.as_posix() != path or not path.isprintable() or len(path) > 1024:
                raise ValueError("Invalid local file path")
            directory, identity = owner_storage_location(root)
        except (OSError, StorageError, ValueError) as exc:
            raise EffectError("Cannot safely identify the local file receiver.") from exc
        parent, preimage = _read_local_file(directory, relative, identity)
        return cls(scope, directory, relative, identity, parent, preimage, postimage)

    @property
    def resource_id(self) -> str:
        return f"file-{_digest_json([str(self.root), str(self.path)])}"

    @property
    def target_account(self) -> str:
        return f"local-{_digest_json([str(self.root), self.root_identity])}"

    def intent(
        self, effect_key: str, binding: DispatchBinding, *, audience: str, policy_revision: str
    ) -> EffectIntent:
        if self.scope != binding.lease.scope:
            raise EffectError("The file plan is outside the work package scope.")
        resource = Resource(
            tenant_id=self.scope.tenant_id,
            project_id=self.scope.project_id,
            object_id=self.resource_id,
            version=self.preimage or "absent",
            audience=audience,
        )
        return EffectIntent(
            scope=PolicyScope(binding.lease.worker, resource, _LOCAL_FILE_REPLACE),
            effect_key=effect_key,
            target_account=self.target_account,
            payload_digest=self.postimage,
            preview_digest=_digest_json(
                [
                    self.resource_id,
                    self.target_account,
                    self.parent_identity,
                    self.preimage,
                    self.postimage,
                ]
            ),
            context_revision=binding.context_revision,
            policy_revision=policy_revision,
        )

    def _observe(self) -> str | None:
        _, digest = _read_local_file(self.root, self.path, self.root_identity, self.parent_identity)
        return digest


def _digest_json(data: object) -> str:
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def _read_local_file(
    root: Path,
    path: PurePosixPath,
    root_identity: tuple[int, int],
    parent_identity: tuple[int, int] | None = None,
) -> tuple[tuple[int, int], str | None]:
    try:
        if not root.is_absolute() or _safe_relative(path.as_posix()) != path:
            raise ValueError("Invalid receiver path")
        with _directory(None, root.parts[1:]) as root_fd:
            details = os.fstat(root_fd)
            if (
                (details.st_dev, details.st_ino) != root_identity
                or details.st_uid != os.geteuid()
                or details.st_mode & 0o077
            ):
                raise ValueError("Receiver root changed")
            with _directory(root_fd, path.parent.parts) as parent_fd:
                details = os.fstat(parent_fd)
                identity = (details.st_dev, details.st_ino)
                if parent_identity is not None and identity != parent_identity:
                    raise ValueError("Receiver parent changed")
                try:
                    before = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
                except FileNotFoundError:
                    return identity, None
                data = _read(parent_fd, PurePosixPath(path.name), _LOCAL_FILE_LIMIT)
                after = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
                if (before.st_dev, before.st_ino, before.st_ctime_ns, before.st_mtime_ns) != (
                    after.st_dev,
                    after.st_ino,
                    after.st_ctime_ns,
                    after.st_mtime_ns,
                ):
                    raise ValueError("Receiver file changed while being read")
                return identity, hashlib.sha256(data).hexdigest()
    except (OSError, ValueError) as exc:
        raise EffectError("Cannot safely read the approved local file receiver.") from exc


class ReceiverEvidence(ConfigModel):
    """A trusted observer's reference to evidence verified at the receiver boundary."""

    claim_id: _Reference
    effect_key: _Reference
    target_account: _Reference
    payload_digest: _Digest
    outcome: ReceiverOutcome
    evidence_ref: _Reference
    evidence_digest: _Digest
    observed_version: _Reference
    late_delivery_fenced_ref: _Reference | None = None


@dataclass(frozen=True, slots=True)
class OutcomeReceiver:
    """Trusted adapter selected by the host from independently qualified code.

    The qualification binds the adapter revision and authenticated receiver.
    send must forward the stable effect key and expected resource version.
    lookup must verify receiver evidence, returning None for any missing result.
    """

    target_account: str
    resource: Resource
    action: Action
    qualification_digest: str
    send: Callable[[EffectIntent, str, bytes], None]
    lookup: Callable[[EffectIntent, str], ReceiverEvidence | None]

    def preview_digest(self, payload: bytes) -> str:
        return self._preview(hashlib.sha256(payload).hexdigest())

    def _preview(self, digest: str) -> str:
        return _digest_json(
            [
                "outcome-lookup-v1",
                self.target_account,
                asdict(self.resource),
                asdict(self.action),
                self.qualification_digest,
                digest,
            ]
        )

    def require_match(self, intent: EffectIntent) -> None:
        if (
            self.action == _LOCAL_FILE_REPLACE
            or self.action != intent.scope.action
            or self.resource != intent.scope.resource
            or self.target_account != intent.target_account
            or not callable(self.lookup)
            or not re.fullmatch("[a-f0-9]{64}", self.qualification_digest)
            or self._preview(intent.payload_digest) != intent.preview_digest
        ):
            raise EffectError("The reviewed receiver and its qualified lookup are required.")


@dataclass(frozen=True, slots=True)
class DispatchClaim:
    event: StoredEvent
    attempt: int
    claimed_at: datetime

    @property
    def claim_id(self) -> str:
        return self.event.event_id


@dataclass(frozen=True, slots=True)
class EffectState:
    binding: DispatchBinding
    reservation: StoredEvent
    phase: EffectPhase
    latest: StoredEvent
    claim: DispatchClaim | None = None
    observation: ReceiverEvidence | None = None
    transition_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class LocalFileReconciliation:
    disposition: Literal["postimage", "preimage", "awaiting-fence", "conflict"]
    state: EffectState
    observed_digest: str | None


@dataclass(frozen=True, slots=True)
class LocalFileHandoff:
    """Proposed bytes for an editor-controlled file. No write or completion authority."""

    state: EffectState
    plan: LocalFilePlan
    replacement: bytes = field(repr=False)

    def apply_to(self, preimage: bytes) -> bytes:
        if (
            len(preimage) > _LOCAL_FILE_LIMIT
            or hashlib.sha256(preimage).hexdigest() != self.plan.preimage
            or hashlib.sha256(self.replacement).hexdigest() != self.plan.postimage
        ):
            raise EffectError("The reviewed file handoff no longer matches.")
        return self.replacement


def _publish_absent(
    plan: LocalFilePlan, data: bytes, store: LocalEventStore, claim: DispatchClaim
) -> str:
    """Stage privately under a pinned directory and atomically require absence."""
    try:
        with _directory(None, (*plan.root.parts[1:], *plan.path.parent.parts)) as fd:
            info = os.fstat(fd)
            if (
                (info.st_dev, info.st_ino) != plan.parent_identity
                or info.st_uid != os.geteuid()
                or info.st_mode & 0o022
            ):
                raise EffectError("The file receiver directory changed or allows other writers.")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            stage = f".effect-{uuid4().hex}.tmp"
            writer = os.open(
                stage, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd
            )
            with os.fdopen(writer, "wb") as stream:
                try:
                    stream.write(data)
                    stream.flush()
                    os.fsync(writer)
                    staged = os.fstat(writer)
                    entry = os.stat(stage, dir_fd=fd, follow_symlinks=False)
                    if (
                        not os.path.samestat(entry, staged)
                        or _read(fd, PurePosixPath(stage), _LOCAL_FILE_LIMIT) != data
                        or plan._observe() is not None
                        or store.head_sequence(plan.scope) != claim.event.sequence
                    ):
                        raise EffectError("The staged file, preimage or authorization changed.")
                    rename_no_replace(fd, stage, fd, plan.path.name)
                    os.fsync(fd)
                    target = os.stat(plan.path.name, dir_fd=fd, follow_symlinks=False)
                    if not os.path.samestat(staged, target) or plan._observe() != plan.postimage:
                        raise EffectError("The published file cannot be verified.")
                    return _digest_json([claim.claim_id, staged.st_dev, staged.st_ino])
                finally:
                    with suppress(FileNotFoundError):
                        entry = os.stat(stage, dir_fd=fd, follow_symlinks=False)
                        if os.path.samestat(entry, os.fstat(writer)):
                            os.unlink(stage, dir_fd=fd)
    except (OSError, ValueError) as exc:
        raise EffectError("Local publication needs reconciliation.") from exc


class EffectJournal:
    """Coordinate atomic local claims and record receiver observations.

    A claim represents possible delivery until proven otherwise. The trusted
    caller supplies live authority and separately verified receiver evidence.
    """

    def __init__(self, journal: LocalEventStore) -> None:
        self._journal = journal
        self._approvals = ApprovalLedger(journal)

    def inspect(self, intent: EffectIntent) -> EffectState | None:
        """Read committed state for a caller authorized to inspect the exact intent."""
        return self._project(intent, self._journal.head_sequence(_project_scope(intent)))

    def has_unresolved_claim(self, lease: LeaseToken) -> bool:
        """Check committed effect states for one exact lease independently of cleanup claims."""
        head = self._journal.head_sequence(lease.scope)
        cursor = 0
        expected = lease.model_dump(mode="json")
        while cursor < head:
            rows = self._journal.read_events(lease.scope, after_sequence=cursor)
            if not rows:
                break
            for event in rows:
                if event.sequence > head:
                    return False
                if event.kind != "effect.reserved":
                    continue
                payload = _recorded_payload(event)
                binding = payload.get("dispatch_binding")
                if not isinstance(binding, dict) or binding.get("lease") != expected:
                    continue
                try:
                    intent = _INTENT.validate_json(json.dumps(payload.get("intent")))
                except ValidationError as exc:
                    raise EffectError("A reservation contains an invalid effect intent.") from exc
                if _project_scope(intent) != lease.scope:
                    raise EffectError("A reservation names a different project scope.")
                state = self._project(intent, head)
                if state is None:
                    raise EffectError("A current effect reservation is missing.")
                if state.phase in (EffectPhase.CLAIMED, EffectPhase.UNKNOWN):
                    return True
            cursor = rows[-1].sequence
        return False

    def stage(
        self,
        intent: EffectIntent,
        binding: DispatchBinding,
        authenticated: Principal,
        grant: ApprovalGrant,
        *,
        authority: EffectAuthority,
        now: datetime,
    ) -> EffectState:
        """Reserve the approval and record exact intent and admission together."""
        try:
            binding = DispatchBinding.model_validate_json(binding.model_dump_json())
        except ValidationError as exc:
            raise EffectError("The reviewed dispatch binding is invalid.") from exc
        _require_binding(intent, binding, authenticated)
        now = _instant(now)

        def verify_dispatch() -> None:
            self._require_live_lease(binding, now)

        try:
            self._approvals.authorize_effect(
                intent,
                authenticated,
                grant,
                authority=authority,
                now=now,
                dispatch_binding=binding.payload(),
                verify_dispatch=verify_dispatch,
            )
        except ApprovalError as exc:
            raise EffectError(str(exc)) from exc
        state = self.inspect(intent)
        if state is None:
            raise EffectError("The approved effect intent was not recorded.")
        return state

    def claim(
        self,
        intent: EffectIntent,
        binding: DispatchBinding,
        authenticated: Principal,
        grant: ApprovalGrant,
        *,
        authority: EffectAuthority,
        now: datetime,
        local_file: LocalFilePlan | None = None,
    ) -> DispatchClaim:
        """Commit a fresh attempt at the same head as live authority and fencing checks."""
        _require_binding(intent, binding, authenticated)
        if intent.scope.action == _LOCAL_FILE_REPLACE and local_file is None:
            raise EffectError("A local replacement requires its approved file plan.")
        if local_file is not None:
            _match_local_plan(intent, binding, local_file)
        now = _instant(now)

        hook_deadline: float | None = None

        def transition(state: EffectState, head: int) -> EventInput:
            nonlocal hook_deadline
            _check_transition_time(state, now)
            if state.phase not in (EffectPhase.PREPARED, EffectPhase.NOT_APPLIED):
                raise EffectError("The effect requires reconciliation or already has a receipt.")
            if state.binding != binding:
                raise EffectError("The dispatch binding differs from the reserved intent.")
            attempt = state.claim.attempt + 1 if state.claim is not None else 1
            if attempt > binding.max_attempts:
                raise EffectError("The reviewed dispatch attempt limit was exhausted.")
            task = self._require_live_lease(binding, now)
            try:
                reserved = self._approvals.check_reserved_effect(
                    intent,
                    authenticated,
                    grant,
                    dispatch_binding=binding.payload(),
                    authority=authority,
                    now=now,
                )
            except ApprovalError as exc:
                raise EffectError(str(exc)) from exc
            if reserved != state.reservation:
                raise EffectError("The dispatch reservation changed during validation.")
            if local_file is not None:
                if local_file.resource_id not in task.package.resources:
                    raise EffectError("The running lease does not hold the file resource.")
                if local_file._observe() != local_file.preimage:
                    raise EffectError("The current file differs from the approved preimage.")
            try:
                frozen = task.package.frozen_inputs
                hooks = HookJournal(
                    self._journal,
                    registration_instance=frozen.registration_instance if frozen else None,
                )
                hook_guard = hooks.guard_effect(
                    state.latest,
                    intent.scope.action,
                    expected_sequence=head,
                    audit_denial=lambda event, previous: self._audit_transition(
                        intent,
                        state,
                        event,
                        recorded_at=verify_effect_audit(previous) if previous is not None else now,
                    ),
                )
            except ConcurrentWrite:
                raise
            except (HookError, StorageError) as exc:
                raise EffectError(str(exc)) from exc
            claim_data: dict[str, JsonValue] = {"attempt": attempt, "at": now.isoformat()}
            hook_deadline = hook_guard.deadline if hook_guard is not None else None
            if hook_guard is not None:
                claim_data["hook_policy"] = hook_guard.policy_revision
            return _event(
                intent,
                state,
                authenticated,
                _CLAIM,
                claim_data,
            )

        initial = project_task(self._journal, binding.lease.scope, binding.lease.package_id)
        frozen = initial.package.frozen_inputs if initial is not None else None
        lock = _lock_project(Path(frozen.root)) if frozen is not None else nullcontext()
        with lock:
            state = self._commit(intent, transition, write_deadline=lambda: hook_deadline)
        assert state.claim is not None
        return state.claim

    def mark_unknown(
        self,
        intent: EffectIntent,
        claim_id: str,
        authenticated: Principal,
        *,
        evidence_ref: str,
        now: datetime,
    ) -> EffectState:
        now = _instant(now)
        if not evidence_ref.strip():
            raise EffectError("An unknown outcome needs an evidence reference.")

        def transition(state: EffectState, _head: int) -> EventInput | None:
            _require_claim(state, claim_id, now)
            if authenticated != state.binding.lease.worker:
                raise EffectError("The uncertainty report is outside the dispatch identity.")
            if state.phase is EffectPhase.UNKNOWN:
                if _recorded_payload(state.latest).get("evidence_ref") != evidence_ref:
                    raise EffectError("Different uncertainty evidence is already recorded.")
                return None
            if state.phase is not EffectPhase.CLAIMED:
                raise EffectError("The claim already has an observed outcome.")
            return _event(
                intent,
                state,
                authenticated,
                _UNKNOWN,
                {"claim_id": claim_id, "evidence_ref": evidence_ref, "at": now.isoformat()},
            )

        return self._commit(intent, transition)

    def retire_legacy_prepared(
        self,
        intent: EffectIntent,
        *,
        binding: DispatchBinding,
        grant: ApprovalGrant,
        coordinator: Principal,
        authority: EffectAuthority,
        now: datetime,
    ) -> EffectState:
        """Close a revoked, never-claimed legacy reservation. Its effect key stays occupied."""
        now = _instant(now)

        def transition(state: EffectState, _head: int) -> EventInput | None:
            if state.binding != binding or state.phase not in (
                EffectPhase.PREPARED,
                EffectPhase.RETIRED,
            ):
                raise EffectError("Retirement requires the exact never-claimed legacy reservation.")
            try:
                revoked = self._approvals.verify_legacy_retirement(
                    intent, grant, state.reservation, coordinator, authority, now
                )
            except ApprovalError as exc:
                raise EffectError(str(exc)) from exc
            if state.phase is EffectPhase.RETIRED:
                return None
            return _event(
                intent,
                state,
                coordinator,
                _RETIRED,
                {"at": now.isoformat(), "revocation_ref": revoked.event_id},
                event_id=_effect_id("retired-prepared", intent),
            )

        return self._commit(intent, transition, legacy_retirement=True)

    def dispatch_remote(
        self,
        intent: EffectIntent,
        binding: DispatchBinding,
        authenticated: Principal,
        grant: ApprovalGrant,
        coordinator: Principal,
        receiver: OutcomeReceiver,
        payload: bytes,
        *,
        authority: EffectAuthority,
        now: datetime,
    ) -> EffectState:
        """Dispatch once. A failed send or lookup leaves the claim unresolved."""
        receiver.require_match(intent)
        _require_observer(intent, coordinator, authority)
        if (
            coordinator == authenticated
            or not callable(receiver.send)
            or not isinstance(payload, bytes)
            or hashlib.sha256(payload).hexdigest() != intent.payload_digest
        ):
            raise EffectError("Dispatch requires independent reconciliation and reviewed bytes.")
        task = self._require_live_lease(binding, _instant(now))
        if receiver.resource.object_id not in task.package.resources:
            raise EffectError("The running lease does not hold the receiver resource.")
        claim = self.claim(intent, binding, authenticated, grant, authority=authority, now=now)
        if self._journal.head_sequence(binding.lease.scope) != claim.event.sequence:
            raise EffectError("Dispatch authority changed after the claim. Reconcile before retry.")
        receiver.send(intent, claim.claim_id, payload)
        return self.reconcile_remote(
            intent, claim.claim_id, coordinator, receiver, authority=authority, now=now
        )

    def reconcile_remote(
        self,
        intent: EffectIntent,
        claim_id: str,
        coordinator: Principal,
        receiver: OutcomeReceiver,
        *,
        authority: EffectAuthority,
        now: datetime,
    ) -> EffectState:
        """Query only the reviewed receiver. Absence never proves nonapplication."""
        receiver.require_match(intent)
        _require_observer(intent, coordinator, authority)
        state = self.inspect(intent)
        if state is None or coordinator == state.binding.lease.worker:
            raise EffectError("Lookup requires an independent coordinator and durable intent.")
        _require_claim(state, claim_id, _instant(now))
        if state.observation is not None:
            return state
        evidence = receiver.lookup(intent, claim_id)
        if evidence is None:
            return state
        if not isinstance(evidence, ReceiverEvidence) or evidence.claim_id != claim_id:
            raise EffectError("The receiver returned evidence for a different claim.")
        return self.record_observation(intent, evidence, coordinator, authority=authority, now=now)

    def record_observation(
        self,
        intent: EffectIntent,
        evidence: ReceiverEvidence,
        reconciler: Principal,
        *,
        authority: EffectAuthority,
        now: datetime,
    ) -> EffectState:
        """Persist a verified receipt independently of the original grant's current status."""
        if intent.scope.action == _LOCAL_FILE_REPLACE:
            raise EffectError("A local file receipt requires the rooted file observer.")
        return self._record_observation(intent, evidence, reconciler, authority=authority, now=now)

    def dispatch_local_file(
        self,
        intent: EffectIntent,
        binding: DispatchBinding,
        authenticated: Principal,
        grant: ApprovalGrant,
        coordinator: Principal,
        plan: LocalFilePlan,
        replacement: bytes,
        *,
        authority: EffectAuthority,
        now: datetime,
    ) -> LocalFileReconciliation | LocalFileHandoff:
        """Publish a new file once. Existing files require a conflict-preserving handoff."""
        _require_observer(intent, coordinator, authority)
        if (
            coordinator == authenticated
            or not isinstance(replacement, bytes)
            or len(replacement) > _LOCAL_FILE_LIMIT
            or hashlib.sha256(replacement).hexdigest() != plan.postimage
        ):
            raise EffectError("Publication requires independent reconciliation and reviewed bytes.")
        claim = self.claim(
            intent, binding, authenticated, grant, authority=authority, now=now, local_file=plan
        )
        if plan.preimage is not None:
            state = self.inspect(intent)
            if (
                state is None
                or state.latest != claim.event
                or plan._observe() != plan.preimage
                or self._journal.head_sequence(binding.lease.scope) != claim.event.sequence
            ):
                raise EffectError("The claim or approved preimage changed before handoff.")
            return LocalFileHandoff(state, plan, replacement)
        reference = _publish_absent(plan, replacement, self._journal, claim)
        return self.reconcile_local_file(
            intent,
            plan,
            claim.claim_id,
            coordinator,
            authority=authority,
            now=now,
            delivery_evidence_ref=reference,
        )

    def reconcile_local_file(
        self,
        intent: EffectIntent,
        plan: LocalFilePlan,
        claim_id: str,
        reconciler: Principal,
        *,
        authority: EffectAuthority,
        now: datetime,
        delivery_evidence_ref: str | None = None,
        late_delivery_fenced_ref: str | None = None,
    ) -> LocalFileReconciliation:
        """Check the file and reconcile with independent evidence held by the coordinator."""
        now = _instant(now)
        _require_observer(intent, reconciler, authority)
        state = self.inspect(intent)
        if state is None:
            raise EffectError("The effect has no reserved intent.")
        _require_claim(state, claim_id, now)
        if reconciler == state.binding.lease.worker:
            raise EffectError("An executor cannot reconcile their own dispatch.")
        _match_local_plan(intent, state.binding, plan)
        digest = plan._observe()
        disposition: Literal["postimage", "preimage"]
        if digest == plan.postimage:
            disposition = "postimage"
            outcome = ReceiverOutcome.APPLIED
            reference = delivery_evidence_ref
        elif digest == plan.preimage:
            if not late_delivery_fenced_ref or not late_delivery_fenced_ref.strip():
                return LocalFileReconciliation("awaiting-fence", state, digest)
            disposition = "preimage"
            outcome = ReceiverOutcome.NOT_APPLIED
            reference = late_delivery_fenced_ref
        else:
            return LocalFileReconciliation("conflict", state, digest)
        if not reference or not reference.strip():
            return LocalFileReconciliation(disposition, state, digest)
        evidence = ReceiverEvidence(
            claim_id=claim_id,
            effect_key=intent.effect_key,
            target_account=intent.target_account,
            payload_digest=intent.payload_digest,
            outcome=outcome,
            evidence_ref=reference,
            evidence_digest=_digest_json([claim_id, intent.preview_digest, digest, reference]),
            observed_version=digest or "absent",
            late_delivery_fenced_ref=reference if outcome is ReceiverOutcome.NOT_APPLIED else None,
        )
        recorded = self._record_observation(
            intent, evidence, reconciler, authority=authority, now=now
        )
        return LocalFileReconciliation(disposition, recorded, digest)

    def _record_observation(
        self,
        intent: EffectIntent,
        evidence: ReceiverEvidence,
        reconciler: Principal,
        *,
        authority: EffectAuthority,
        now: datetime,
    ) -> EffectState:
        now = _instant(now)
        try:
            evidence = ReceiverEvidence.model_validate_json(evidence.model_dump_json())
        except ValidationError as exc:
            raise EffectError("The receiver evidence metadata is invalid.") from exc
        _require_observer(intent, reconciler, authority)
        _match_evidence(intent, evidence)

        def transition(state: EffectState, _head: int) -> EventInput | None:
            _require_claim(state, evidence.claim_id, now)
            if reconciler == state.binding.lease.worker:
                raise EffectError("An executor cannot reconcile their own dispatch.")
            if state.phase in (EffectPhase.APPLIED, EffectPhase.NOT_APPLIED):
                if state.observation != evidence:
                    raise EffectError("A different outcome is already recorded for the claim.")
                return None
            payload: dict[str, JsonValue] = {
                "claim_id": evidence.claim_id,
                "observation": evidence.model_dump(mode="json"),
                "at": now.isoformat(),
            }
            if evidence.outcome is ReceiverOutcome.NOT_APPLIED:
                return _event(intent, state, reconciler, _NOT_APPLIED, payload)

            payload["grant"] = _recorded_payload(state.reservation)["grant"]
            payload["receipt_ref"] = evidence.evidence_ref
            return _event(
                intent,
                state,
                reconciler,
                _CONSUMED,
                payload,
                event_id=_effect_id("consumed", intent),
            )

        return self._commit(intent, transition)

    def _require_live_lease(self, binding: DispatchBinding, now: datetime) -> TaskState:
        token = binding.lease
        task = project_task(self._journal, token.scope, token.package_id)
        if (
            task is None
            or task.phase is not TaskPhase.RUNNING
            or task.lease != token
            or not task.holds_resources
            or task.package.digest != token.package_digest
            or task.package.admission_digest != binding.admission_digest
            or now < task.updated_at
            or task.deadline is None
            or now >= task.deadline
            or task.heartbeat_due_at is None
            or now >= task.heartbeat_due_at
        ):
            raise EffectError("The work package lacks a current running lease for this admission.")
        try:
            require_admissible_package(
                self._journal, task.package, legacy_authorized=task.legacy_admission
            )
        except PackageError as exc:
            raise EffectError(str(exc)) from exc
        return task

    def _commit(
        self,
        intent: EffectIntent,
        transition: Callable[[EffectState, int], EventInput | None],
        *,
        legacy_retirement: bool = False,
        write_deadline: Callable[[], float | None] | None = None,
    ) -> EffectState:
        scope = _project_scope(intent)
        for _ in range(_CAS_ATTEMPTS):
            head = self._journal.head_sequence(scope)
            state = self._project(intent, head, legacy_retirement=legacy_retirement)
            if state is None:
                raise EffectError("The effect is missing a durable intent.")
            try:
                event = transition(state, head)
                if event is None:
                    return state
                event = self._audit_transition(intent, state, event)
                deadline = write_deadline() if write_deadline is not None else None
                if deadline is None:
                    stored = self._journal.append(scope, event, expected_sequence=head)
                else:
                    stored = self._journal.append(
                        scope, event, expected_sequence=head, timeout_seconds=deadline - monotonic()
                    )
                return _advance(intent, state, stored)
            except WriteDeadlineExceeded as exc:
                raise EffectError(
                    "The pre-hook deadline expired before the dispatch claim."
                ) from exc
            except (ConcurrentWrite, IdempotencyConflict):
                continue
            except AuditError as exc:
                raise EffectError(
                    "The effect transition requires a verified audit record."
                ) from exc
        raise EffectError("The journal changed concurrently while recording the effect.")

    def _audit_transition(
        self,
        intent: EffectIntent,
        state: EffectState,
        event: EventInput,
        *,
        recorded_at: datetime | None = None,
    ) -> EventInput:
        scope, package_id = state.binding.lease.scope, state.binding.lease.package_id
        task = project_task(self._journal, scope, package_id)
        frozen = task.package.frozen_inputs if task is not None else None
        approval = _recorded_payload(state.reservation).get("grant")
        if not isinstance(approval, str):
            raise AuditError("The effect lacks a recorded approval reference.")
        observation = event.payload.get("observation")
        evidence: JsonValue
        if event.kind == "hooks.denied":
            evidence = event.correlation_id
        elif isinstance(observation, dict):
            evidence = observation.get("evidence_digest")
        else:
            evidence = event.payload.get("evidence_ref", event.payload.get("revocation_ref"))
        if recorded_at is None:
            at = event.payload.get("at")
            if not isinstance(at, str):
                raise AuditError("The effect lacks a decision timestamp.")
            recorded_at = datetime.fromisoformat(at)
        return bind_effect_audit(
            scope,
            event,
            resource=intent.scope.resource,
            approval_ref=approval,
            evidence_ref=evidence if isinstance(evidence, str) else state.reservation.event_id,
            registration_instance=frozen.registration_instance if frozen is not None else None,
            effect_key=intent.effect_key,
            recorded_at=recorded_at,
        )

    def _project(
        self, intent: EffectIntent, head: int, *, legacy_retirement: bool = False
    ) -> EffectState | None:
        scope = _project_scope(intent)
        reservation = self._journal.get_event(scope, _effect_id("reserved", intent))
        if reservation is None or reservation.sequence > head:
            return None
        payload = _recorded_payload(reservation)
        if (
            reservation.kind != "effect.reserved"
            or payload.get("intent") != asdict(intent)
            or not isinstance(payload.get("grant"), str)
        ):
            raise EffectError("The journal has a different reservation for this effect.")
        try:
            binding = DispatchBinding.model_validate_json(
                json.dumps(payload.get("dispatch_binding"))
            )
        except ValidationError as exc:
            raise EffectError("The effect lacks a supported dispatch binding.") from exc
        _require_binding(intent, binding, intent.scope.principal)
        state = EffectState(binding, reservation, EffectPhase.PREPARED, reservation)
        cursor = reservation.sequence
        inspected = 0
        while cursor < head:
            rows = self._journal.read_events(
                scope,
                after_sequence=cursor,
                correlation_id=intent.effect_key,
            )
            if not rows:
                break
            for row in rows:
                if row.sequence > head:
                    return state
                if legacy_retirement:
                    # Historical extensions may represent a dispatch this version cannot
                    # interpret. Retain the original key pending independent reconciliation.
                    inspected += 1
                    if inspected > 128 and row.kind != _RETIRED:
                        raise EffectError("Legacy effect history exceeds the retirement limit.")
                    if row.kind not in _TRANSITIONS and row.kind not in {
                        "approval.revoked",
                        "approval.issued",
                    }:
                        raise EffectError("Legacy effect history needs independent reconciliation.")
                if row.kind in _TRANSITIONS:
                    state = _advance(intent, state, row)
            cursor = rows[-1].sequence
        return state


def _advance(intent: EffectIntent, state: EffectState, event: StoredEvent) -> EffectState:
    if event.causation_id != state.latest.event_id:
        raise EffectError("The effect transition journal has an invalid causal reference.")
    try:
        verify_effect_audit(event)
    except AuditError as exc:
        raise EffectError(str(exc)) from exc
    payload = _recorded_payload(event)
    recorded_at = payload.get("at")
    if not isinstance(recorded_at, str):
        raise EffectError("The effect transition has no recorded time.")
    try:
        at = _instant(datetime.fromisoformat(recorded_at))
    except ValueError as exc:
        raise EffectError("The effect transition has an invalid recorded time.") from exc
    _check_transition_time(state, at)
    if event.kind == _RETIRED and state.phase is EffectPhase.PREPARED and state.claim is None:
        nonce = _recorded_payload(state.reservation).get("grant")
        if (
            event.event_id != _effect_id("retired-prepared", intent)
            or event.actor_id == state.binding.lease.worker.actor_id
            or payload.get("revocation_ref") != f"approval-revoked-{nonce}"
        ):
            raise EffectError("Invalid legacy retirement binding.")
        return replace(state, phase=EffectPhase.RETIRED, latest=event, transition_at=at)
    if event.kind == _CLAIM and state.phase in (EffectPhase.PREPARED, EffectPhase.NOT_APPLIED):
        attempt = state.claim.attempt + 1 if state.claim is not None else 1
        if (
            type(payload.get("attempt")) is not int
            or payload["attempt"] != attempt
            or event.actor_id != state.binding.lease.worker.actor_id
            or attempt > state.binding.max_attempts
        ):
            raise EffectError("The effect claim has invalid attempt metadata.")
        claim = DispatchClaim(event, attempt, at)
        return replace(
            state,
            phase=EffectPhase.CLAIMED,
            latest=event,
            claim=claim,
            observation=None,
            transition_at=at,
        )
    if state.claim is None or payload.get("claim_id") != state.claim.claim_id:
        raise EffectError("The effect transition does not correspond to its claim.")
    if event.kind == _UNKNOWN and state.phase is EffectPhase.CLAIMED:
        return replace(state, phase=EffectPhase.UNKNOWN, latest=event, transition_at=at)
    if event.kind in (_CONSUMED, _NOT_APPLIED) and state.phase in (
        EffectPhase.CLAIMED,
        EffectPhase.UNKNOWN,
    ):
        try:
            evidence = ReceiverEvidence.model_validate_json(json.dumps(payload.get("observation")))
        except ValidationError as exc:
            raise EffectError("The stored receiver observation is invalid.") from exc
        _match_evidence(intent, evidence)
        if evidence.claim_id != state.claim.claim_id:
            raise EffectError("The recorded observation names a different claim.")
        phase = EffectPhase.APPLIED if event.kind == _CONSUMED else EffectPhase.NOT_APPLIED
        if (phase is EffectPhase.APPLIED) != (evidence.outcome is ReceiverOutcome.APPLIED):
            raise EffectError("The recorded receipt contradicts its effect transition.")
        return replace(state, phase=phase, latest=event, observation=evidence, transition_at=at)
    raise EffectError("The journal contains an invalid effect transition.")


def _event(
    intent: EffectIntent,
    state: EffectState,
    actor: Principal,
    kind: str,
    payload: dict[str, JsonValue],
    *,
    event_id: str | None = None,
) -> EventInput:
    return EventInput(
        event_id=event_id or f"dispatch-{uuid4().hex}",
        actor_id=actor.actor_id,
        kind=kind,
        correlation_id=intent.effect_key,
        causation_id=state.latest.event_id,
        payload=payload,
    )


def _instant(now: datetime) -> datetime:
    try:
        return _utc(now)
    except ApprovalError as exc:
        raise EffectError(str(exc)) from exc


def _require_binding(
    intent: EffectIntent, binding: DispatchBinding, authenticated: Principal
) -> None:
    if (
        binding.context_revision != intent.context_revision
        or binding.lease.scope != _project_scope(intent)
        or binding.lease.worker != authenticated
        or authenticated != intent.scope.principal
    ):
        raise EffectError("The intent and dispatch binding differ in lease, actor, or project.")


def _require_claim(state: EffectState, claim_id: str, now: datetime) -> None:
    if state.claim is None or state.claim.claim_id != claim_id:
        raise EffectError("Receiver evidence does not name the active effect claim.")
    _check_transition_time(state, now)


def _check_transition_time(state: EffectState, now: datetime) -> None:
    if state.transition_at is not None and now < state.transition_at:
        raise EffectError("The transition time predates the latest recorded effect transition.")


def _match_local_plan(intent: EffectIntent, binding: DispatchBinding, plan: LocalFilePlan) -> None:
    reviewed = plan.intent(
        intent.effect_key,
        binding,
        audience=intent.scope.resource.audience,
        policy_revision=intent.policy_revision,
    )
    if reviewed != intent:
        raise EffectError("The file plan differs from the approved replacement intent.")


def _match_evidence(intent: EffectIntent, evidence: ReceiverEvidence) -> None:
    if (evidence.effect_key, evidence.target_account, evidence.payload_digest) != (
        intent.effect_key,
        intent.target_account,
        intent.payload_digest,
    ):
        raise EffectError("Receiver evidence differs from the reserved effect identity.")
    if not evidence.evidence_ref.strip() or not evidence.observed_version.strip():
        raise EffectError("Receiver evidence requires an exact observation and version.")
    if evidence.outcome is ReceiverOutcome.NOT_APPLIED and not (
        evidence.late_delivery_fenced_ref and evidence.late_delivery_fenced_ref.strip()
    ):
        raise EffectError("Proof of nonapplication requires an independent late-delivery fence.")


def _require_observer(
    intent: EffectIntent,
    reconciler: Principal,
    authority: EffectAuthority,
) -> None:
    resource = authority.resource
    target = intent.scope.resource
    if authority.target_account != intent.target_account or (
        resource.tenant_id,
        resource.project_id,
        resource.object_id,
        resource.audience,
    ) != (target.tenant_id, target.project_id, target.object_id, target.audience):
        raise EffectError("Observation authority differs in receiver account, object or audience.")
    action = Action(capability="effect", operation="reconcile")
    decision = authorize_action(
        reconciler,
        PolicyScope(reconciler, resource, action),
        resource,
        action,
        AuthorityRole.COORDINATOR,
        authority.roster,
        authority.policy,
    )
    if decision.disposition is not Disposition.ALLOW:
        raise EffectError("Current policy or role denies effect reconciliation.")
