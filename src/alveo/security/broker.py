"""Coordinator-owned file publication and runtime dispatch under ADR-004."""

import hashlib
import json
import os
import re
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from alveo.bootstrap.discovery import _directory, _read, _safe_relative
from alveo.domain.runtime import CapabilityUnavailable, Invocation, ProfileBinding
from alveo.orchestration.effects import (
    DispatchBinding,
    EffectError,
    EffectJournal,
    LocalFilePlan,
    ReceiverEvidence,
    ReceiverOutcome,
    _require_observer,
)
from alveo.security.approvals import ApprovalGrant, ApprovalLedger, EffectAuthority, EffectIntent
from alveo.security.isolation import (
    ControlReceipt,
    Probe,
    RuntimeReceipt,
    WorkerProfile,
    Workload,
    admit,
)
from alveo.security.policy import Action, PolicyScope, Principal, Resource
from alveo.storage import LocalEventStore, ProjectScope, StorageError, owner_storage_location

if TYPE_CHECKING:
    from alveo.providers.runtimes.process import Parser, ProcessPlan, ProcessResult


@dataclass(frozen=True, slots=True)
class BrokerAuthority:
    """Host-supplied identity and live policy resolver for a previously reserved effect."""

    store: LocalEventStore
    binding: DispatchBinding
    authenticated: Principal
    grant: ApprovalGrant
    coordinator: Principal
    resolve: Callable[[], EffectAuthority]


def relative_file(name: str) -> PurePosixPath:
    """Small portable subset for files under a dedicated worker directory."""
    try:
        path = _safe_relative(name)
    except ValueError:
        raise CapabilityUnavailable("Select a scoped file.") from None
    if (
        path.as_posix() != name
        or len(name) > 1024
        or len(path.parts) > 16
        or any(
            not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,199}", part)
            or part.lower().endswith((".", ".git", ".key", ".pem", ".p12", ".sqlite3", ".sqlite"))
            or part.lower().startswith(("id_rsa", "id_ed25519", "id_ecdsa", "events.sqlite"))
            or part.lower()
            in {
                "hooks",
                "head",
                "config",
                "objects",
                "refs",
                "packed-refs",
                "index",
                "logs",
                "agents.md",
                "claude.md",
                "codeowners",
                "credentials",
                "credentials.json",
                "auth.json",
            }
            for part in path.parts
        )
    ):
        raise CapabilityUnavailable("Control state and ambiguous paths are unavailable.")
    return path


def _separate(a: Path, b: Path) -> None:
    a, b = Path(str(a).casefold()), Path(str(b).casefold())
    if a.is_relative_to(b) or b.is_relative_to(a):
        raise CapabilityUnavailable("Use separate private directories.")


def _check_directory(fd: int) -> None:
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError
    for name in (".git", ".alveo", ".agentfactory", "HEAD", "objects", "refs", "events.sqlite3"):
        try:
            os.stat(name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            continue
        raise ValueError


@dataclass(frozen=True, slots=True)
class BrokerRoot:
    """An owner-provisioned, dedicated private directory outside the worker's control."""

    path: Path
    identity: tuple[int, int]

    @classmethod
    def capture(cls, path: Path) -> "BrokerRoot":
        if (
            not path.is_absolute()
            or path.anchor != "/"
            or Path.home().is_relative_to(path)
            or any(p.startswith(".") or p.lower().endswith(".git") for p in path.parts)
        ):
            raise CapabilityUnavailable("Select a private working directory.")
        try:
            with _directory(None, path.parts[1:]) as fd:
                info = os.fstat(fd)
                selected, identity = owner_storage_location(path)
                if selected != path or (info.st_dev, info.st_ino) != identity:
                    raise ValueError
                _check_directory(fd)
                return cls(selected, identity)
        except (ValueError, OSError, StorageError):
            raise CapabilityUnavailable("Working directory is unsafe or unavailable.") from None

    def check(self) -> None:
        if self.capture(self.path) != self:
            raise CapabilityUnavailable("The working directory changed.")

    def _read(self, name: str) -> bytes:
        path = relative_file(name)
        self.check()
        try:
            with _directory(None, self.path.parts[1:]) as fd:
                info = os.fstat(fd)
                if (info.st_dev, info.st_ino) != self.identity:
                    raise ValueError
                data = _read(fd, path, 65536)
        except (OSError, ValueError):
            raise CapabilityUnavailable("Cannot safely read the selected input.") from None
        self.check()
        return data

    def file_plan(self, scope: ProjectScope, name: str, data: bytes) -> LocalFilePlan:
        path = relative_file(name)
        self.check()
        try:
            with _directory(None, self.path.parts[1:]) as fd:
                # Check every intermediate directory before previewing any file.
                for depth in range(len(path.parts)):
                    with _directory(fd, path.parts[:depth]) as parent:
                        _check_directory(parent)
                        if depth == len(path.parts) - 1:
                            try:
                                os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                            except FileNotFoundError:
                                continue
                            raise ValueError
            plan = LocalFilePlan.capture(scope, self.path, name, data)
        except (ValueError, OSError):
            raise CapabilityUnavailable("Cannot preview the requested file.") from None
        if plan.root_identity != self.identity or plan.preimage is not None:
            raise CapabilityUnavailable("Only a new file under the selected root may be created.")
        return plan

    def publish(self, plan: LocalFilePlan, data: bytes, authorization: BrokerAuthority) -> None:
        """Reuse the lease, grant, preimage, no-replace and receipt path from feature 005."""
        auth = authorization
        _separate(self.path, auth.store.location[0])
        if self.file_plan(auth.binding.lease.scope, str(plan.path), data) != plan:
            raise EffectError("File receiver or approved contents changed.")
        authority = auth.resolve()
        self.check()
        EffectJournal(auth.store).dispatch_local_file(
            auth.grant.intent,
            auth.binding,
            auth.authenticated,
            auth.grant,
            auth.coordinator,
            plan,
            data,
            authority=authority,
            now=datetime.now(UTC),
        )


def _digest(data: object) -> str:
    encoded = json.dumps(data, sort_keys=True, default=sorted, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class ProcessTarget:
    """Installed host selection used for both the owner's preview and final dispatch."""

    root: BrokerRoot
    profile: WorkerProfile
    workload: Workload
    invocation: Invocation
    home: BrokerRoot | None = None

    @property
    def resource_id(self) -> str:
        return "runtime-" + _digest([str(self.root.path), self.root.identity])

    def intent(
        self, plan: "ProcessPlan", binding: DispatchBinding, *, audience: str, policy_revision: str
    ) -> EffectIntent:
        invocation = self.invocation
        scope = invocation.scope
        lease = binding.lease
        observed = self.profile.report.observation
        if (
            observed is None
            or not scope.grant_id
            or observed.executable != plan.executable
            or invocation.context.scope != scope
            or invocation.role.role_id != scope.role_id
            or invocation.work_package_id != lease.package_id
            or scope.worker_id != lease.worker.actor_id
            or (scope.tenant_id, scope.project_id)
            != (lease.scope.tenant_id, lease.scope.project_id)
            or not isinstance(invocation.required_capabilities, frozenset)
        ):
            raise CapabilityUnavailable("Runtime selection differs from the leased invocation.")
        account = _digest(
            [
                self.profile.report.profile_id,
                self.root.identity,
                [str(self.home.path), self.home.identity] if self.home else None,
            ]
        )
        resource = Resource(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            object_id=self.resource_id,
            version=_digest(asdict(observed)),
            audience=audience,
        )
        payload = hashlib.sha256(plan.stdin).hexdigest()
        preview = _digest(
            [
                "process-v1",
                account,
                asdict(resource),
                asdict(invocation),
                self.workload,
                self.profile.boundary,
                asdict(self.profile.host),
                payload,
                plan.args,
                plan.timeout_seconds,
                plan.schema_sha256,
            ]
        )
        return EffectIntent(
            scope=PolicyScope(
                lease.worker, resource, Action(capability="runtime", operation="invoke")
            ),
            effect_key=invocation.invocation_id,
            target_account=account,
            payload_digest=payload,
            preview_digest=preview,
            context_revision=binding.context_revision,
            policy_revision=policy_revision,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ProcessBroker(ProcessTarget):
    authorization: BrokerAuthority
    current: Callable[[], ProfileBinding | None]
    verify: Callable[[Probe], ControlReceipt | None] | None = None
    qualify: Callable[[Probe], RuntimeReceipt | None] | None = None

    def _check(self, plan: "ProcessPlan") -> EffectIntent:
        auth = self.authorization
        approved = auth.grant.intent
        intent = self.intent(
            plan,
            auth.binding,
            audience=approved.scope.resource.audience,
            policy_revision=approved.policy_revision,
        )
        if intent != approved:
            raise EffectError("An exact invocation approval is required.")
        _separate(self.root.path, auth.store.location[0])
        controls = {"immutable-executable", "private-cwd", "process-limits"}
        if "--settings" in plan.flags:
            controls.add("native-api-helper")
        if self.home:
            _separate(self.home.path, self.root.path)
            _separate(self.home.path, auth.store.location[0])
            self.home.check()
            controls.add("native-auth-home")
        decision = admit(
            self.profile,
            self.workload,
            current=self.current(),
            required_controls=frozenset(controls),
            verify=self.verify,
            qualify=self.qualify,
            required_capabilities=self.invocation.required_capabilities,
            required_flags=plan.flags,
        )
        if not decision.admitted or self.current() != self.profile.report.observation:
            raise CapabilityUnavailable("Runtime or enforcement evidence is missing or changed.")
        plan.check(self.root)
        return intent

    def dispatch(
        self, plan: "ProcessPlan", parse: "Parser", cancel: threading.Event | None
    ) -> "ProcessResult":
        from alveo.providers.runtimes.process import ProcessResult, _execute

        intent = self._check(plan)
        auth = self.authorization
        journal = EffectJournal(auth.store)
        authority = auth.resolve()
        _require_observer(intent, auth.coordinator, authority)
        now = datetime.now(UTC)
        task = journal._require_live_lease(auth.binding, now)
        if self.resource_id not in task.package.resources or task.cancel_requested:
            raise EffectError("The live lease must hold the runtime resource.")
        claim = journal.claim(
            intent, auth.binding, auth.authenticated, auth.grant, authority=authority, now=now
        )
        if (
            self._check(plan) != intent
            or auth.resolve() != authority
            or auth.store.head_sequence(auth.binding.lease.scope) != claim.event.sequence
        ):
            raise EffectError("Runtime authority changed after the claim. Reconcile before retry.")
        now = datetime.now(UTC)
        task = journal._require_live_lease(auth.binding, now)
        assert task.deadline and task.heartbeat_due_at
        stop = min(task.deadline, task.heartbeat_due_at, auth.grant.expires_at)
        if stop <= now:
            raise EffectError("The dispatch window expired. Reconcile before retry.")
        result = _execute(
            plan, self.root, parse, cancel, self.home, max_duration=(stop - now).total_seconds()
        )
        if result.termination == "succeeded":
            # A process exit cannot vouch for a still-current assignment or profile.
            try:
                self._check(plan)
                latest = journal._require_live_lease(auth.binding, datetime.now(UTC))
                if latest.cancel_requested or auth.resolve() != authority:
                    raise EffectError("Runtime authority changed.")
                ApprovalLedger(auth.store).check_reserved_effect(
                    intent,
                    auth.authenticated,
                    auth.grant,
                    dispatch_binding=auth.binding.payload(),
                    authority=authority,
                    now=datetime.now(UTC),
                )
            except Exception:
                result = ProcessResult("unknown", result.returncode, "authority-changed")
        if result.termination != "succeeded":
            journal.mark_unknown(
                intent,
                claim.claim_id,
                auth.authenticated,
                evidence_ref="process-" + result.reason,
                now=datetime.now(UTC),
            )
            return result
        evidence = ReceiverEvidence(
            claim_id=claim.claim_id,
            effect_key=intent.effect_key,
            target_account=intent.target_account,
            payload_digest=intent.payload_digest,
            outcome=ReceiverOutcome.APPLIED,
            evidence_ref="process-" + claim.claim_id,
            evidence_digest=_digest(
                [
                    intent.preview_digest,
                    result.returncode,
                    [event.to_dict() for event in result.events],
                ]
            ),
            observed_version=intent.scope.resource.version,
        )
        journal.record_observation(
            intent, evidence, auth.coordinator, authority=auth.resolve(), now=datetime.now(UTC)
        )
        return result
