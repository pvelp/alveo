"""Mandatory qualification boundaries for an owner-selected release scope."""

from typing import Literal

type Profile = Literal["core", "core-codex", "full"]


NATIVE = {
    "tests/acceptance/test_aidlc_evolution.py::test_real_sensor_zero_exit_is_not_acceptance",
    "tests/integration/test_aidlc_upstream_contract.py::test_real_approved_local_cli",
}
DOCKER = {
    "tests/integration/sidecar/test_compose.py::test_resolved_configuration",
    "tests/integration/sidecar/test_compose.py::test_real_compose_startup_and_ag_ui",
}
OFFLINE_PROBE = (
    "tests/live/test_scoped_skill_activation.py::"
    "test_optimized_python_refuses_probe_before_touching_the_host"
)


def exclusion_reason(node: str, *, native: bool) -> str | None:
    path = node.split("::", 1)[0]
    if node in DOCKER:
        return "Docker Compose deployment"
    if node in NATIVE and not native:
        return "Native AI-DLC not selected"
    if (
        path.startswith("tests/live/")
        and path != "tests/live/test_runtime_acceptance.py"
        and node != OFFLINE_PROBE
    ):
        return "Separate host or signed observation check"
    return None


def live_profiles(profile: str) -> frozenset[str]:
    if profile == "core":
        return frozenset()
    if profile == "core-codex":
        return frozenset({"codex", "speckit-codex", "skill-codex", "work-codex"})
    if profile == "full":
        from alveo.quality.live import REQUIRED

        return frozenset(REQUIRED)
    raise ValueError("Unknown qualification profile.")


_HOSTS = {
    "macos-arm64": ("Darwin", "arm64"),
    "linux-arm64": ("Linux", "aarch64"),
    "linux-x86-64": ("Linux", "x86_64"),
}


def required_checks(profile: str) -> dict[str, str]:
    checks = {
        "local-suite": "deterministic",
        "security-suite": "security",
        "dependency-scan": "security",
        "secret-scan": "security",
        "artifact-attestation": "security",
        **dict.fromkeys(_HOSTS, "platform"),
        **dict.fromkeys(("live-" + case for case in sorted(live_profiles(profile))), "live"),
    }
    if profile == "full":
        checks.update({"wsl2": "platform", "oci-scan": "security", "compose": "protocol"})
    return checks


def _document(raw: bytes) -> dict[str, object]:
    from alveo.config.loader import decode_document

    result = decode_document(raw, as_json=True)
    if not isinstance(result, dict):
        raise ValueError("Expected a verification object.")
    return result


def verify_suite(raw: bytes, profile: str, candidate: str, receipts: dict[str, str]) -> None:
    from alveo.quality.scenarios import JOURNEYS

    data = _document(raw)
    journeys = data.get("journeys")
    observations = data.get("observations")
    files = data.get("files")
    excluded = data.get("excluded_tests")
    if (
        data.get("schema_version") != 1
        or data.get("partial_collection") is not False
        or not isinstance(excluded, dict)
        or data.get("profile") != profile
        or data.get("candidate") != candidate
        or data.get("after") != candidate
        or data.get("local_journeys_complete") is not True
        or type(data.get("pytest_exit")) is not int
        or data["pytest_exit"] != 0
        or data.get("required_observations") != sorted(live_profiles(profile))
        or data.get("campaign_status") != ("verified" if receipts else "not-run")
        or receipts.keys() != live_profiles(profile)
        or not isinstance(observations, dict)
        or not isinstance(files, dict)
        or not isinstance(journeys, list)
        or len(journeys) != len(JOURNEYS)
    ):
        raise ValueError("Incomplete scenario report for the reviewed candidate.")
    for node, reason in excluded.items():
        if profile == "full" or not reason or reason != exclusion_reason(node, native=False):
            raise ValueError("Unexpected scenario exclusion.")
    for counts in files.values():
        allowed = {"pass", "skip"} if profile == "full" else {"pass"}
        if (
            not isinstance(counts, dict)
            or not counts
            or not counts.keys() <= allowed
            or any(type(value) is not int or value < 1 for value in counts.values())
        ):
            raise ValueError("Invalid or unsuccessful scenario file.")
    for case, digest in receipts.items():
        obs = observations.get(case)
        if not isinstance(obs, dict) or obs.get("status") != "pass" or obs.get("receipt") != digest:
            raise ValueError("The live scenario receipts changed.")
    for index, row in zip(JOURNEYS, journeys, strict=True):
        passed = 0
        for path in JOURNEYS[index]:
            counts = files.get(path)
            if (
                not isinstance(counts, dict)
                or counts.keys() != {"pass"}
                or type(counts["pass"]) is not int
                or counts["pass"] < 1
            ):
                raise ValueError("Every required journey file needs a clean run.")
            passed += counts["pass"]
        if row != dict(
            candidate=candidate,
            scenario=index,
            local="pass",
            passed=passed,
            failed=0,
            skipped=0,
            missing=[],
        ):
            raise ValueError("Incomplete or inconsistent local journey.")


def verify_installations(
    raw: bytes, profile: str, host: str, version: str, packages: dict[str, str]
) -> None:
    expected = packages.copy()
    system, machine = _HOSTS[host]
    for line in raw.splitlines():
        row = _document(line)
        name = row.get("artifact")
        sqlite = row.get("sqlite")
        if (
            not isinstance(name, str)
            or name not in expected
            or row.get("artifact_sha256") != expected.pop(name)
            or row.get("version") != f"alveo {version}"
            or row.get("platform") != {"system": system, "machine": machine}
            or row.get("profile") != (None if profile == "full" else "core")
            or not isinstance(sqlite, dict)
            or sqlite.get("concurrent_wal_version_check") != "pass"
            or any(
                row.get(k) != "pass"
                for k in (
                    "scoped_commands",
                    "workspace_portability",
                    "definition_authoring",
                    "standalone_ledger",
                    "project_references",
                )
            )
        ):
            raise ValueError("Installation does not match the reviewed platform and package.")
    if expected:
        raise ValueError("Each platform needs both installations.")


INSTALLS = "tests/integration/test_uv_install.py"
ARTIFACTS = "tests/acceptance/test_release_artifacts.py"
WSL_CASES = (
    {
        f"{INSTALLS}::test_cli_can_report_version_outside_source_tree",
        f"{INSTALLS}::test_cli_help_lists_installed_local_commands",
        f"{INSTALLS}::test_cli_help_puts_the_daily_workflow_before_specialized_tools",
        f"{INSTALLS}::test_doctor_is_offline_and_reports_unconfigured_execution",
        f"{INSTALLS}::test_explicit_zsh_completion_works_without_shell_autodetection",
        f"{ARTIFACTS}::test_verification_rejects_replaced_wheel_with_regenerated_local_manifest",
        f"{ARTIFACTS}::test_sidecar_closure_uses_only_hashes_in_the_project_lock",
        f"{ARTIFACTS}::test_detached_release_signature_needs_correct_key_and_current_bytes",
        f"{ARTIFACTS}::test_optional_components_and_licenses_match_release_inputs",
    }
    | {
        f"{INSTALLS}::test_clean_uv_tool_store[{source}]"
        for source in ("checkout", "git", "wheel", "sdist")
    }
    | {
        f"{ARTIFACTS}::test_pinned_distribution_rejects_byte_drift[{pattern}]"
        for pattern in (
            "*.whl",
            "*.tar.gz",
            "sbom.cdx.json",
            "constraints.txt",
            "sidecar-requirements.txt",
        )
    }
)


def verify_wsl_receipt(raw: bytes, candidate: str, revision: str, packages: dict[str, str]) -> None:
    data = _document(raw)
    kernel = data.get("kernel")
    passed = data.get("passed")
    if (
        data.get("schema_version") != 1
        or data.get("candidate") != candidate
        or data.get("base_revision") != revision
        or not isinstance(kernel, str)
        or "microsoft-standard-wsl2" not in kernel.lower()
        or data.get("packages") != packages
        or not isinstance(passed, list)
        or not all(isinstance(node, str) for node in passed)
        or not WSL_CASES.issubset(passed)
    ):
        raise ValueError("Missing or stale protected WSL2 host evidence.")
