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
# ADR-045. List individual executable cases so a new local contract
# in the same file is always mandatory until explicitly reviewed.
PROVISIONED_EXECUTION = {
    "tests/acceptance/test_evolving_029.py::"
    "test_delivery_keeps_all_prior_checks_and_rejects_regressions",
    "tests/acceptance/test_grouping_030.py::"
    "test_each_original_fails_and_reference_passes_both_suites",
    "tests/integration/test_project_balanced.py::test_installed_project_balanced",
    "tests/acceptance/test_astro_installed.py::test_real_astro_static_export",
    "tests/acceptance/test_astro_installed.py::test_real_astro_content_collections",
    "tests/acceptance/test_astro_balanced_installed.py::test_installed_astro_balanced",
    "tests/acceptance/test_start_installed.py::test_installed_balanced_delivery",
    "tests/contract/runtimes/test_astro.py::test_real_docker_protocol_fixture",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_assertion_failure_is_distinct_from_an_unverified_run",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_async_failure_after_last_interaction_fails",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_fresh_context_per_scenario_and_setting_with_real_interactions",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_horizontal_overflow_in_any_one_configuration_fails",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_invalid_page_cannot_pass_even_when_assertion_succeeds",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_transient_success_cannot_publish_screenshots_of_a_failed_save",
    "tests/contract/runtimes/test_frontend_browser.py::"
    "test_untrusted_asset_map_rejects_malformed_names_even_when_unused",
    "tests/contract/runtimes/test_frontend_build.py::test_build_failure_stops_before_chromium",
    "tests/contract/runtimes/test_frontend_build.py::test_documented_blog_menu_opens_in_next",
    "tests/contract/runtimes/test_frontend_build.py::"
    "test_next_builds_app_router_and_keeps_build_output_private",
    "tests/contract/runtimes/test_frontend_build.py::test_next_builds_pages_router",
    "tests/contract/runtimes/test_frontend_build.py::"
    "test_react_loads_typed_components_and_scoped_styles",
    "tests/contract/runtimes/test_frontend_build.py::test_react_root_entry_with_automatic_jsx",
    "tests/contract/runtimes/test_visual_checks.py::"
    "test_offline_capture_only_on_success_and_explicit_consent",
    "tests/contract/runtimes/test_web_runner.py::"
    "test_builds_browser_entries_and_counts_only_node_tests",
    "tests/contract/runtimes/test_web_runner.py::"
    "test_each_explicit_suite_must_report_complete_results",
    "tests/contract/runtimes/test_web_runner.py::test_html_reference_boundaries",
    "tests/contract/runtimes/test_web_runner.py::"
    "test_interrupted_worker_cannot_supply_a_verified_result",
    "tests/contract/runtimes/test_web_runner.py::test_one_suite_cannot_rewrite_later_tests",
    "tests/contract/runtimes/test_web_runner.py::test_static_checks_block_an_otherwise_green_suite",
    "tests/integration/test_frontend_delivery.py::test_two_next_routes_repeat_every_scenario",
    "tests/integration/test_web_delivery.py::test_disjoint_web_jobs_recheck_both_suites",
}
INSTALLED_EXECUTION = {
    "tests/acceptance/test_web_installed.py::test_installed_web_delivery[execute]",
    "tests/acceptance/test_visual_checks_installed.py::test_installed_private_review[execute]",
    "tests/acceptance/test_frontend_installed.py::test_frontend_wheel[execute-react]",
    "tests/acceptance/test_frontend_installed.py::test_frontend_wheel[execute-next]",
}
OFFLINE_PROBE = (
    "tests/live/test_scoped_skill_activation.py::"
    "test_optimized_python_refuses_probe_before_touching_the_host"
)


def exclusion_reason(node: str, *, native: bool) -> str | None:
    path = node.split("::", 1)[0]
    if node in INSTALLED_EXECUTION or node.partition("[")[0] in PROVISIONED_EXECUTION:
        return "Provisioned Docker execution"
    if node.partition("[")[0] in {
        "tests/test_universal_office.py::test_office_browser",
        "tests/test_live_browser.py::test_live_browser",
        "tests/test_operations_browser.py::test_operations_browser",
    } or node in {
        "tests/test_business_browser.py::test_company_browser",
        "tests/test_application_browser.py::test_application_browser",
        "tests/test_business_browser.py::test_library_navigation_rechecks_latest_revision",
        "tests/acceptance/test_office_browser.py::test_office_browser",
        "tests/acceptance/test_office_browser.py::test_office_decision_inbox",
        "tests/acceptance/test_delivery_metrics.py::test_efficiency_campaign_in_browser",
    }:
        return "Local Chromium installation"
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
    for case in observations.keys() - receipts.keys():
        obs = observations[case]
        if not isinstance(obs, dict) or obs.get("status") != "not-run" or "receipt" in obs:
            raise ValueError("Unexpected live evidence outside the selected profile.")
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
