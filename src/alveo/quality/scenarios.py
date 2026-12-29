"""Reproducible local evidence for the release journeys in the Spec Kit plan."""

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from alveo.config.models import ConfigModel
from alveo.learning.evolution import EvolutionJournal
from alveo.learning.imports import NATIVE
from alveo.orchestration.packages import require_admissible_package
from alveo.orchestration.profile import read_upstream_catalog
from alveo.orchestration.runs import _digest
from alveo.providers.specs.aidlc_bridge import AidlcSpecBinding, bind_speckit_lifecycle
from alveo.quality.drift import Digest
from alveo.quality.evidence import Outcome
from alveo.security.intake import _read_file


def _cases(folder: str, names: str) -> tuple[str, ...]:
    return tuple(f"tests/{folder}/test_{name}.py" for name in names.split())


JOURNEYS: dict[int, tuple[str, ...]] = {
    1: _cases(
        "integration",
        "uv_install install_skill doctor setup_parity setup_manifest project_lifecycle "
        "bootstrap_preimage package_commands package_recovery alveo_migration "
        "start_interactive start_dispatch start_stack local_client start_workforce "
        "team_library chat_entry",
    )
    + _cases("contract", "ai_bootstrap schema stack_advice")
    + _cases("acceptance", "start_installed start_interactive_installed plugin_entry_installed")
    + ("tests/test_universal_start.py",),
    2: _cases(
        "integration",
        "attach_ownership canonical_adoption feature_context_isolation "
        "canonical_task_updates speckit_workflow_dispatch brief_authoring",
    )
    + _cases("contracts", "speckit_provider speckit_extension_boundary")
    + _cases("contract", "speckit_tasks speckit_context brief"),
    3: _cases(
        "integration",
        "sdd_lifecycle scoped_sdd_execution canonical_drift release_gates "
        "run_planning knowledge_reconcile",
    )
    + _cases("orchestration", "package_staleness integrated_acceptance")
    + _cases("acceptance", "release_record platform_and_canon"),
    4: _cases("integration", "discovery spec_provider_migration project_manifest_refs")
    + _cases("contract", "alternate_spec_providers")
    + _cases("contracts", "backlog_sync canonical_ports"),
    5: _cases(
        "orchestration",
        "multi_repo_scopes schedule_budget team_decisions leases_and_cancel "
        "budget_accounting integrated_acceptance effect_crash_windows package_staleness "
        "repair_exhaustion restore_and_ownership schedule_journal workflow_templates "
        "batch_selection batch_journal advisor_models",
    )
    + _cases(
        "integration",
        "workspace_team openbot_batch coordinator same_chat "
        "specialist_wave office_assignments team_office office_chat_selection "
        "coordinator_waves coordinator_decisions milestone group_advance repair_context "
        "chat_planning chat_conflicts github_ci astro_balanced project_balanced "
        "milestone_delivery foreground_coordinator chat_accept chat_cycle office_inbox "
        "milestone_checkpoints detached_coordinator team_memory worker_quality "
        "notifications office_controls control_room office_dashboard peer_assistance "
        "dynamic_staffing milestone_resume ci_repair "
        "work_orders portable_context workforce_resume portable_team_catalog team_endurance",
    )
    + _cases(
        "contract/runtimes",
        "astro_scope astro_snapshot project_adapter project_checks project_scope",
    )
    + _cases("integration", "company_office company_journey workspace_integrity")
    + tuple(
        f"tests/test_{name}.py"
        for name in (
            "universal_office",
            "company_intelligence",
            "business_twin",
            "company_replay",
            "workforce",
            "portfolio",
            "business_reports",
            "application_export",
            "application_metrics",
            "application_import",
            "application_delivery",
            "company_dashboard",
            "daily_brief",
        )
    ),
    6: _cases("integration", "solo_mode finance_csv finance_schedule finance_reporting")
    + _cases("unit", "finance_ledger"),
    7: _cases(
        "integration",
        "superpowers_speckit locked_skill_lifecycle power_authoring "
        "power_permission_boundary learning_sanitization learning_promotion learning_transfer "
        "adopt_procedure portable_registry_bundle operator_review competency_comparison",
    )
    + _cases("contracts", "superpowers_profile registry_resolution power_manifest")
    + _cases("contract", "learning_evals"),
    8: _cases(
        "integration",
        "knowledge_acl derived_outputs release_claims knowledge_reconcile workspace_dashboard",
    )
    + _cases("contract", "knowledge_queries")
    + _cases("acceptance", "workflows_and_knowledge"),
    9: _cases(
        "contract/sidecar", "ag_ui http_api openbot_package mcp cursors registration_observations"
    )
    + _cases("integration", "desktop_opinion optional_clients")
    + _cases("integration/sidecar", "run_events operator_ui openbot_connection compose")
    + _cases(
        "contract/runtimes",
        "profile_admission codex codex_client desktop claude evidence_matrix local_model",
    ),
    10: _cases("live", "runtime_acceptance")
    + _cases(
        "security",
        "acceptance_gates audit_integrity broker_boundary grant_lifecycle "
        "human_gates network_and_audience policy_order principal_scope privacy_flow "
        "safe_intake worker_profile",
    )
    + _cases(
        "orchestration", "hook_replay effect_crash_windows leases_and_cancel restore_and_ownership"
    )
    + _cases("integration/runtimes", "process_boundary"),
    11: _cases("acceptance", "release_record release_artifacts documentation published_install")
    + _cases(
        "contract",
        "distribution_checksums core_distribution core_scenarios linux_core "
        "linux_install wsl_evidence",
    )
    + _cases("integration", "registry_distribution uv_install"),
    12: _cases("orchestration", "aidlc_lifecycle")
    + _cases(
        "integration",
        "aidlc_spec_kit_authority aidlc_upstream_contract evolution_capture "
        "evolution_power_reuse learning_transfer learning_discovery "
        "learning_delivery daily_learning chat_learning operator_review evolution_setup "
        "learning_practices",
    )
    + _cases("acceptance", "aidlc_evolution paired_review"),
    # CR v2.1 baseline and isolation regression, reported separately from the original twelve.
    13: _cases(
        "integration",
        "installed_workspace workspace_setup workspace_cli workspace_binding workspace_list "
        "workspace_context workspace_employees employee_profiles workspace_team "
        "feature_context_isolation "
        "workspace_inventory workspace_sources workspace_dashboard vault_discovery "
        "canonical_drift context_assembly context_resume context_usage learning_sanitization "
        "registry_commands registry_authoring setup_parity alveo_migration release_claims",
    )
    + _cases("integration/runtimes", "exchange delivery task_packet packet_store")
    + _cases("acceptance", "context_benchmark context_rot workspace_installed delivery_metrics"),
}


def fingerprint(root: Path, paths: Iterable[str]) -> str:
    digest = hashlib.sha256()
    for name in sorted(paths):
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or path.as_posix() != name:
            raise ValueError("Expected relative candidate paths.")
        data = _read_file(root / path, 16 * 1024 * 1024)
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


def candidate_digest(root: Path) -> str:
    """Include new and dirty product files. Never read credentials, caches or Git metadata."""
    files = {
        "uv.lock",
        "pyproject.toml",
        ".specify/tooling/uv.lock",
        ".specify/memory/constitution.md",
        ".gitlab-ci.yml",
        "LICENSE",
        "README.md",
        "README.ru.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        # Include the two hidden client manifests, never a private .mcp.json.
        "integrations/README.md",
        "integrations/codex/.agents/plugins/marketplace.json",
        "integrations/codex/plugins/alveo/.codex-plugin/plugin.json",
        "integrations/codex/plugins/alveo/skills/alveo-start/SKILL.md",
        "integrations/codex/setup.py",
        "integrations/codex/mcp.example.json",
        "integrations/openclaw/mcp.example.json",
        "integrations/lobster/status.lobster",
        "specs/014-universal-integration/measurements.md",
        "specs/014-universal-integration/evidence/startup.json",
        "specs/014-universal-integration/evidence/startup-default.json",
        "specs/037-business-portfolio/contracts/application-export.md",
        "specs/037-business-portfolio/contracts/example_export.py",
    }
    for metadata in ("CHANGELOG.md", ".release-please-manifest.json", "release-please-config.json"):
        if (root / metadata).exists() or (root / metadata).is_symlink():
            files.add(metadata)
    for folder in (
        "src/alveo",
        "tests",
        "scripts",
        "schemas",
        "examples",
        ".github/workflows",
        ".specify/templates",
        ".agents/skills",
        "docs",
    ):
        base = root / folder
        if base.is_symlink() or not base.is_dir():
            raise ValueError("Missing or linked verification inputs.")
        for path in base.rglob("*"):
            if any(
                part.startswith(".") or part == "__pycache__"
                for part in path.relative_to(base).parts
            ):
                continue
            if path.is_symlink():
                raise ValueError("Linked verification inputs are unavailable.")
            if path.is_file() and path.suffix not in {".key", ".pem", ".pyc", ".sqlite", ".log"}:
                files.add(path.relative_to(root).as_posix())
    for directory in (root / "specs").glob("[0-9][0-9][0-9]-*"):
        for leaf in ("spec.md", "plan.md", "tasks.md"):
            files.add((directory / leaf).relative_to(root).as_posix())
    files.add("specs/008-knowledge/evidence/context-benchmark.json")
    files.add("specs/008-knowledge/evidence/context-rot.json")
    return fingerprint(root, files)


class JourneyReport(ConfigModel):
    candidate: Digest
    scenario: int
    local: Outcome
    passed: int
    failed: int
    skipped: int
    missing: tuple[str, ...]


def summarize(
    index: int, outcomes: Mapping[str, Sequence[str]], *, before: str, after: str
) -> JourneyReport:
    files = JOURNEYS[index]
    absent = tuple(path for path in files if not outcomes.get(path))
    totals = Counter(status for path in files for status in outcomes.get(path, ()))
    if totals.keys() - {"pass", "skip", "fail", "not-run"}:
        raise ValueError("Unrecognized scenario outcome.")
    status: Outcome = "pass"
    if before != after or totals["fail"]:
        status = "fail"
    elif absent or totals["not-run"]:
        status = "not-run"
    elif totals["skip"]:
        status = "skip"
    return JourneyReport(
        candidate=before,
        scenario=index,
        local=status,
        passed=totals["pass"],
        failed=totals["fail"],
        skipped=totals["skip"],
        missing=absent,
    )


def upstream_assets(root: Path) -> dict[str, str | int]:
    """Read the actual upstream stage bytes without executing repository code."""
    catalog = json.loads(read_upstream_catalog())
    stages = catalog["stages"]
    if catalog["commit"] != NATIVE or catalog["release"] != "2.12.0" or len(stages) != 33:
        raise ValueError("Unexpected AI-DLC catalog revision.")
    for stage in stages:
        path = Path(stage["source_path"])
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Invalid upstream path.")
        try:
            data = _read_file(root / path, 2 * 1024 * 1024)
        except OSError:
            raise ValueError("Missing native stage evidence.") from None
        if hashlib.sha256(data).hexdigest() != stage["sha256"]:
            raise ValueError("The selected upstream does not match the catalog.")
    return {"commit": NATIVE, "release": catalog["release"], "verified_stages": len(stages)}


def evolution_witness(
    journal: EvolutionJournal, pin: str, reviewed: str, binding: AidlcSpecBinding
) -> dict[str, str]:
    """Join the current sole provider with an actual retained scheduler acceptance."""

    def check() -> None:
        current = bind_speckit_lifecycle(
            journal.feed.root, binding.feature.feature, binding.task, depth=binding.depth
        )
        if (
            current != binding
            or current.upstream_revision != NATIVE
            or current.stages[-1].id != "evolution"
            or not current.stages[-1].approval_required
        ):
            raise ValueError("The current lifecycle differs from the accepted feature.")

    check()
    grant = journal._grant(pin)
    if (grant.feature, grant.task, grant.upstream) != (
        binding.feature.feature,
        binding.task,
        "native",
    ):
        raise ValueError("The capture originates in a different task.")
    source = journal.experience_ref(pin, reviewed)
    _, state = journal._accepted(grant)
    require_admissible_package(journal.feed._store, state.package)
    run = journal.feed._store.get_event(journal.feed.scope, state.package.run_id)
    route = json.loads(run.payload_json)["lifecycle_binding"] if run else {}
    if (
        route.get("checkpoint_owner") != "alveo"
        or route.get("depth") != binding.depth
        or route.get("route_sha256") != _digest([stage.to_dict() for stage in binding.stages])
    ):
        raise ValueError("The capture does not attest this workflow route.")
    frozen = state.package.frozen_inputs
    if frozen is None or frozen.registration_instance != binding.registration:
        raise ValueError("Changed project registration.")
    check()
    return {
        "source": source.source_sha256,
        "capture": reviewed,
        "binding": binding.digest,
        "upstream": NATIVE,
        "package": frozen.digest,
    }


class Collection:
    """Track every collected case, including setup and teardown failures."""

    def __init__(self) -> None:
        self._states: dict[str, dict[str, str]] = {}

    def collect(self, ids: Iterable[str]) -> None:
        for node in ids:
            if node in self._states:
                raise ValueError("Duplicate test identity.")
            self._states[node] = {}

    def record(self, node: str, phase: str, outcome: str) -> None:
        if (
            node not in self._states
            or phase in self._states[node]
            or phase not in {"setup", "call", "teardown"}
            or outcome not in {"passed", "skipped", "failed"}
        ):
            raise ValueError("Unrecognized or repeated test result.")
        self._states[node][phase] = outcome

    def outcomes(self) -> dict[str, tuple[str, ...]]:
        by_file: dict[str, list[str]] = {}
        for node, states in self._states.items():
            status = "pass"
            if "failed" in states.values():
                status = "fail"
            elif "skipped" in states.values():
                status = "skip"
            elif len(states) != 3:
                status = "not-run"
            by_file.setdefault(node.split("::", 1)[0], []).append(status)
        return {key: tuple(items) for key, items in by_file.items()}

    def digest(self) -> str:
        return _digest(self._states)


def complete_run(
    outcomes: Mapping[str, Sequence[str]],
    *,
    exit_status: int,
    partial: bool,
    before: str,
    after: str,
) -> bool:
    """A signed receipt cannot override an observed failure or incomplete collection."""
    return (
        bool(outcomes)
        and not partial
        and exit_status == 0
        and before == after
        and all(
            cases and all(item in {"pass", "skip"} for item in cases) for cases in outcomes.values()
        )
    )
