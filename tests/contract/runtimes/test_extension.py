import asyncio
import runpy
from dataclasses import replace
from pathlib import Path

import pytest

from alveo.domain.runtime import (
    CapabilityEvidence,
    CapabilityUnavailable,
    OperationResult,
    RuntimeEvent,
    ScopeMismatch,
    StreamError,
    Usage,
)
from alveo.providers.runtimes.generic import ExtensionRegistry

EXAMPLE = Path(__file__).resolve().parents[3] / "examples/runtime-plugin/outline.py"


@pytest.fixture
def example():
    return runpy.run_path(str(EXAMPLE))


def test_example_runs_a_real_markdown_outline_offline_and_cleans_up(example):
    registry = ExtensionRegistry()
    adapter = example["OutlineAdapter"]("# Title\n\n## Changes\n\n```\n# Code\n```")
    profile = example["PROFILE"]
    registry.register(profile, adapter)
    assert registry.profiles() == (profile,)
    result = asyncio.run(registry.check_contract(profile.profile_id))
    assert result.event_kinds == ("started", "completed")
    assert result.evidence_kind == "fixture"
    assert result.artifact_ids == (example["outline_id"](("Title", "Changes")),)
    assert adapter.active == {}
    assert not registry.assess(profile.profile_id, None, frozenset()).eligible
    with pytest.raises(CapabilityUnavailable, match="registered"):
        registry.register(profile, adapter)


@pytest.mark.parametrize("version", [True, 1.0, 0, 2, "1"])
def test_wrong_api_is_rejected_before_probe(example, version):
    class Foreign(example["OutlineAdapter"]):
        api_version = version

        def probe(self, profile_id):
            pytest.fail("Incompatible adapter must not be probed")

    with pytest.raises(CapabilityUnavailable, match="API version"):
        ExtensionRegistry().register(example["PROFILE"], Foreign("# Hello"))


@pytest.mark.parametrize("change", ["claim", "identity", "version", "duplicate", "mode"])
def test_claims_and_drift_are_blocked_before_context_or_invocation(example, change):
    class Drifting(example["OutlineAdapter"]):
        changed = False

        def probe(self, profile_id):
            report = super().probe(profile_id)
            if not self.changed:
                return report
            if change == "claim":
                return replace(report, evidence=(CapabilityEvidence("shell", "verified", "yes"),))
            if change == "identity":
                return replace(report, provider="codex")
            if change == "version":
                return replace(report, candidate_version="2.0.0")
            if change == "duplicate":
                entry = CapabilityEvidence("files", "unsupported", "offline")
                return replace(report, evidence=(entry, entry))
            return replace(report, mode="interactive")

        def prepare_context(self, context, scope):
            pytest.fail("An unapproved adapter should not receive context")

    registry = ExtensionRegistry()
    profile = example["PROFILE"]
    adapter = Drifting("# Hello")
    registry.register(profile, adapter)
    adapter.changed = True
    with pytest.raises(CapabilityUnavailable):
        asyncio.run(registry.check_contract(profile.profile_id))
    with pytest.raises(CapabilityUnavailable):
        registry.assess(profile.profile_id, None, frozenset({"shell"}))


@pytest.mark.parametrize("failure", ["scope", "foreign", "truncated", "late", "usage", "cleanup"])
def test_invalid_stream_or_scope_does_not_pass_contract_and_cleanup_runs(example, failure):
    class Broken(example["OutlineAdapter"]):
        def invoke(self, invocation):
            ref = super().invoke(invocation)
            if failure == "scope":
                return replace(ref, scope=replace(ref.scope, workspace_id="other"))
            return ref

        async def stream(self, invocation):
            yield RuntimeEvent("started")
            if failure == "truncated":
                return
            if failure == "usage":
                yield RuntimeEvent("progress", usage=Usage(output_tokens=-1))
            yield RuntimeEvent("completed")
            if failure == "late":
                yield RuntimeEvent("progress")

        def collect(self, invocation):
            result = super().collect(invocation)
            if failure == "foreign":
                return replace(result, invocation_id="other")
            return result

        def cleanup(self, invocation):
            result = super().cleanup(invocation)
            if failure == "cleanup":
                return OperationResult("unknown")
            return result

    adapter = Broken("# Hello")
    registry = ExtensionRegistry()
    profile = example["PROFILE"]
    registry.register(profile, adapter)
    with pytest.raises((ScopeMismatch, StreamError, CapabilityUnavailable)):
        asyncio.run(registry.check_contract(profile.profile_id))
    assert adapter.active == {}


def test_fixture_approval_is_isolated_from_worker_capabilities(example):
    class Claim(example["OutlineAdapter"]):
        def probe(self, profile_id):
            report = super().probe(profile_id)
            return replace(report, evidence=(CapabilityEvidence("files", "verified", "test"),))

    profile = example["PROFILE"]
    adapter = Claim("# Hello")
    registry = ExtensionRegistry()
    with pytest.raises(CapabilityUnavailable, match="claims"):
        registry.register(profile, adapter)
    registry.register(
        profile.model_copy(update={"fixture_capabilities": frozenset({"files"})}), adapter
    )
    decision = registry.assess(profile.profile_id, None, frozenset({"files"}))
    assert not decision.eligible
    assert "capability-unverified:files" in decision.reasons


def test_overlapping_checks_have_distinct_invocations_and_cleanup(example):
    class Interleaved(example["OutlineAdapter"]):
        async def stream(self, invocation):
            yield RuntimeEvent("started")
            await asyncio.sleep(0)
            yield RuntimeEvent("completed")

    async def verify():
        registry = ExtensionRegistry()
        adapter = Interleaved("# Title")
        registry.register(example["PROFILE"], adapter)
        results = await asyncio.gather(
            *(registry.check_contract("outline-local") for _ in range(2))
        )
        assert results[0] == results[1]
        assert adapter.active == {}

    asyncio.run(verify())


def test_foreign_session_cannot_replace_the_stream_session(example):
    from alveo.domain.runtime import SessionRef

    class ForeignSession(example["OutlineAdapter"]):
        async def stream(self, invocation):
            yield RuntimeEvent("started", session_id="original")
            yield RuntimeEvent("completed")

        def collect(self, invocation):
            return replace(
                super().collect(invocation),
                session=SessionRef("outline", "other", invocation.scope),
            )

    registry = ExtensionRegistry()
    registry.register(example["PROFILE"], ForeignSession("# Title"))
    with pytest.raises(ScopeMismatch):
        asyncio.run(registry.check_contract("outline-local"))
