"""Owner-reviewed declarative hooks over the existing project journal."""

import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Annotated, Self, get_args

from pydantic import Field, StringConstraints, ValidationError, model_validator

from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.orchestration.hook_lifecycle import SOURCES, current_receipt, receipt
from alveo.orchestration.scheduler import TaskEventKind, _Record
from alveo.security.audit import _verified_stamp
from alveo.security.authority import AuthorityRole, AuthorityRoster
from alveo.security.policy import Action, Principal
from alveo.storage import (
    ConcurrentWrite,
    EventInput,
    JsonValue,
    LocalEventStore,
    ProjectScope,
    StoredEvent,
    WriteDeadlineExceeded,
)

_POLICIES = "hooks-policy-v1"
_CONFIGURED = "hooks.configured"
_OBSERVED = "hooks.observed"
_CHECKPOINT = "hooks.checkpoint"
_DENIED = "hooks.denied"
_SYSTEM = "hook-journal"
_MAX_PAGE = 64
_TASK_KINDS = frozenset(get_args(TaskEventKind.__value__))


_ALIASES = {
    "approval.requested": ("team.proposal",),
    "skill.proposed": ("learning.candidate-reviewed-for-intake",),
    "skill.released": ("learning.private-promotion",),
    "tool.before_call": ("effect.dispatch-claimed",),
    "tool.after_call": ("effect.consumed", "effect.not-applied", "effect.dispatch-unknown"),
    "artifact.stale": ("knowledge.stale-queued",),
    "spec.changed": ("knowledge.stale-queued",),
    "file.changed": ("knowledge.stale-queued",),
}


class HookError(ValueError):
    """A hook denied an operation or could not be verified and replayed safely."""


class PreHook(ConfigModel):
    """Deny one exact capability and operation before a dispatch is claimed."""

    id: StableId
    capability: StableId
    operation: StableId


class PostHook(ConfigModel):
    """Record a redacted observation of an exact committed event kind."""

    id: StableId
    kind: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9._-]{0,95}$")]


class HookPolicy(ConfigModel):
    schema_version: SchemaV1
    pre: Annotated[tuple[PreHook, ...], Field(max_length=16, strict=False)] = ()
    post: Annotated[tuple[PostHook, ...], Field(max_length=16, strict=False)] = ()
    timeout_ms: Annotated[int, Field(gt=0, le=30_000)] = 1000
    max_retries: Annotated[int, Field(ge=0, le=5)] = 3
    max_causation: Annotated[int, Field(ge=0, le=64)] = 16

    @model_validator(mode="after")
    def check_policy(self) -> Self:
        ids = [hook.id for hook in self.pre] + [hook.id for hook in self.post]
        if len(set(ids)) != len(ids):
            raise ValueError("Hook IDs must be distinct.")
        if any(hook.kind.startswith("hooks.") for hook in self.post):
            raise ValueError("Hooks cannot subscribe to recursive hook events.")
        return self


@dataclass(frozen=True, slots=True)
class _Configuration:
    event: StoredEvent
    policy: HookPolicy


class _SavedConfiguration(ConfigModel):
    policy: HookPolicy
    previous: str | None
    registration_instance: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = (
        None
    )
    approval_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")] | None = None


class _Position(ConfigModel):
    cursor: Annotated[int, Field(gt=0)]


@dataclass(frozen=True, slots=True)
class HookReplay:
    policy_revision: str | None
    cursor: int
    observed: int = 0
    blocked: int = 0


@dataclass(frozen=True, slots=True)
class HookDispatchGuard:
    policy_revision: str
    deadline: float


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True).encode()).hexdigest()


def _require_role(
    scope: ProjectScope, identity: Principal, roster: AuthorityRoster, role: AuthorityRole
) -> None:
    if (identity.tenant_id, identity.project_id) != (
        scope.tenant_id,
        scope.project_id,
    ) or not roster.has_role(identity, role):
        label = "owner" if role is AuthorityRole.HUMAN_APPROVER else role.value
        raise HookError(f"This hook operation requires the scoped {label}.")


class HookJournal:
    """Replay built-in observations and enforce pre-dispatch vetoes without loading code."""

    def __init__(
        self,
        journal: LocalEventStore,
        *,
        registration_instance: str | None = None,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._journal = journal
        self._clock = clock
        self._registration = registration_instance

    def _active(self, scope: ProjectScope, *, require_bound: bool = False) -> _Configuration | None:
        current = self._journal.latest_event(scope, kind=_CONFIGURED, correlation_id=_POLICIES)
        if current is None:
            return None
        try:
            saved = _SavedConfiguration.model_validate_json(current.payload_json)
        except ValidationError as exc:
            raise HookError("The committed hook policy is invalid.") from exc
        reviewed = str(
            self._review(scope, saved.policy, saved.previous, saved.registration_instance)["digest"]
        )
        revision = reviewed
        if current.schema_version == 2 and saved.approval_sha256 == reviewed:
            revision = _digest([scope.tenant_id, scope.project_id, current.actor_id, reviewed])
        elif current.schema_version != 1 or saved.approval_sha256 is not None:
            raise HookError("The committed hook policy has an invalid approval.")
        if current.event_id != "hook-policy-" + revision or saved.previous != current.causation_id:
            raise HookError("The committed hook policy differs from its reviewed revision.")
        if saved.previous is not None:
            parent = self._journal.get_event(scope, saved.previous)
            if (
                parent is None
                or parent.kind != _CONFIGURED
                or parent.correlation_id != _POLICIES
                or parent.sequence >= current.sequence
            ):
                raise HookError("The committed hook policy has invalid ancestry.")
        if saved.registration_instance != self._registration:
            if self._registration is None or (
                require_bound and saved.registration_instance is None
            ):
                raise HookError("The hook policy requires current registration and owner review.")
            return None
        return _Configuration(current, saved.policy)

    def _review(
        self,
        scope: ProjectScope,
        policy: HookPolicy,
        previous: str | None,
        registration: str | None,
    ) -> dict[str, object]:
        root, identity = self._journal.location
        preview = {
            "scope": [scope.tenant_id, scope.project_id],
            "previous": previous,
            "policy": policy.model_dump(mode="json"),
        }
        if registration is not None:
            preview["registration_instance"] = registration
        return {**preview, "digest": _digest([str(root), identity, preview])}

    def preview(self, scope: ProjectScope, policy: HookPolicy) -> dict[str, object]:
        current = self._active(scope)
        return self._review(
            scope, policy, current.event.event_id if current else None, self._registration
        )

    def configure(
        self,
        scope: ProjectScope,
        policy: HookPolicy,
        authenticated_owner: Principal,
        roster: AuthorityRoster,
        reviewed_digest: str,
    ) -> str:
        _require_role(scope, authenticated_owner, roster, AuthorityRole.HUMAN_APPROVER)
        policy = HookPolicy.model_validate_json(policy.model_dump_json())
        deadline = self._clock() + policy.timeout_ms / 1000
        for _ in range(policy.max_retries + 1):
            self._check_timeout(deadline)
            head = self._journal.head_sequence(scope)
            current = self._active(scope)
            previous = current.event.event_id if current is not None else None
            expected = str(self._review(scope, policy, previous, self._registration)["digest"])
            if not reviewed_digest.isascii() or not hmac.compare_digest(expected, reviewed_digest):
                raise HookError("Owner approval does not match the current hook policy preview.")
            if current is not None and current.policy == policy:
                return current.event.event_id
            if current is not None:
                kinds = self._post_kinds(current.policy)
                if kinds and self._journal.read_events(
                    scope, after_sequence=self._position(current), limit=1, kinds=kinds
                ):
                    raise HookError("Replay the active hook policy before replacing it.")
            revision = _digest(
                [scope.tenant_id, scope.project_id, authenticated_owner.actor_id, expected]
            )
            event = EventInput(
                event_id=f"hook-policy-{revision}",
                schema_version=2,
                actor_id=authenticated_owner.actor_id,
                kind=_CONFIGURED,
                correlation_id=_POLICIES,
                causation_id=previous,
                payload={
                    "policy": policy.model_dump(mode="json"),
                    "previous": previous,
                    "approval_sha256": expected,
                    "registration_instance": self._registration,
                },
            )
            try:
                return self._write(scope, event, deadline, expected_sequence=head).event_id
            except ConcurrentWrite:
                continue
        raise HookError("The hook policy changed during configuration.")

    def attach_project(self, scope: ProjectScope, registration_digest: str, revision: str) -> None:
        """Attach the verified registration to its approved owner journal once."""
        config = self._active(scope, require_bound=True)
        if config is None or config.event.event_id != revision or self._registration is None:
            raise HookError("The approved hook policy changed before attachment.")
        event = receipt(scope, self._registration, "project.attached", registration_digest)
        deadline = self._clock() + config.policy.timeout_ms / 1000
        self._append_current(config, event, deadline)

    def append_memory(self, source: StoredEvent, write: EventInput, head: int) -> None:
        """Guard a single consent-checked experience write at the same journal head."""
        if (
            self._registration is None
            or write.causation_id != source.event_id
            or source.kind != "scheduler.task-state"
            or write.actor_id != "learning-collector"
            or write.kind not in ("experience.recorded", "experience.observation-recorded")
        ):
            raise HookError("A registered memory source is required.")
        notice = receipt(
            source.scope,
            self._registration,
            "memory.before_write",
            _digest([write.event_id, write.kind, write.payload]),
            source.event_id,
        )
        saved = self._journal.append(source.scope, notice, expected_sequence=head)
        if saved.sequence > head + 1:
            raise ConcurrentWrite("The memory source changed before validation.")
        expected = max(head, saved.sequence)
        guard = self.guard_effect(
            saved, Action(capability="memory", operation="write"), expected_sequence=expected
        )
        if guard:
            self._write(source.scope, write, guard.deadline, expected_sequence=expected)
        else:
            self._journal.append(source.scope, write, expected_sequence=expected)

    def guard_effect(
        self,
        source: StoredEvent,
        action: Action,
        *,
        expected_sequence: int | None = None,
        audit_denial: Callable[[EventInput, StoredEvent | None], EventInput] | None = None,
    ) -> HookDispatchGuard | None:
        """Veto before dispatch. The effect caller still commits with its original CAS head."""
        started = self._clock()
        if expected_sequence is None:
            expected_sequence = self._journal.head_sequence(source.scope)
        configured = self._active(source.scope, require_bound=True)
        if configured is None:
            return None
        deadline = started + configured.policy.timeout_ms / 1000
        self._check_timeout(deadline)
        denied = [
            hook.id
            for hook in configured.policy.pre
            if (hook.capability, hook.operation) == (action.capability, action.operation)
        ]
        if not denied:
            self._check_timeout(deadline)
            return HookDispatchGuard(configured.event.event_id, deadline)
        if self._journal.get_event(source.scope, source.event_id) != source:
            raise HookError("The pre-hook could not verify its effect source.")
        event = self._record(
            configured,
            source,
            _DENIED,
            {
                "hooks": list(denied),
                "capability": action.capability,
                "operation": action.operation,
            },
        )
        if audit_denial is not None:
            previous = self._journal.get_event(source.scope, event.event_id)
            # An identical historical denial remains an idempotent veto.
            if previous is None or previous.schema_version != event.schema_version:
                event = audit_denial(event, previous)
        self._write(source.scope, event, deadline, expected_sequence=expected_sequence)
        if self._active(source.scope) != configured:
            raise ConcurrentWrite("The pre-hook policy changed during dispatch validation.")
        raise HookError(f"Dispatch denied by pre-hook {', '.join(denied)}.")

    @staticmethod
    def _record(
        configured: _Configuration, source: StoredEvent, kind: str, data: dict[str, JsonValue]
    ) -> EventInput:
        revision = configured.event.event_id
        return EventInput(
            event_id=f"hook-event-{_digest([revision, source.event_id, kind, data])}",
            actor_id=_SYSTEM,
            kind=kind,
            correlation_id=revision,
            causation_id=source.event_id,
            payload={"source_kind": source.kind, **data},
        )

    def _check_timeout(self, deadline: float) -> None:
        if self._clock() >= deadline:
            raise HookError("Hook operation timed out. Resume from the committed checkpoint.")

    def _write(
        self,
        scope: ProjectScope,
        event: EventInput,
        deadline: float,
        *,
        expected_sequence: int | None = None,
    ) -> StoredEvent:
        try:
            return self._journal.append(
                scope,
                event,
                expected_sequence=expected_sequence,
                timeout_seconds=deadline - self._clock(),
            )
        except WriteDeadlineExceeded as exc:
            raise HookError("Hook write timed out. Resume from the committed checkpoint.") from exc

    @staticmethod
    def _post_kinds(policy: HookPolicy) -> tuple[str, ...]:
        return tuple(
            sorted(
                {
                    source
                    for hook in policy.post
                    for source in (
                        ("scheduler.task-state",)
                        if hook.kind in _TASK_KINDS
                        else _ALIASES.get(hook.kind, (hook.kind,))
                    )
                }
            )
        )

    @staticmethod
    def _transitions(row: StoredEvent, policy: HookPolicy) -> tuple[str, ...]:
        if row.kind == "knowledge.stale-queued":
            from alveo.knowledge.journal import _Queued

            queued = _Queued.model_validate_json(row.payload_json)
            changes = ["artifact.stale"]
            if any(item.changed_count for item in queued.items):
                changes.append("file.changed")
            if any(item.spec_changed for item in queued.items):
                changes.append("spec.changed")
            return tuple(changes)
        if (
            row.kind.startswith("effect.")
            or row.kind == "team.proposal"
            or row.kind.startswith("learning.")
        ):
            return tuple(name for name, kinds in _ALIASES.items() if row.kind in kinds)
        if row.kind != "scheduler.task-state" or not any(
            hook.kind in _TASK_KINDS for hook in policy.post
        ):
            return ()
        try:
            record = _Record.model_validate_json(row.payload_json)
        except ValidationError:
            raise HookError("The committed scheduler transition is invalid.") from None
        if (
            row.schema_version != 1
            or row.correlation_id != "scheduler-v1"
            or record.state.package.scope != row.scope
        ):
            raise HookError("The scheduler transition belongs to a different stream or scope.")
        return (record.transition,) if record.transition else ()

    def _current_source(self, row: StoredEvent) -> bool:
        if self._registration is None:
            return row.kind not in SOURCES and row.kind not in (
                "learning.candidate-reviewed-for-intake",
                "learning.private-promotion",
                "knowledge.stale-queued",
            )
        if row.kind == "knowledge.stale-queued":
            from alveo.knowledge.journal import _ACTOR, _STREAM
            from alveo.knowledge.journal import _digest as knowledge_digest

            key = knowledge_digest(
                [self._registration, row.sequence - 1, json.loads(row.payload_json)]
            )
            return (
                row.actor_id == _ACTOR
                and row.schema_version == 1
                and row.correlation_id == _STREAM
                and row.causation_id is None
                and row.event_id == "knowledge-stale-" + key
            )
        if row.kind in ("learning.candidate-reviewed-for-intake", "learning.private-promotion"):
            from alveo.orchestration.hook_lifecycle import skill_transition

            return skill_transition(self._journal, self._registration, row) is not None
        if row.kind in SOURCES:
            return current_receipt(self._journal, self._registration, row)
        if row.kind in ("run.planned", "run.cancelled"):
            from alveo.orchestration.runs import _receipt

            plan = (
                row
                if row.kind == "run.planned"
                else self._journal.get_event(row.scope, row.correlation_id)
            )
            if plan is None:
                raise HookError("The committed run has no plan.")
            receipt = _receipt(self._journal, plan)
            if row.kind == "run.cancelled" and receipt.get("cancellation_sequence") != row.sequence:
                raise HookError("The committed cancellation differs from its plan.")
            if receipt.get("provider") == "none":
                binding = receipt.get("request_binding")
            elif receipt.get("provider") == "spec-kit":
                binding = receipt.get("feature_binding")
            else:
                return False
            return (
                isinstance(binding, dict)
                and binding.get("registration_instance") == self._registration
            )
        if row.kind == "scheduler.task-state":
            record = _Record.model_validate_json(row.payload_json)
            frozen = record.state.package.frozen_inputs
            return (
                row.correlation_id == "scheduler-v1"
                and row.schema_version == 1
                and record.state.package.scope == row.scope
                and frozen is not None
                and frozen.registration_instance == self._registration
            )
        if row.kind.startswith("effect."):
            stamp = _verified_stamp(row)
            return stamp is not None and stamp.registration_instance == self._registration
        return False

    def _position(self, config: _Configuration) -> int:
        event = config.event
        saved = self._journal.latest_event(
            event.scope, kind=_CHECKPOINT, correlation_id=event.event_id
        )
        if saved is None:
            return event.sequence
        try:
            cursor = _Position.model_validate_json(saved.payload_json).cursor
        except ValidationError as exc:
            raise HookError("The hook checkpoint is invalid.") from exc
        source = (
            self._journal.get_event(event.scope, saved.causation_id) if saved.causation_id else None
        )
        if (
            saved.actor_id != _SYSTEM
            or saved.schema_version != 1
            or saved.event_id != "hook-checkpoint-" + _digest([event.event_id, cursor])
            or source is None
            or source.sequence != cursor
            or source.kind not in self._post_kinds(config.policy)
            or not event.sequence < cursor < saved.sequence
        ):
            raise HookError("The hook checkpoint has an invalid cursor.")
        return cursor

    def status(self, scope: ProjectScope) -> HookReplay:
        current = self._active(scope, require_bound=True)
        if current is None:
            return HookReplay(None, 0)
        return HookReplay(current.event.event_id, self._position(current))

    def _causation_is_bounded(self, source: StoredEvent, depth: int, deadline: float) -> bool:
        for _ in range(depth):
            if source.causation_id is None:
                return True
            self._check_timeout(deadline)
            parent = self._journal.get_event(source.scope, source.causation_id)
            if (
                parent is None
                or parent.sequence >= source.sequence
                or parent.kind.startswith("hooks.")
            ):
                return False
            source = parent
        return source.causation_id is None

    def _append_current(
        self,
        config: _Configuration,
        event: EventInput,
        deadline: float,
        *,
        cursor: int | None = None,
    ) -> int | None:
        scope = config.event.scope
        for _ in range(config.policy.max_retries + 1):
            self._check_timeout(deadline)
            head = self._journal.head_sequence(scope)
            if self._active(scope) != config:
                raise HookError("The reviewed hook policy changed. Start a new replay.")
            if cursor is not None:
                position = self._position(config)
                if position >= cursor:
                    return position
            try:
                self._write(scope, event, deadline, expected_sequence=head)
                return cursor
            except ConcurrentWrite:
                continue
        raise HookError("Hook replay exceeded its journal retry limit.")

    def replay(
        self,
        scope: ProjectScope,
        authenticated_coordinator: Principal,
        roster: AuthorityRoster,
        *,
        limit: int = _MAX_PAGE,
    ) -> HookReplay:
        _require_role(scope, authenticated_coordinator, roster, AuthorityRole.COORDINATOR)
        if type(limit) is not int or not 1 <= limit <= _MAX_PAGE:
            raise HookError("Hook replay requires a page size between one and 64.")
        started = self._clock()
        config = self._active(scope, require_bound=True)
        if config is None:
            return HookReplay(None, 0)
        deadline = started + config.policy.timeout_ms / 1000
        self._check_timeout(deadline)
        initial = self._position(config)
        kinds = self._post_kinds(config.policy)
        rows = (
            self._journal.read_events(scope, after_sequence=initial, limit=limit, kinds=kinds)
            if kinds
            else ()
        )
        observed = blocked = 0
        for row in rows:
            self._check_timeout(deadline)
            if not self._current_source(row):
                continue
            transitions = self._transitions(row, config.policy)
            bounded = self._causation_is_bounded(row, config.policy.max_causation, deadline)
            for hook in config.policy.post:
                if hook.kind != row.kind and hook.kind not in transitions:
                    continue
                self._append_current(
                    config,
                    self._record(
                        config,
                        row,
                        _OBSERVED,
                        {
                            "hook": hook.id,
                            **({"transition": hook.kind} if hook.kind in transitions else {}),
                            "status": "observed" if bounded else "blocked-causation",
                        },
                    ),
                    deadline,
                )
                observed += int(bounded)
                blocked += int(not bounded)
        position = initial
        if rows:
            last = rows[-1]
            checkpoint = EventInput(
                event_id=f"hook-checkpoint-{_digest([config.event.event_id, last.sequence])}",
                actor_id=_SYSTEM,
                kind=_CHECKPOINT,
                correlation_id=config.event.event_id,
                causation_id=last.event_id,
                payload={"cursor": last.sequence},
            )
            advanced = self._append_current(config, checkpoint, deadline, cursor=last.sequence)
            assert advanced is not None
            position = advanced
        return HookReplay(config.event.event_id, position, observed, blocked)
