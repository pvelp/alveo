"""Explicit registration and offline contract checks for trusted adapter authors."""

import asyncio
from dataclasses import dataclass, replace
from typing import Literal
from uuid import uuid4

from pydantic import Field

from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import Version
from alveo.domain.runtime import (
    CapabilityEvidence,
    CapabilityReport,
    CapabilityUnavailable,
    ContextRef,
    Invocation,
    InvocationRef,
    OperationResult,
    PreparedContext,
    ProfileBinding,
    RoleRef,
    RuntimeAdapter,
    RuntimeEvent,
    RuntimeEvidence,
    RuntimeMode,
    RuntimeScope,
    ScopeMismatch,
    SessionRef,
    StreamError,
    Usage,
)
from alveo.providers.runtimes._wire import token_count
from alveo.providers.runtimes.profiles import ProfileDecision, assess_profile, runtime_profiles


class ExtensionProfile(ConfigModel):
    """Host selection. The fixture capabilities bound what the harness may exercise."""

    provider: StableId
    profile_id: StableId
    version: Version
    mode: RuntimeMode
    fixture_capabilities: frozenset[StableId] = Field(default=frozenset(), max_length=64)


@dataclass(frozen=True, slots=True)
class ContractResult:
    profile: ExtensionProfile
    event_kinds: tuple[str, ...]
    artifact_ids: tuple[str, ...]
    evidence_kind: Literal["fixture"] = "fixture"


def _probe(profile: ExtensionProfile, adapter: RuntimeAdapter) -> CapabilityReport:
    api_version = getattr(adapter, "api_version", None)
    if type(api_version) is not int or api_version != 1:
        raise CapabilityUnavailable("This runtime extension requires adapter API version 1.")
    for method in (
        "probe",
        "prepare_context",
        "provision_role",
        "invoke",
        "stream",
        "cancel",
        "resume",
        "collect",
        "cleanup",
    ):
        if not callable(getattr(adapter, method, None)):
            raise CapabilityUnavailable(f"Missing adapter operation: {method}.")
    report = adapter.probe(profile.profile_id)
    if not isinstance(report, CapabilityReport) or (
        report.provider,
        report.profile_id,
        report.candidate_version,
        report.mode,
    ) != (profile.provider, profile.profile_id, profile.version, profile.mode):
        raise CapabilityUnavailable("The adapter differs from its reviewed profile.")
    if not isinstance(report.evidence, tuple) or len(report.evidence) > 64:
        raise CapabilityUnavailable("Expected bounded capability evidence.")
    seen: set[str] = set()
    claims: set[str] = set()
    for item in report.evidence:
        if (
            not isinstance(item, CapabilityEvidence)
            or not isinstance(item.capability, str)
            or not item.capability
            or item.capability in seen
            or item.status not in ("verified", "unverified", "unsupported")
            or not isinstance(item.reason, str)
            or not item.reason.strip()
        ):
            raise CapabilityUnavailable("Invalid or duplicate capability evidence.")
        seen.add(item.capability)
        if item.status == "verified":
            claims.add(item.capability)
    if claims != profile.fixture_capabilities:
        raise CapabilityUnavailable("Adapter claims differ from the reviewed fixture capabilities.")
    return report


def _check_usage(value: Usage | None) -> None:
    if value is not None:
        if not isinstance(value, Usage):
            raise StreamError("Expected normalized token usage.")
        for count in (
            value.input_tokens,
            value.output_tokens,
            value.cached_input_tokens,
            value.cache_write_input_tokens,
            value.reasoning_output_tokens,
        ):
            if count is not None:
                token_count(count)


async def _check_stream(
    adapter: RuntimeAdapter, ref: InvocationRef
) -> tuple[tuple[str, ...], str | None]:
    kinds: list[str] = []
    session_id = None
    async with asyncio.timeout(10):
        async for event in adapter.stream(ref):
            if len(kinds) >= 2048 or not isinstance(event, RuntimeEvent):
                raise StreamError("Invalid event or excessive event count.")
            if not kinds:
                if event.kind != "started":
                    raise StreamError("Expected an initial started event.")
            elif kinds[-1] == "completed" or event.kind not in ("unknown", "progress", "completed"):
                raise StreamError("Expected one successful contract invocation.")
            if event.session_id is not None:
                if (
                    not isinstance(event.session_id, str)
                    or not event.session_id.strip()
                    or (session_id and event.session_id != session_id)
                ):
                    raise StreamError("The provider session changed during the fixture.")
                session_id = event.session_id
            _check_usage(event.usage)
            kinds.append(event.kind)
    if not kinds or kinds[-1] != "completed":
        raise StreamError("Missing successful terminal event.")
    return tuple(kinds), session_id


def _check_evidence(
    result: RuntimeEvidence, ref: InvocationRef, provider: str, session_id: str | None
) -> None:
    if not isinstance(result, RuntimeEvidence) or result.invocation_id != ref.invocation_id:
        raise ScopeMismatch("Collected evidence belongs to another invocation.")
    if result.termination != "succeeded":
        raise StreamError("The adapter did not confirm successful completion.")
    if result.session is not None:
        if not isinstance(result.session, SessionRef):
            raise ScopeMismatch("Expected a scoped provider session.")
        result.session.require_scope(provider, ref.scope)
        observed = result.session.provider_id
        if (
            not isinstance(observed, str)
            or not observed.strip()
            or (session_id is not None and observed != session_id)
        ):
            raise ScopeMismatch("Collected session differs from the event stream.")
    _check_usage(result.usage)
    if (
        not isinstance(result.artifact_ids, tuple)
        or len(result.artifact_ids) > 64
        or any(
            not isinstance(item, str) or not item or len(item) > 256 for item in result.artifact_ids
        )
        or len(result.artifact_ids) != len(set(result.artifact_ids))
    ):
        raise StreamError("Expected bounded distinct artifact references.")


class ExtensionRegistry:
    """An author-managed inventory. Only explicitly passed, trusted objects enter this registry."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[ExtensionProfile, RuntimeAdapter]] = {}

    def register(self, profile: ExtensionProfile, adapter: RuntimeAdapter) -> None:
        if profile.profile_id in self._entries or any(
            profile.profile_id == item.profile_id or profile.provider == item.provider
            for item in runtime_profiles()
        ):
            raise CapabilityUnavailable("This provider is reserved or the profile is registered.")
        _probe(profile, adapter)
        self._entries[profile.profile_id] = (profile, adapter)

    def profiles(self) -> tuple[ExtensionProfile, ...]:
        return tuple(self._entries[key][0] for key in sorted(self._entries))

    def _entry(self, profile_id: str) -> tuple[ExtensionProfile, RuntimeAdapter]:
        if profile_id not in self._entries:
            raise CapabilityUnavailable("Select an explicitly registered profile.")
        return self._entries[profile_id]

    def assess(
        self, profile_id: str, current: ProfileBinding | None, required: frozenset[str]
    ) -> ProfileDecision:
        """Assess execution separately. Fixture claims cannot qualify a worker."""
        profile, adapter = self._entry(profile_id)
        report = _probe(profile, adapter)
        evidence = tuple(
            replace(item, status="unverified") if item.status == "verified" else item
            for item in report.evidence
        )
        return assess_profile(replace(report, evidence=evidence), current, required)

    async def check_contract(self, profile_id: str) -> ContractResult:
        """Exercise a trusted development adapter with a synthetic task and no live inputs."""
        profile, adapter = self._entry(profile_id)
        _probe(profile, adapter)
        scope = RuntimeScope("fixture", "project", "author", "worker", "workspace", "v1", "fixture")
        context = adapter.prepare_context(ContextRef(scope, ("document",)), scope)
        if not isinstance(context, PreparedContext) or context.scope != scope:
            raise ScopeMismatch("Prepared context has a different scope.")
        role = RoleRef(scope.role_id, "v1")
        if adapter.provision_role(role, context) != role:
            raise ScopeMismatch("Adapter provisioned a different role.")
        ref = InvocationRef(f"contract-{uuid4().hex}", scope)
        invocation = Invocation(
            ref.invocation_id,
            "package",
            scope,
            context,
            role,
            "document",
            "task",
            profile.fixture_capabilities,
        )
        try:
            if adapter.invoke(invocation) != ref:
                raise ScopeMismatch("Unexpected invocation identity or scope.")
            kinds, session_id = await _check_stream(adapter, ref)
            evidence = adapter.collect(ref)
            _check_evidence(evidence, ref, profile.provider, session_id)
            return ContractResult(profile, kinds, evidence.artifact_ids)
        finally:
            if adapter.cleanup(ref) != OperationResult("confirmed"):
                raise CapabilityUnavailable("The adapter could not confirm fixture cleanup.")
