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


def test_untrusted_partial_report_cannot_mask_missing_isolation_or_changed_binary():
    from alveo.domain.runtime import CapabilityEvidence, ExecutableIdentity, ProfileBinding
    from alveo.providers.runtimes.profiles import assess_profile, runtime_profiles

    report = next(item for item in runtime_profiles() if item.profile_id == "codex-headless")
    binary = ExecutableIdentity("/opt/bin/codex", 1, 2, 3, 4, 5)
    bound = ProfileBinding(binary, report.candidate_version, "a" * 64, "b" * 64)
    changed = replace(bound, executable=replace(binary, inode=77))
    claims = (CapabilityEvidence("sandbox", "verified", "self report"),)
    denied = assess_profile(
        replace(report, observation=bound, evidence=claims),
        changed,
        frozenset({"files", "sandbox"}),
    )
    assert not denied.eligible
    assert {
        "executable-changed",
        "capability-unverified:sandbox",
        "capability-unknown:files",
        "flags-unobserved",
        "isolation-unverified",
    } <= set(denied.reasons)


def test_codex_local_preflight_compares_declared_flags_without_invocation(tmp_path, monkeypatch):
    import json

    from typer.testing import CliRunner

    from alveo.cli import app

    root = tmp_path.resolve()
    codex = root / "Cellar/codex/0.175.0/bin/codex"
    codex.parent.mkdir(parents=True)
    marker = root / "launched"
    codex.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    codex.chmod(0o700)
    monkeypatch.setenv("PATH", str(codex.parent))
    fixture = root / "help.txt"
    fixture.write_text(
        "Usage: codex exec [OPTIONS]\nOptions:\n    --json\n    --output-schema <FILE>\n"
        "  -C, --cd <DIR>\n    --sandbox-extra <MODE>\n"
        "    --other  requires --sandbox  PRIVATE-MARKER\n"
    )
    args = [
        "runtime",
        "profiles",
        "--profile",
        "codex-headless",
        "--require",
        "files",
        "--require",
        "approvals",
        "--help-file",
        str(fixture),
        "--json",
    ]
    runner = CliRunner()
    result = runner.invoke(app, args)
    assert result.exit_code == 2, result.output
    assert str(root) not in result.output and "PRIVATE-MARKER" not in result.output
    report = json.loads(result.stdout)
    assert report["profile_id"] == "codex-headless"
    assert report["installation"]["installation_version"] == "0.175.0"
    assert report["flags"]["absent"] == ["--sandbox"]
    assert {
        "flag-missing:--sandbox",
        "capability-unverified:files",
        "isolation-unverified",
        "capability-unsupported:approvals",
    } <= set(report["reasons"])
    fixture.write_text(fixture.read_text() + "  -s, --sandbox <MODE>\n")
    complete = runner.invoke(app, args)
    assert complete.exit_code == 2
    current = json.loads(complete.stdout)
    assert current["flags"]["absent"] == []
    assert current["execution_available"] is False
    assert "flags-unverified" in current["reasons"]
    assert not marker.exists()


def test_claude_local_preflight_reports_partial_help_and_version_mismatch(tmp_path, monkeypatch):
    import json

    from typer.testing import CliRunner

    from alveo.cli import app

    root = tmp_path.resolve()
    claude = root / ".local/share/claude/versions/2.1.296"
    claude.parent.mkdir(parents=True)
    claude.write_text("untrusted")
    claude.chmod(0o700)
    (root / "claude").symlink_to(claude)
    monkeypatch.setenv("PATH", str(root))
    fixture = root / "help.txt"
    fixture.write_text("  -p, --print\n  --output-format <format>\n  --json-schema <schema>\n")
    args = ["runtime", "profiles", "--profile", "claude-code-headless", "--json"]
    result = CliRunner().invoke(app, [*args, "--help-file", str(fixture)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert "version-mismatch" in report["reasons"]
    assert report["installation"]["installation_version"] == "2.1.296"
    assert "--strict-mcp-config" in report["flags"]["absent"]
    assert "--print" in report["flags"]["declared"]
    assert not report["execution_available"]
    monkeypatch.setenv("PATH", "")
    missing = CliRunner().invoke(app, args)
    assert missing.exit_code == 0
    report = json.loads(missing.stdout)
    assert report["installation"]["status"] == "missing"
    assert "version-unknown" in report["reasons"]
    assert report["flags"]["absent"] is None
    assert "flags-unobserved" in report["reasons"]


@pytest.mark.parametrize("bad", ["symlink", "oversize", "invalid-utf8"])
def test_profile_help_inspection_bounds_input_and_hides_diagnostics(tmp_path, bad):
    from typer.testing import CliRunner

    from alveo.cli import app

    target = tmp_path.resolve() / "PRIVATE-MARKER"
    if bad == "symlink":
        target.symlink_to(tmp_path / "secret.txt")
    elif bad == "oversize":
        target.write_bytes(b"x" * (256 * 1024 + 1))
    else:
        target.write_bytes(b"\xff")
    result = CliRunner().invoke(
        app,
        [
            "runtime",
            "profiles",
            "--profile",
            "codex-headless",
            "--help-file",
            str(target),
            "--json",
        ],
    )
    assert result.exit_code == 2
    assert "PRIVATE-MARKER" not in result.output
    assert "help capture" in result.output


def test_binary_replacement_during_help_inspection_invalidates_report(tmp_path, monkeypatch):
    from alveo.providers.runtimes import profiles

    root = tmp_path.resolve()
    binary = root / "codex"
    binary.write_text("original")
    binary.chmod(0o700)
    help_file = root / "options.txt"
    help_file.write_text("    --json\n")
    read_flags = profiles._help_flags

    def replace_before_return(path, expected):
        result = read_flags(path, expected)
        replacement = root / "replacement"
        replacement.write_text("different")
        replacement.chmod(0o700)
        replacement.replace(binary)
        return result

    monkeypatch.setattr(profiles, "_help_flags", replace_before_return)
    with pytest.raises(ValueError, match="changed during inspection"):
        profiles.local_preflight("codex-headless", search_path=str(root), help_file=help_file)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--profile", "unknown-private"],
        ["--require", "files"],
        ["--profile", "codex-headless", "--require", "unknown-private"],
        ["--profile", "claude-code-external", "--help-file", "unknown-private"],
        ["--help-file", "unknown-private"],
    ],
)
def test_invalid_profile_selections_do_not_print_untrusted_arguments(arguments):
    from typer.testing import CliRunner

    from alveo.cli import app

    result = CliRunner().invoke(app, ["runtime", "profiles", *arguments, "--json"])
    assert result.exit_code == 2, result.output
    assert "unknown-private" not in result.output
    assert result.stdout == ""


def test_only_independent_fresh_runtime_and_control_evidence_can_match(tmp_path):
    """Contract fixtures only. No vendor application or isolation is qualified here."""
    from datetime import UTC, datetime, timedelta

    from alveo.providers.runtimes import profiles
    from alveo.security import isolation

    root = tmp_path.resolve()
    program = root / "codex"
    program.write_text("test-only, never run")
    program.chmod(0o700)
    executable = profiles.discover_executable("codex", search_path=str(root))
    candidate = next(p for p in profiles.runtime_profiles() if p.profile_id == "codex-headless")
    binding = profiles.ProfileBinding(executable, "0.175.0", "a" * 64, "b" * 64)
    profile = isolation.WorkerProfile(
        replace(candidate, observation=binding),
        isolation.HostPlatform.current(),
        isolation.Boundary.ISOLATED_WORKER,
    )
    work = isolation.Workload.PLUGIN
    required = frozenset({"structured-output"})
    controls = frozenset(isolation.admit(profile, work, current=binding).unverified_controls)
    probe = isolation.Probe(candidate.profile_id, profile.host, profile.boundary, work, binding)
    now = datetime.now(UTC)
    end = now + timedelta(minutes=5)
    control = isolation.ControlReceipt(probe, controls, "c" * 64, now, end)
    flags = frozenset({"--cd", "--json", "--output-schema", "--sandbox"})
    runtime = isolation.RuntimeReceipt(probe, flags, required | {"sandbox"}, "d" * 64, now, end)

    def check(receipt=runtime, boundary=control, requested=required, current=binding):
        return isolation.admit(
            profile,
            work,
            current=current,
            required_capabilities=requested,
            verify=lambda observed: boundary,
            qualify=lambda observed: receipt,
        )

    assert check().admitted
    assert check().runtime_sha256 == "d" * 64
    for missing in (
        None,
        replace(runtime, expires_at=now),
        replace(runtime, observed_at=end),
        replace(runtime, evidence_sha256="invalid"),
        replace(runtime, probe=replace(probe, workload=isolation.Workload.HOOK)),
        replace(runtime, flags=flags - {"--sandbox"}),
        replace(runtime, capabilities=required),
        replace(runtime, capabilities=frozenset({"sandbox"})),
        replace(runtime, flags=set(flags)),
        replace(runtime, capabilities=set(required | {"sandbox"})),
    ):
        assert not check(missing).admitted
    assert "flag-missing:--sandbox" in check(replace(runtime, flags=flags - {"--sandbox"})).reasons
    assert not check(boundary=None).admitted
    assert not check(boundary=replace(control, passed=controls - {"network-egress"})).admitted
    assert not check(current=replace(binding, configuration_digest="f" * 64)).admitted
    assert not check(current=replace(binding, version=None)).admitted
    for name in ("approvals", "unlisted"):
        unsupported = replace(runtime, capabilities=runtime.capabilities | {name})
        assert not check(unsupported, requested=required | {name}).admitted

    def change_file(observed):
        program.write_text("replacement")
        return runtime

    assert not isolation.admit(
        profile,
        work,
        current=binding,
        verify=lambda observed: control,
        qualify=change_file,
    ).admitted
