# Tasks: Quality, packaging and releases

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Verify the full product

- [ ] T001 [US1] Deliver FR-011-001 in `src/alveo/quality/evidence.py` and `src/alveo/quality/converge.py`. Verify SC-011-001 with `uv run --locked pytest tests/integration/test_release_gates.py` and record that stale or absent proof blocks acceptance and signed owner approval only permits policy-authorized waivers.
- [ ] T002 [US1] Deliver FR-011-002 in `src/alveo/quality/scenarios.py`. Verify SC-011-002 with `uv run --locked pytest tests/acceptance/test_platform_and_canon.py` and record that acceptance scenarios 1–4 pass with current artifact versions and real SDD invocations where required.
- [ ] T003 [US1] Deliver FR-011-003 in `src/alveo/quality/scenarios.py`. Verify SC-011-003 with `uv run --locked pytest tests/acceptance/test_workflows_and_knowledge.py` and record that acceptance scenarios 5–8 pass on an integrated revision with deterministic protection checks and evidence.
- [ ] T004 [US1] Deliver FR-011-004 in `src/alveo/quality/live.py`. Verify SC-011-004 with `uv run --locked pytest tests/live/test_runtime_acceptance.py` and record that acceptance scenarios 9–10 emit local and live receipts, and missing live preconditions remain visible as not run.
- [ ] T008 [US1] Deliver FR-011-008 in `src/alveo/quality/scenarios.py`. Verify SC-011-008 with `uv run --locked pytest tests/acceptance/test_aidlc_evolution.py` and attach provenance, canonical ownership, backend qualification and Evolution isolation receipts.

## User Story 2 — Ship installable and maintainable artifacts

- [ ] T005 [US2] Deliver FR-011-005 in `pyproject.toml`, `.github/workflows/` and `.gitlab-ci.yml`. Verify SC-011-005 with `uv run --locked pytest tests/acceptance/test_release_artifacts.py` and record that isolated uv installs and artifact digests validate published intent on each target platform, with offline mandatory checks separate from opt-in vendor checks.
- [ ] T006 [US2] Deliver FR-011-006 in `README.md`, `SECURITY.md`, `CONTRIBUTING.md` and `docs/`. Verify SC-011-006 with `uv run --locked pytest tests/acceptance/test_documentation.py` and record that doc examples invoke real installed command paths and generated schema/API references match the integrated release.
- [ ] T007 [US2] Deliver FR-011-007 in `src/alveo/quality/release.py` and `docs/releases/`. Verify SC-011-007 with `uv run --locked pytest tests/acceptance/test_release_record.py` and record that acceptance scenario 11 proves completeness and a prepared record cannot claim publication or untested capabilities.

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.

[Offline coordinator and distribution evidence](evidence/offline-coordinator.md).

[Standalone completion and local protocol evidence](evidence/sidecar-standalone.md).

[GitHub source publication preflight](evidence/source-publication-preflight.md).
