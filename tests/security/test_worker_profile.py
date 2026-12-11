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
