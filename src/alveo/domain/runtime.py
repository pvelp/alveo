"""Version 1 of the coordinator's runtime adapter port."""

from abc import abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import ClassVar, Literal, Protocol

type RuntimeMode = Literal["external", "interactive", "headless"]
type CapabilityStatus = Literal["verified", "unverified", "unsupported"]
type EventKind = Literal["started", "progress", "unknown", "completed", "failed"]


class CapabilityUnavailable(ValueError):
    """The selected profile cannot safely perform the requested operation."""


class ScopeMismatch(CapabilityUnavailable):
    """A provider reference is bound to another scope."""


class StreamError(ValueError):
    """A bounded provider stream failed validation."""


@dataclass(frozen=True, slots=True)
class ExecutableIdentity:
    path: str
    device: int
    inode: int
    size: int
    mtime_ns: int
    ctime_ns: int


@dataclass(frozen=True, slots=True)
class ProfileBinding:
    executable: ExecutableIdentity
    version: str | None
    configuration_digest: str
    boundary_digest: str


@dataclass(frozen=True, slots=True)
class CapabilityEvidence:
    capability: str
    status: CapabilityStatus
    reason: str


@dataclass(frozen=True, slots=True)
class CapabilityReport:
    profile_id: str
    provider: str
    mode: RuntimeMode
    candidate_version: str
    entitlement: str
    evidence: tuple[CapabilityEvidence, ...]
    observation: ProfileBinding | None = None

    def to_dict(self) -> dict[str, object]:
        observed = self.observation
        return {
            "schema_version": 1,
            "profile_id": self.profile_id,
            "provider": self.provider,
            "mode": self.mode,
            "candidate_version": self.candidate_version,
            "tested_versions": [],
            "executable": observed.executable.path if observed else None,
            "observed_version": observed.version if observed else None,
            "entitlement": self.entitlement,
            "execution_available": False,
            "execution_reason": "Authenticated runtime and isolation qualification are pending.",
            "capabilities": {
                item.capability: {"status": item.status, "reason": item.reason}
                for item in self.evidence
            },
        }


@dataclass(frozen=True, slots=True)
class RuntimeScope:
    tenant_id: str
    project_id: str
    role_id: str
    worker_id: str
    workspace_id: str
    context_revision: str
    grant_id: str


@dataclass(frozen=True, slots=True)
class ContextRef:
    scope: RuntimeScope
    artifact_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PreparedContext:
    scope: RuntimeScope
    projection_id: str


@dataclass(frozen=True, slots=True)
class RoleRef:
    role_id: str
    revision: str


@dataclass(frozen=True, slots=True)
class Invocation:
    invocation_id: str
    work_package_id: str
    scope: RuntimeScope
    context: PreparedContext
    role: RoleRef
    input_ref: str
    input_kind: Literal["task", "skill"]
    required_capabilities: frozenset[str]


@dataclass(frozen=True, slots=True)
class InvocationRef:
    invocation_id: str
    scope: RuntimeScope


@dataclass(frozen=True, slots=True)
class SessionRef:
    provider: str
    provider_id: str = field(repr=False)
    scope: RuntimeScope

    def require_scope(self, provider: str, scope: RuntimeScope) -> None:
        if self.provider != provider or self.scope != scope:
            raise ScopeMismatch("Session is bound to a different provider or authorization scope.")


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_input_tokens: int | None = None
    reasoning_output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class RuntimeEvent:
    kind: EventKind
    usage: Usage | None = None
    session_id: str | None = None

    def to_dict(self) -> dict[str, object]:
        usage = self.usage
        return {
            "schema_version": 1,
            "kind": self.kind,
            "session_id": self.session_id,
            "usage": {
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cached_input_tokens": usage.cached_input_tokens,
                "cache_write_input_tokens": usage.cache_write_input_tokens,
                "reasoning_output_tokens": usage.reasoning_output_tokens,
            }
            if usage
            else None,
        }


@dataclass(frozen=True, slots=True)
class RuntimeEvidence:
    invocation_id: str
    termination: Literal["succeeded", "failed", "cancelled", "unknown"]
    artifact_ids: tuple[str, ...]
    usage: Usage | None = None
    session: SessionRef | None = None


@dataclass(frozen=True, slots=True)
class OperationResult:
    disposition: Literal["confirmed", "unsupported", "unknown"]


class RuntimeAdapter(Protocol):
    """Coordinator port. Missing optional capabilities raise CapabilityUnavailable."""

    api_version: ClassVar[Literal[1]]

    @abstractmethod
    def probe(self, profile_id: str) -> CapabilityReport: ...
    @abstractmethod
    def prepare_context(self, context: ContextRef, scope: RuntimeScope) -> PreparedContext: ...
    @abstractmethod
    def provision_role(self, role: RoleRef, context: PreparedContext) -> RoleRef: ...
    @abstractmethod
    def invoke(self, invocation: Invocation) -> InvocationRef: ...
    @abstractmethod
    def stream(self, invocation: InvocationRef) -> AsyncIterator[RuntimeEvent]: ...

    def cancel(self, invocation: InvocationRef) -> OperationResult:
        raise CapabilityUnavailable("This adapter does not support cancellation.")

    def resume(self, session: SessionRef, invocation: Invocation) -> InvocationRef:
        raise CapabilityUnavailable("This adapter does not support resume.")

    @abstractmethod
    def collect(self, invocation: InvocationRef) -> RuntimeEvidence: ...
    @abstractmethod
    def cleanup(self, invocation: InvocationRef) -> OperationResult: ...
