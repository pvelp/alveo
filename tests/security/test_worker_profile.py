from dataclasses import replace

import pytest

from alveo.domain.runtime import CapabilityEvidence, ProfileBinding
from alveo.providers.runtimes.profiles import discover_executable, runtime_profiles
from alveo.security import isolation


def local_profile(tmp_path):
    root = tmp_path.resolve()
    binary = root / "codex"
    binary.write_text("fixture, never executed")
    binary.chmod(0o700)
    found = discover_executable("codex", search_path=str(root))
    assert found is not None
    candidate = next(p for p in runtime_profiles() if p.profile_id == "codex-headless")
    binding = ProfileBinding(found, candidate.candidate_version, "a" * 64, "b" * 64)
    host = isolation.HostPlatform.current()
    return (
        isolation.WorkerProfile(
            replace(candidate, observation=binding), host, isolation.Boundary.NATIVE
        ),
        binding,
        binary,
    )


def test_unqualified_profile_reports_missing_enforcement_and_explicit_restricted_route(tmp_path):
    profile, binding, _ = local_profile(tmp_path)
    for workload in (
        isolation.Workload.REPOSITORY_CODE,
        isolation.Workload.HOOK,
        isolation.Workload.PLUGIN,
        isolation.Workload.VALIDATOR,
    ):
        result = isolation.admit(
            profile, workload, current=binding, required_controls=frozenset({"network-egress"})
        )
        assert not result.admitted
        assert {
            "network-egress",
            "filesystem-roots",
            "descendant-cleanup",
            "credential-isolation",
        } <= set(result.unverified_controls)
        assert result.restricted_route == "metadata-only"
        assert "execution-unqualified" in result.reasons
        assert result.executable_identity_matches
    manual = isolation.admit(profile, isolation.Workload.SENSITIVE_CODE, current=binding)
    assert "disposable-vm-or-equivalent-required" in manual.reasons


def test_matching_file_and_claimed_host_controls_cannot_qualify_execution(tmp_path):
    profile, binding, binary = local_profile(tmp_path)
    claims = tuple(
        CapabilityEvidence(name, "verified", "self report")
        for name in ("sandbox", "files", "shell", "network-egress")
    )
    claimed = replace(profile, report=replace(profile.report, evidence=claims))
    result = isolation.admit(claimed, isolation.Workload.PRIVILEGED_TOOL, current=binding)
    assert not result.admitted and "network-egress" in result.unverified_controls
    replacement = binary.with_name("replacement")
    replacement.write_bytes(b"fixture")
    replacement.chmod(0o700)
    replacement.replace(binary)
    stale = isolation.admit(claimed, isolation.Workload.PRIVILEGED_TOOL, current=binding)
    assert not stale.executable_identity_matches and "local-executable-changed" in stale.reasons


def test_platform_binding_and_changed_profile_inputs_are_independently_reported(tmp_path):
    profile, binding, _ = local_profile(tmp_path)
    stale_profile = replace(profile, host=replace(profile.host, kernel_release="different"))
    live = replace(binding, configuration_digest="c" * 64, boundary_digest="d" * 64)
    denied = isolation.admit(stale_profile, isolation.Workload.HOOK, current=live)
    assert {"platform-changed", "configuration-changed", "boundary-changed"} <= set(denied.reasons)
    assert not denied.admitted
    unpinned = replace(profile, report=replace(profile.report, candidate_version="0.0.0"))
    assert (
        "unknown-profile"
        in isolation.admit(unpinned, isolation.Workload.HOOK, current=live).reasons
    )


def test_unrecognized_control_is_explicit_and_never_ignored(tmp_path):
    profile, _, _ = local_profile(tmp_path)
    result = isolation.admit(
        profile,
        isolation.Workload.PLUGIN,
        current=None,
        required_controls=frozenset({"extra-isolation"}),
    )
    assert "extra-isolation" in result.unverified_controls
    assert "version-unknown" in result.reasons and not result.admitted
    with pytest.raises(ValueError):
        isolation.admit(profile, "other", current=None)


def test_restricted_route_is_a_real_nonexecuting_offline_inventory(tmp_path):
    import json

    from typer.testing import CliRunner

    from alveo.cli import app

    profile, binding, _ = local_profile(tmp_path)
    decision = isolation.admit(profile, isolation.Workload.VALIDATOR, current=binding)
    program, *args = decision.restricted_command
    assert program == "alveo"
    report = CliRunner().invoke(app, args)
    assert report.exit_code == 0, report.output
    assert all(not row["execution_available"] for row in json.loads(report.output)["profiles"])


def test_control_proof_is_independent_of_runtime_qualification(tmp_path):
    from datetime import UTC, datetime, timedelta

    profile, binding, _ = local_profile(tmp_path)
    workload = isolation.Workload.PLUGIN
    denied = isolation.admit(profile, workload, current=binding)
    controls = frozenset(denied.unverified_controls)
    now = datetime.now(UTC)
    probe = isolation.Probe(
        profile.report.profile_id, profile.host, profile.boundary, workload, binding
    )
    proof = isolation.ControlReceipt(probe, controls, "c" * 64, now, now + timedelta(hours=1))

    def checked(receipt):
        return isolation.admit(
            profile,
            workload,
            current=binding,
            verify=lambda requested: receipt,
        )

    result = checked(proof)
    assert not result.admitted
    assert "execution-unqualified" in result.reasons
    assert not result.unverified_controls
    assert result.receipt_sha256 == "c" * 64
    partial = checked(replace(proof, passed=controls - {"filesystem-roots"}))
    assert partial.unverified_controls == ("filesystem-roots",)
    assert not partial.admitted
    for stale in (
        replace(probe, host=replace(probe.host, architecture="other")),
        replace(probe, profile_id="claude-code-headless"),
        replace(probe, workload=isolation.Workload.HOOK),
        replace(probe, boundary=isolation.Boundary.DISPOSABLE_VM),
        replace(probe, binding=replace(binding, version="0.0.0")),
        replace(probe, binding=replace(binding, boundary_digest="f" * 64)),
        replace(probe, binding=replace(binding, configuration_digest="e" * 64)),
    ):
        result = checked(replace(proof, probe=stale))
        assert not result.admitted and result.unverified_controls == denied.unverified_controls
    for invalid in (
        None,
        replace(proof, evidence_sha256=""),
        replace(proof, expires_at=now),
        replace(proof, observed_at=now + timedelta(minutes=5)),
        replace(proof, passed=set(controls)),
        replace(proof, passed=controls | {"unrequested-control"}),
    ):
        result = checked(invalid)
        assert not result.admitted and result.receipt_sha256 is None
        assert result.unverified_controls == denied.unverified_controls


def test_replacement_during_verification_invalidates_even_fresh_control_receipt(tmp_path):
    from datetime import UTC, datetime, timedelta

    profile, binding, binary = local_profile(tmp_path)

    def verify(probe):
        binary.unlink()
        binary.symlink_to(tmp_path / "other")
        now = datetime.now(UTC)
        return isolation.ControlReceipt(
            probe, frozenset({"network-egress"}), "c" * 64, now, now + timedelta(hours=1)
        )

    result = isolation.admit(profile, isolation.Workload.HOOK, current=binding, verify=verify)
    assert not result.admitted
    assert not result.executable_identity_matches and result.receipt_sha256 is None
    assert "network-egress" in result.unverified_controls


def test_verifier_outage_or_untrusted_profile_keeps_offline_route(tmp_path):
    profile, binding, _ = local_profile(tmp_path)

    def unavailable(probe):
        raise OSError("private verifier details")

    result = isolation.admit(profile, isolation.Workload.HOOK, current=binding, verify=unavailable)
    assert not result.admitted and result.restricted_route == "metadata-only"
    assert "private verifier details" not in repr(result)
    untrusted = replace(profile, report=replace(profile.report, provider="untrusted"))
    denied = isolation.admit(
        untrusted,
        isolation.Workload.HOOK,
        current=binding,
        verify=lambda probe: pytest.fail("untrusted probe"),
    )
    assert not denied.admitted and "unknown-profile" in denied.reasons
