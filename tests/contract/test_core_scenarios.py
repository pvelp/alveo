"""The Core collection is offline, explicit and fail-closed."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
NATIVE = {
    "tests/acceptance/test_aidlc_evolution.py::test_real_sensor_zero_exit_is_not_acceptance",
    "tests/integration/test_aidlc_upstream_contract.py::test_real_approved_local_cli",
}
COMPOSE = "tests/integration/sidecar/test_compose.py::"
RUNTIME = "tests/live/test_runtime_acceptance.py::"
CODEX = "tests/live/runtimes/test_codex.py::"
PROBE = "tests/live/test_scoped_skill_activation.py::"


def test_offline_plugin_probe_rejects_unverified_host_without_installing(tmp_path):
    script = ROOT / "tests/live/codex_plugin_probe.py"
    fake = tmp_path / "not-codex"
    fake.write_text("invalid")
    result = subprocess.run(
        [sys.executable, "-B", script, fake],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode != 0 and "Select the reviewed native Codex" in result.stderr
    assert list(tmp_path.iterdir()) == [fake]


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import verify_scenarios

    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(os, "environ", {"PATH": os.environ["PATH"]})
    monkeypatch.setattr(pytest, "main", lambda *a, **kw: pytest.fail("Unexpected test run"))
    return verify_scenarios


@pytest.fixture(scope="module")
def collection():
    output = subprocess.check_output(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"],
        cwd=ROOT,
        env={"PATH": os.environ["PATH"], "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        text=True,
        timeout=45,
    )
    return {line for line in output.splitlines() if line.startswith("tests/") and "::" in line}


def simulate(monkeypatch, collection, *, skip=None, problem=None):
    """Drive the report hooks without re-entering the suite or invoking native hosts."""

    def run(args, *, plugins):
        (reports,) = plugins
        assert os.environ["UV_OFFLINE"] == "1"
        assert not any(
            key.startswith(
                ("ALVEO_COMPOSE_", "ALVEO_TEST_CODEX_", "ALVEO_OPENBOT_LIVE_", "ALVEO_LIVE_")
            )
            for key in os.environ
        )
        items = [SimpleNamespace(nodeid=node) for node in sorted(collection)]
        reports.pytest_collection_modifyitems(items)
        if problem == "removed":
            items.pop(0)
        if problem == "collection-skip":
            reports.pytest_collectreport(SimpleNamespace(skipped=True))
        reports.pytest_collection_finish(SimpleNamespace(items=items))
        if problem == "partial":
            reports.pytest_deselected(items[:1])
        for item in items:
            for phase in ("setup", "call", "teardown"):
                outcome = "skipped" if phase == "call" and skip == item.nodeid else "passed"
                reports.results.record(item.nodeid, phase, outcome)
        if problem == "drift":
            monkeypatch.setattr("verify_scenarios.candidate_digest", lambda root: "f" * 64)
        return 0

    monkeypatch.setattr(pytest, "main", run)


def test_core_excludes_hosts_even_with_opt_ins_but_keeps_local_contracts(
    runner, monkeypatch, tmp_path, collection
):
    for key in (
        "ALVEO_COMPOSE_TEST",
        "ALVEO_TEST_CODEX_SKILL_BINARY",
        "ALVEO_OPENBOT_LIVE_PROFILE",
    ):
        monkeypatch.setenv(key, "1")
    monkeypatch.setenv("ALVEO_TEST_CODEX_NATIVE", "approved-disposable-worker")
    simulate(monkeypatch, collection)
    output = tmp_path / "report.json"
    assert runner.main([str(output), "--profile", "core"]) == 0
    report = json.loads(output.read_text())
    assert report["profile"] == "core" and report["local_journeys_complete"]
    assert report["required_observations"] == [] and report["campaign_status"] == "not-run"
    assert all(row["status"] == "not-run" for row in report["observations"].values())
    excluded = set(report["excluded_tests"])
    assert NATIVE <= excluded
    assert {node for node in collection if node.startswith(CODEX)} <= excluded
    assert "tests/live/sidecar/test_openbot.py::test_openbot" in excluded
    assert PROBE + "test_offline_codex_skill_lifecycle" in excluded
    assert PROBE + "test_optimized_python_refuses_probe_before_touching_the_host" not in excluded
    assert COMPOSE + "test_real_compose_startup_and_ag_ui" in excluded
    assert COMPOSE + "test_resolved_configuration" in excluded
    local_compose = {
        COMPOSE + "test_demo_is_isolated_and_bound_only_to_loopback",
        COMPOSE + "test_demo_provisions_private_state_and_serves_ag_ui",
        COMPOSE + "test_demo_runtime_excludes_build_tools",
    }
    assert {node for node in collection - excluded if node.startswith(COMPOSE)} == local_compose
    assert report["files"][COMPOSE[:-2]] == {"pass": len(local_compose)}
    assert not any(node.startswith(RUNTIME) for node in excluded)
    assert all(row["passed"] and row["local"] == "pass" for row in report["journeys"])
    assert len(report["journeys"]) == 13


@pytest.mark.parametrize(
    "problem",
    ["native-skip", "native-missing", "skip", "partial", "removed", "collection-skip", "drift"],
)
def test_core_refuses_incomplete_runs(runner, monkeypatch, tmp_path, collection, problem):
    monkeypatch.setenv("ALVEO_TEST_AIDLC_BINARY", "/selected/aidlc")
    monkeypatch.setenv("ALVEO_TEST_AIDLC_RUNTIME", "/selected/archive")
    native = sorted(NATIVE)[0]
    # Even a skip outside of the journey mapping invalidates the run.
    skip = {
        "native-skip": native,
        "skip": PROBE + "test_optimized_python_refuses_probe_before_touching_the_host",
    }.get(problem)
    simulate(
        monkeypatch,
        collection - ({native} if problem == "native-missing" else set()),
        skip=skip,
        problem=problem,
    )
    output = tmp_path / "report.json"
    assert runner.main([str(output), "--profile", "core"]) == 1
    report = json.loads(output.read_text())
    assert not report["local_journeys_complete"]
    assert NATIVE.isdisjoint(report["excluded_tests"])


def test_core_requires_both_native_inputs_and_refuses_live_campaign(runner, monkeypatch, tmp_path):
    args = [str(tmp_path / "report.json"), "--profile", "core"]
    monkeypatch.setenv("ALVEO_TEST_AIDLC_RUNTIME", "/selected/archive")
    with pytest.raises(SystemExit) as invalid:
        runner.main(args)
    assert invalid.value.code == 2
    monkeypatch.delenv("ALVEO_TEST_AIDLC_RUNTIME")
    monkeypatch.setenv("ALVEO_LIVE_EVIDENCE", str(tmp_path))
    monkeypatch.setenv("ALVEO_LIVE_CAMPAIGN_SHA256", "a" * 64)
    with pytest.raises(SystemExit) as invalid:
        runner.main(args)
    assert invalid.value.code == 2


def test_managed_without_campaign_cannot_qualify(runner, tmp_path):
    output = tmp_path / "report.json"
    assert runner.main([str(output), "--profile", "core-codex"]) == 1
    report = json.loads(output.read_text())
    assert report["pytest_exit"] is None and not report["local_journeys_complete"]
    assert report["campaign_status"] == "not-run"
    assert report["required_observations"] == [
        "codex",
        "skill-codex",
        "speckit-codex",
        "work-codex",
    ]


@pytest.mark.parametrize("drift", [False, True])
def test_managed_rechecks_exactly_four_signed_observations(
    runner, monkeypatch, tmp_path, collection, drift
):
    import hashlib

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    monkeypatch.syspath_prepend(str(ROOT / "tests"))
    from live.test_runtime_acceptance import signed

    names = {"codex", "skill-codex", "speckit-codex", "work-codex"}
    keys = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    candidate = runner.candidate_digest(ROOT)
    for name in sorted(names):
        plan, record, sign = signed(tmp_path, name, identities=keys)
        plan = plan.model_copy(update={"candidate": candidate})
        encoded = sign(record.model_copy(update={"campaign": plan.digest}))
        (tmp_path / f"{name}.json").write_bytes(encoded)
    campaign = plan.model_dump_json().encode()
    (tmp_path / "campaign.json").write_bytes(campaign)
    monkeypatch.setenv("ALVEO_LIVE_EVIDENCE", str(tmp_path.resolve()))
    monkeypatch.setenv("ALVEO_LIVE_CAMPAIGN_SHA256", hashlib.sha256(campaign).hexdigest())
    simulate(monkeypatch, collection)
    if drift:
        run = pytest.main

        def change(*args, **kwargs):
            status = run(*args, **kwargs)
            (tmp_path / "codex-invocation").write_bytes(b"drift")
            return status

        monkeypatch.setattr(pytest, "main", change)
    output = tmp_path / "report.json"
    assert runner.main([str(output), "--profile", "core-codex"]) == int(drift)
    report = json.loads(output.read_text())
    assert report["campaign_status"] == ("fail" if drift else "verified")
    verified = {k for k, v in report["observations"].items() if "receipt" in v}
    assert verified == (set() if drift else names)


def test_company_browser_checks_require_chromium_but_local_checks_remain_in_core(collection):
    from alveo.quality.profiles import exclusion_reason
    from alveo.quality.scenarios import JOURNEYS

    prefix = "tests/test_business_browser.py::"
    browser = {
        prefix + "test_company_browser",
        prefix + "test_library_navigation_rechecks_latest_revision",
        "tests/test_application_browser.py::test_application_browser",
    }
    local = {n for n in collection if n.startswith("tests/test_daily_brief.py::")}
    for kind in ("export", "metrics", "import", "delivery"):
        filename = f"tests/test_application_{kind}.py"
        checks = {n for n in collection if n.startswith(filename + "::")}
        assert checks and filename in JOURNEYS[5]
        local.update(checks)
    assert browser <= collection and local
    for native in (True, False):
        for node in browser:
            assert exclusion_reason(node, native=native) == "Local Chromium installation"
            assert exclusion_reason(node + "[local-contract]", native=native) is None
        assert not any(exclusion_reason(node, native=native) for node in local)
        assert exclusion_reason(prefix + "test_local_contract", native=native) is None


def test_external_execution_is_explicit_and_never_waives_previews(collection):
    from alveo.quality.profiles import exclusion_reason

    def reason(node):
        return exclusion_reason(node, native=False)

    preview = {n for n in collection if "_installed.py::" in n and "[preview" in n}
    execution = {n for n in collection if "_installed.py::" in n and "[execute" in n}
    assert len(preview) == len(execution) == 4
    assert not any(reason(n) for n in preview)
    assert all(reason(n) for n in execution)
    assert reason("tests/acceptance/test_office_browser.py::test_office_browser")
    assert reason("tests/acceptance/test_office_browser.py::test_office_decision_inbox")
    assert reason("tests/acceptance/test_delivery_metrics.py::test_efficiency_campaign_in_browser")
    for module, execution_name, local_name in (
        (
            "evolving_029",
            "test_delivery_keeps_all_prior_checks_and_rejects_regressions",
            "test_revisions_extend_the_frozen_parcel_product",
        ),
        (
            "grouping_030",
            "test_each_original_fails_and_reference_passes_both_suites",
            "test_three_independent_edits_with_hidden_grading",
        ),
    ):
        prefix = f"tests/acceptance/test_{module}.py::"
        assert {prefix + execution_name, prefix + local_name} <= collection
        assert reason(prefix + execution_name) == "Provisioned Docker execution"
        assert not reason(prefix + local_name)
        assert not reason(prefix + "test_new_guard")
    assert not reason("tests/acceptance/test_delivery_metrics.py::test_new_guard")
    assert not reason("tests/acceptance/test_office_browser.py::test_other")
    assert not reason("tests/contract/runtimes/test_frontend_browser.py::test_new_guard")
    assert reason("tests/acceptance/test_astro_installed.py::test_real_astro_content_collections")
    assert not reason("tests/acceptance/test_astro_installed.py::test_new_guard")
    assert reason(
        "tests/acceptance/test_astro_balanced_installed.py::test_installed_astro_balanced"
    )
    assert not reason("tests/acceptance/test_astro_balanced_installed.py::test_new_guard")
    assert not reason(
        "tests/contract/runtimes/test_astro.py::test_installed_preview_loads_runner_and_validates_cache"
    )


def test_daily_coordination_and_learning_survive_in_the_offline_journeys():
    from alveo.quality.scenarios import JOURNEYS

    for name in ("specialist_wave", "office_assignments", "team_office"):
        assert f"tests/integration/test_{name}.py" in JOURNEYS[5]
    assert "tests/integration/test_learning_discovery.py" in JOURNEYS[12]
    assert "tests/acceptance/test_workspace_installed.py" in JOURNEYS[13]


def test_checkpoint_and_delivery_checks_are_in_the_owning_journeys():
    from alveo.quality.scenarios import JOURNEYS

    for case in (
        "milestone",
        "astro_balanced",
        "group_advance",
        "coordinator_waves",
        "coordinator_decisions",
        "repair_context",
        "chat_conflicts",
        "chat_planning",
        "office_chat_selection",
        "github_ci",
    ):
        assert f"tests/integration/test_{case}.py" in JOURNEYS[5]
    assert "tests/integration/test_learning_delivery.py" in JOURNEYS[12]


def test_journey_cannot_pass_with_an_unobserved_delivery_or_review():
    from alveo.quality.scenarios import JOURNEYS, summarize

    required = {
        1: ("integration/test_install_skill",),
        5: (
            "integration/test_ci_repair",
            "integration/test_dynamic_staffing",
            "integration/test_work_orders",
            "integration/test_portable_context",
            "integration/test_workforce_resume",
            "integration/test_portable_team_catalog",
            "orchestration/test_advisor_models",
            "integration/test_milestone_resume",
            "integration/test_milestone_delivery",
            "integration/test_foreground_coordinator",
            "integration/test_chat_accept",
        ),
        7: ("integration/test_operator_review",),
        9: ("integration/test_desktop_opinion",),
        11: (
            "contract/test_linux_install",
            "contract/test_wsl_evidence",
            "integration/test_uv_install",
            "acceptance/test_published_install",
        ),
        12: (
            "integration/test_evolution_setup",
            "integration/test_daily_learning",
            "integration/test_chat_learning",
            "integration/test_operator_review",
            "acceptance/test_paired_review",
        ),
        13: ("integration/test_workspace_list", "integration/test_feature_context_isolation"),
    }
    for journey, paths in required.items():
        results = {file: ["pass"] for file in JOURNEYS[journey]}
        for name in paths:
            file = f"tests/{name}.py"
            remaining = {key: value for key, value in results.items() if key != file}
            report = summarize(journey, remaining, before="a" * 64, after="a" * 64)
            assert report.missing == (file,)
            assert report.local == "not-run"


def test_core_keeps_local_work_and_separates_only_chromium():
    from alveo.quality.profiles import exclusion_reason
    from alveo.quality.scenarios import JOURNEYS

    for name, case in (
        ("live_browser", "live_browser"),
        ("business_browser", "company_browser"),
        ("operations_browser", "operations_browser"),
        ("universal_office", "office_browser"),
    ):
        node = f"tests/test_{name}.py::test_{case}"
        assert exclusion_reason(node, native=False) == "Local Chromium installation"
        assert not exclusion_reason(node + "_preview", native=False)
    assert "tests/test_universal_start.py" in JOURNEYS[1]
    assert "tests/acceptance/test_start_installed.py" in JOURNEYS[1]
    assert "tests/test_universal_office.py" in JOURNEYS[5]


def test_release_fingerprint_binds_the_application_contract_and_executable_producer(monkeypatch):
    from alveo.quality import scenarios

    selected = set()

    def capture(root, paths):
        selected.update(paths)
        return "f" * 64

    monkeypatch.setattr(scenarios, "fingerprint", capture)
    scenarios.candidate_digest(ROOT)
    for name in ("application-export.md", "example_export.py"):
        assert "specs/037-business-portfolio/contracts/" + name in selected
