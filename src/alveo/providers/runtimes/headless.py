"""Single-invocation runtime port for coordinator-provisioned CLI workers."""

import asyncio
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
from threading import Event, Lock
from typing import TYPE_CHECKING, ClassVar, Literal

from alveo.domain.runtime import (
    CapabilityReport,
    CapabilityUnavailable,
    ContextRef,
    ExecutableIdentity,
    Invocation,
    InvocationRef,
    OperationResult,
    PreparedContext,
    RoleRef,
    RuntimeEvent,
    RuntimeEvidence,
    RuntimeScope,
    ScopeMismatch,
    SessionRef,
    StreamError,
)
from alveo.security.secrets import validate_task_text

from ._proposal import CODE_WIRE_LIMIT, Proposal, proposal
from ._proposal import RESULT_SCHEMA as RESULT_SCHEMA
from ._wire import _MAX_LINE_BYTES, ParsedStream, parse_stream, session_id
from .profiles import runtime_profiles

if TYPE_CHECKING:
    from alveo.orchestration.advisor import ModelRoute
    from alveo.orchestration.teams import WorkerAssignment
    from alveo.security.broker import ProcessBroker
    from alveo.security.isolation import Probe, RuntimeReceipt

    from .process import ProcessPlan

type Translate = Callable[[dict[str, object]], tuple[RuntimeEvent, object]]


class OutputDecoder:
    def __init__(
        self, translate: Translate, expected: str | None, *, code_reply: bool = False
    ) -> None:
        self.proposal: Proposal | None = None
        self.progress: Callable[[RuntimeEvent], None] | None = None
        self._translate = translate
        self._expected = expected
        self._code_reply = code_reply

    def __call__(self, chunks: Iterable[bytes]) -> ParsedStream:
        self.proposal = None
        candidate: object = None

        def translate(row: dict[str, object]) -> RuntimeEvent:
            nonlocal candidate
            event, answer = self._translate(row)
            if event.kind == "started" and self._expected and event.session_id != self._expected:
                raise StreamError("The provider resumed a different session.")
            if answer is not None:
                candidate = answer
            return event

        limit = CODE_WIRE_LIMIT if self._code_reply else _MAX_LINE_BYTES
        parsed = parse_stream(chunks, translate, progress=self.progress, line_limit=limit)
        if parsed.events[-1].kind == "completed":
            self.proposal = proposal(candidate, code_reply=self._code_reply)
        return parsed


@dataclass(frozen=True, slots=True)
class HeadlessGrant:
    """Trusted assignment, resolved independently of worker and provider output."""

    invocation: Invocation
    source: ContextRef
    profile_id: str
    authentication: Literal["native-openai", "openai-api", "anthropic-api"]
    input_sha256: str
    session: SessionRef | None = None
    assignment: "WorkerAssignment | None" = None


class HeadlessAdapter(ABC):
    api_version: ClassVar[Literal[1]] = 1
    provider: ClassVar[str]
    auth_modes: ClassVar[frozenset[str]]

    def __init__(
        self,
        grant: HeadlessGrant,
        *,
        current: Callable[[], HeadlessGrant | None],
        broker: "ProcessBroker",
        prompt: bytes,
    ):
        self._grant = grant
        self._current = current
        self._broker = broker
        self._prompt = prompt
        self._lock = Lock()
        self._cancel = Event()
        self._ref: InvocationRef | None = None
        self._started = False
        self._evidence: RuntimeEvidence | None = None
        self._proposal: Proposal | None = None
        self._closed = False

    @staticmethod
    @abstractmethod
    def plan(
        executable: ExecutableIdentity, prompt: bytes, resume: str | None
    ) -> "ProcessPlan": ...

    @staticmethod
    @abstractmethod
    def decoder(expected: str | None = None) -> OutputDecoder: ...

    @classmethod
    def assignment_plan(
        cls,
        executable: ExecutableIdentity,
        prompt: bytes,
        resume: str | None,
        route: "ModelRoute | None",
    ) -> "ProcessPlan":
        """Build the same exact argument vector for owner review and dispatch."""
        plan = cls.plan(executable, prompt, resume)
        if route is None:
            return plan
        if resume is not None or route.runtime != cls.provider:
            raise CapabilityUnavailable("A routed model requires a fresh matching worker.")
        args = plan.args
        index = len(args) - 1 if args[-1] == "-" else len(args)
        return replace(plan, args=(*args[:index], "--model", route.name, *args[index:]))

    def _checked_broker(self) -> "ProcessBroker":
        """Constrain the existing verifier before, during and after a dispatch claim."""
        assignment = self._grant.assignment
        if not assignment or not assignment.model_route:
            return self._broker
        route = assignment.model_route
        broker = self._broker
        task = self._grant.invocation
        scope = task.scope
        principal = assignment.worker
        if (
            route.role != scope.role_id
            or route.runtime != self.provider
            or self._grant.session is not None
            or (principal.tenant_id, principal.project_id, principal.actor_id)
            != (scope.tenant_id, scope.project_id, scope.worker_id)
            or assignment.package_id != task.work_package_id
            or assignment.package_sha256 != broker.authorization.binding.lease.package_digest
            or assignment.admission_sha256 != broker.authorization.binding.admission_digest
            or not broker.qualify
        ):
            raise CapabilityUnavailable("The model route differs from the worker assignment.")
        qualify = broker.qualify

        def verified(probe: "Probe") -> "RuntimeReceipt | None":
            receipt = qualify(probe)
            if (
                assignment.deadline.utcoffset() is None
                or datetime.now(UTC) >= assignment.deadline
                or self._current() != self._grant
                or not route.matches(broker.profile.report, receipt)
            ):
                return None
            return receipt

        return replace(broker, qualify=verified)

    def probe(self, profile_id: str) -> CapabilityReport:
        if profile_id != self.provider + "-headless":
            raise CapabilityUnavailable("Select the pinned headless profile.")
        return next(r for r in runtime_profiles() if r.profile_id == profile_id)

    def _check(self) -> Invocation:
        grant = self._grant
        task = grant.invocation
        try:
            active = self._current()
        except Exception:
            active = None
        if (
            self._closed
            or active != grant
            or task != self._broker.invocation
            or (
                grant.source.scope != task.scope
                or task.context.scope != task.scope
                or task.role.role_id != task.scope.role_id
                or task.input_kind != "task"
                or not all(
                    (
                        task.invocation_id,
                        task.scope.grant_id,
                        task.scope.context_revision,
                        task.scope.workspace_id,
                    )
                )
                or not task.input_ref
                or not task.context.projection_id
                or not task.role.revision
                or sha256(self._prompt).hexdigest() != grant.input_sha256
            )
        ):
            raise ScopeMismatch("A current matching assignment is required.")
        try:
            validate_task_text(self._prompt.decode())
        except ValueError:
            raise CapabilityUnavailable("Unsafe or unreadable task input.") from None
        report = self._broker.profile.report
        if (
            self._broker.home is None
            or grant.authentication not in self.auth_modes
            or grant.profile_id != report.profile_id
            or report.provider != self.provider
            or report.candidate_version != self.probe(grant.profile_id).candidate_version
            or not {"structured-output", "worker-workspaces"} <= task.required_capabilities
            or not task.required_capabilities
            <= {
                "structured-output",
                "worker-workspaces",
                "sandbox",
                "cancellation",
                "resume",
                "usage",
            }
        ):
            raise CapabilityUnavailable("Unsupported authentication, profile or capabilities.")
        return task

    def prepare_context(self, context: ContextRef, scope: RuntimeScope) -> PreparedContext:
        task = self._check()
        if context != self._grant.source or scope != task.scope:
            raise ScopeMismatch("The projection is bound to another context.")
        return task.context

    def provision_role(self, role: RoleRef, context: PreparedContext) -> RoleRef:
        task = self._check()
        if role != task.role or context != task.context:
            raise ScopeMismatch("The role or projection changed.")
        return role

    def invoke(self, invocation: Invocation) -> InvocationRef:
        return self._reserve(invocation, None)

    def resume(self, session: SessionRef, invocation: Invocation) -> InvocationRef:
        session.require_scope(self.provider, invocation.scope)
        session_id(session.provider_id)
        if "resume" not in invocation.required_capabilities:
            raise CapabilityUnavailable("Resume requires an independently verified grant.")
        return self._reserve(invocation, session)

    def _reserve(self, task: Invocation, session: SessionRef | None) -> InvocationRef:
        with self._lock:
            if task != self._check() or session != self._grant.session or self._ref:
                raise ScopeMismatch("Invocation or session unavailable.")
            self._ref = InvocationRef(task.invocation_id, task.scope)
            return self._ref

    def _match(self, ref: InvocationRef) -> None:
        if ref != self._ref or self._closed:
            raise ScopeMismatch("This invocation is unavailable.")

    def _execute(
        self, ref: InvocationRef, progress: Callable[[RuntimeEvent], None]
    ) -> RuntimeEvent:
        from .process import run_process

        try:
            self._check()
            observed = self._broker.profile.report.observation
            if observed is None:
                raise CapabilityUnavailable("Missing executable binding.")
            session = self._grant.session
            expected = session_id(session.provider_id) if session else None
            decoder = self.decoder(expected)
            decoder.progress = progress
            assignment = self._grant.assignment
            plan = self.assignment_plan(
                observed.executable,
                self._prompt,
                expected,
                assignment.model_route if assignment else None,
            )
            result = run_process(
                plan, broker=self._checked_broker(), parse=decoder, cancel=self._cancel
            )
            self._check()
            events = result.events
            usage = events[-1].usage if events else None
            accepted = result.termination == "succeeded"
            answer = decoder.proposal if accepted else None
            sid = next((e.session_id for e in events if e.kind == "started"), None)
            if accepted and (answer is None or not sid):
                raise StreamError("Missing validated proposal or session.")
            evidence = RuntimeEvidence(
                ref.invocation_id,
                result.termination,
                (answer.artifact_id,) if answer else (),
                usage,
                SessionRef(self.provider, sid, ref.scope) if sid and accepted else None,
            )
            with self._lock:
                self._proposal, self._evidence = answer, evidence
            return events[-1] if accepted else RuntimeEvent("failed")
        finally:
            with self._lock:
                if self._evidence is None:
                    self._evidence = RuntimeEvidence(ref.invocation_id, "unknown", ())

    async def stream(self, invocation: InvocationRef) -> AsyncIterator[RuntimeEvent]:
        with self._lock:
            self._match(invocation)
            if self._started:
                raise CapabilityUnavailable("An invocation can be dispatched only once.")
            self._started = True
        # At most 2048 wire records. Keep terminal status behind validation and exit.
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[RuntimeEvent | None] = asyncio.Queue(maxsize=2049)

        def progress(event: RuntimeEvent) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        runner = asyncio.create_task(asyncio.to_thread(self._execute, invocation, progress))
        runner.add_done_callback(lambda _: queue.put_nowait(None))
        try:
            while (event := await queue.get()) is not None:
                self._check()
                yield event
            terminal = await runner
            self._check()
            yield terminal
        finally:
            if not runner.done():
                self._cancel.set()
                await asyncio.shield(runner)

    def cancel(self, invocation: InvocationRef) -> OperationResult:
        with self._lock:
            self._match(invocation)
            if "cancellation" not in self._grant.invocation.required_capabilities:
                return OperationResult("unsupported")
            self._cancel.set()
            cancelled = self._evidence and self._evidence.termination == "cancelled"
            return OperationResult("confirmed" if cancelled else "unknown")

    def collect(self, invocation: InvocationRef) -> RuntimeEvidence:
        with self._lock:
            self._match(invocation)
            self._check()
            if self._evidence is None:
                raise CapabilityUnavailable("Await process termination first.")
            return self._evidence

    def artifact(self, invocation: InvocationRef) -> Proposal:
        with self._lock:
            self._match(invocation)
            self._check()
            if self._proposal is None:
                raise CapabilityUnavailable("No validated proposal is available.")
            return self._proposal

    def cleanup(self, invocation: InvocationRef) -> OperationResult:
        with self._lock:
            self._match(invocation)
            if self._started and self._evidence is None:
                return OperationResult("unknown")
            self._prompt = b""
            self._proposal = self._evidence = None
            self._closed = True
            return OperationResult("confirmed")
