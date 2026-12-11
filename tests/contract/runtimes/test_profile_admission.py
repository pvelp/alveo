from dataclasses import replace
from pathlib import Path

import pytest


def test_candidate_inventory_is_unqualified_even_with_no_requested_capabilities() -> None:
    from alveo.providers.runtimes.profiles import assess_profile, runtime_profiles

    reports = runtime_profiles()
    assert {(report.provider, report.mode) for report in reports} == {
        (provider, mode)
        for provider in ("codex", "claude-code")
        for mode in ("external", "interactive", "headless")
    }
    for report in reports:
        assert report.to_dict()["execution_available"] is False
        assert assess_profile(report, None, frozenset()).eligible is False


def test_discovery_only_identifies_executable_and_detects_replacement(tmp_path: Path) -> None:
    from alveo.providers.runtimes.profiles import discover_executable

    marker = tmp_path / "ran"
    executable = tmp_path / "codex"
    executable.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    executable.chmod(0o700)
    original = discover_executable("codex", search_path=str(tmp_path))
    assert original is not None
    assert original.path == str(executable)
    assert not marker.exists()
    executable.unlink()
    executable.write_text("#!/bin/sh\nexit 0\n")
    executable.chmod(0o700)
    assert discover_executable("codex", search_path=str(tmp_path)) != original


@pytest.mark.parametrize(
    ("changed", "reason"),
    [
        ({"version": "0.46.0"}, "version-mismatch"),
        ({"version": None}, "version-unknown"),
        ({"configuration_digest": "new-config"}, "configuration-changed"),
        ({"boundary_digest": "new-boundary"}, "boundary-changed"),
    ],
)
def test_admission_rejects_mismatched_runtime_binding(changed, reason) -> None:
    from alveo.domain.runtime import ExecutableIdentity, ProfileBinding
    from alveo.providers.runtimes.profiles import assess_profile, runtime_profiles

    report = next(item for item in runtime_profiles() if item.profile_id == "codex-headless")
    binary = ExecutableIdentity("/opt/bin/codex", 1, 2, 3, 4, 5)
    bound = ProfileBinding(binary, "0.175.0", "original-config", "original-boundary")
    current = replace(bound, **changed)
    decision = assess_profile(replace(report, observation=bound), current, frozenset({"sandbox"}))
    assert not decision.eligible
    assert reason in decision.reasons
    assert "capability-unverified:sandbox" in decision.reasons
