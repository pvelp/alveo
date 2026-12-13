"""Extract a Markdown outline in memory using ALVEO's version 1 adapter contract."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from typing import ClassVar, Literal

from markdown_it import MarkdownIt

from alveo.domain.runtime import (
    CapabilityReport,
    CapabilityUnavailable,
    ContextRef,
    Invocation,
    InvocationRef,
    OperationResult,
    PreparedContext,
    RoleRef,
    RuntimeAdapter,
    RuntimeEvent,
    RuntimeEvidence,
    RuntimeScope,
    ScopeMismatch,
)
from alveo.providers.runtimes.generic import ExtensionProfile, ExtensionRegistry

PROFILE = ExtensionProfile(
    provider="outline", profile_id="outline-local", mode="headless", version="1.0.0"
)


def outline_id(headings: tuple[str, ...]) -> str:
    payload = json.dumps(headings, ensure_ascii=False).encode("utf-8")
    return "outline-" + hashlib.sha256(payload).hexdigest()


class OutlineAdapter(RuntimeAdapter):
    api_version: ClassVar[Literal[1]] = 1

    def __init__(self, document: str) -> None:
        self.document = document
        self.active: dict[InvocationRef, tuple[str, ...]] = {}

    def probe(self, profile_id: str) -> CapabilityReport:
        if profile_id != PROFILE.profile_id:
            raise CapabilityUnavailable("Unknown outline profile.")
        return CapabilityReport(
            profile_id,
            PROFILE.provider,
            PROFILE.mode,
            PROFILE.version,
            "Offline Markdown parsing",
            (),
        )

    def prepare_context(self, context: ContextRef, scope: RuntimeScope) -> PreparedContext:
        if context.scope != scope or context.artifact_ids != ("document",):
            raise ScopeMismatch("Expected the selected in-memory document.")
        return PreparedContext(scope, "document")

    def provision_role(self, role: RoleRef, context: PreparedContext) -> RoleRef:
        if role.role_id != context.scope.role_id:
            raise ScopeMismatch("Role differs from the selected scope.")
        return role

    def invoke(self, invocation: Invocation) -> InvocationRef:
        if invocation.context != PreparedContext(invocation.scope, "document"):
            raise ScopeMismatch("Invocation context changed.")
        self.provision_role(invocation.role, invocation.context)
        if (
            invocation.input_kind != "task"
            or invocation.input_ref != "document"
            or invocation.required_capabilities
        ):
            raise CapabilityUnavailable("Only local outline tasks are supported.")
        ref = InvocationRef(invocation.invocation_id, invocation.scope)
        if ref in self.active:
            raise CapabilityUnavailable("This invocation is already active.")
        tokens = MarkdownIt().parse(self.document)
        self.active[ref] = tuple(
            tokens[i + 1].content for i, token in enumerate(tokens) if token.type == "heading_open"
        )
        return ref

    async def stream(self, invocation: InvocationRef) -> AsyncIterator[RuntimeEvent]:
        if invocation not in self.active:
            raise ScopeMismatch("Unknown invocation.")
        yield RuntimeEvent("started")
        yield RuntimeEvent("completed")

    def collect(self, invocation: InvocationRef) -> RuntimeEvidence:
        if invocation not in self.active:
            raise ScopeMismatch("Unknown invocation.")
        digest = outline_id(self.active[invocation])
        return RuntimeEvidence(invocation.invocation_id, "succeeded", (digest,))

    def cleanup(self, invocation: InvocationRef) -> OperationResult:
        self.active.pop(invocation, None)
        return OperationResult("confirmed")


if __name__ == "__main__":
    registry = ExtensionRegistry()
    registry.register(PROFILE, OutlineAdapter("# Product\n\n## Installation"))
    result = asyncio.run(registry.check_contract(PROFILE.profile_id))
    assert result.artifact_ids == (outline_id(("Product", "Installation")),)
    print(result)
