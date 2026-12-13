# Tasks: Quality, packaging and releases

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Verify the full product

- [x] T001 [US1] Deliver FR-011-001 in `src/alveo/quality/evidence.py` and `src/alveo/quality/converge.py`. Verify SC-011-001 with `uv run --locked --extra registry pytest tests/integration/test_release_gates.py` and record that stale or absent proof blocks acceptance and signed owner approval only permits policy-authorized waivers. [Evidence](evidence/candidate-verification.md).
- [ ] T002 [US1] Deliver FR-011-002 in `src/alveo/quality/scenarios.py`. Verify SC-011-002 with `uv run --locked pytest tests/acceptance/test_platform_and_canon.py` and record that acceptance scenarios 1–4 pass with current artifact versions and real SDD invocations where required. [Partial evidence](evidence/native-sdd.md).
- [x] T003 [US1] Deliver FR-011-003 in `src/alveo/quality/scenarios.py`. Verify SC-011-003 with `uv run --locked pytest tests/acceptance/test_workflows_and_knowledge.py` and record that acceptance scenarios 5–8 pass on an integrated revision with deterministic protection checks and evidence. [Evidence](evidence/integrated-journeys.md#local-scenarios).
- [ ] T004 [US1] Deliver FR-011-004 in `src/alveo/quality/live.py`. Verify SC-011-004 with `uv run --locked --extra registry pytest tests/live/test_runtime_acceptance.py` and record that acceptance scenarios 9–10 emit local and live receipts, and missing live preconditions remain visible as not run. [Partial evidence](evidence/integrated-journeys.md#outstanding-gates).
- [x] T008 [US1] Deliver FR-011-008 in `src/alveo/quality/scenarios.py`. Verify SC-011-008 with `uv run --locked pytest tests/acceptance/test_aidlc_evolution.py` and attach provenance, canonical ownership, backend qualification and Evolution isolation receipts. [Evidence](evidence/integrated-journeys.md#local-scenarios).
- [ ] T009 [US1] Prove FR-011-009 and SC-011-009 after the owning workflow, registry, workspace, knowledge and adapter deltas land. Exercise the [CR regression sequence](plan.md#cr-v21-regression-sequence) on a clean install with synthetic data. Attach the unchanged baseline journeys, gated migration and restore, cross-workspace isolation, six-preset benchmark and manual client receipts to one integrated revision. Record unavailable checks separately. [Partial evidence](../006-runtimes/evidence/manual-codex.md).

## User Story 2 — Ship installable and maintainable artifacts

- [ ] T005 [US2] Deliver FR-011-005 in `pyproject.toml`, `.github/workflows/` and `.gitlab-ci.yml`. Verify SC-011-005 with `uv run --locked pytest tests/acceptance/test_release_artifacts.py` and record that isolated uv installs and artifact digests validate published intent on each target platform, with offline mandatory checks separate from opt-in vendor checks. [Partial evidence](evidence/installed-distributions.md#runtime-image).
- [x] T006 [US2] Deliver FR-011-006 in `README.md`, `SECURITY.md`, `CONTRIBUTING.md` and `docs/`. Verify SC-011-006 with `uv run --locked pytest tests/acceptance/test_documentation.py` and record that doc examples invoke real installed command paths and generated schema/API references match the integrated release. For CR v2.1 cover workspace selection, migration backup and recovery, reviewed handoff, client limits, benchmark interpretation and the optional Obsidian view in the existing user and operations guides. [Evidence](evidence/installed-distributions.md#documentation-and-artifacts).
- [x] T007 [US2] Deliver FR-011-007 in `src/alveo/quality/release.py` and `docs/releases/`. Verify SC-011-007 with `uv run --locked --extra registry pytest tests/acceptance/test_release_record.py` and record that acceptance scenario 11 proves completeness and a prepared record cannot claim publication or untested capabilities. [Evidence](evidence/candidate-verification.md).

- [x] T010 [US2] Deliver FR-011-010 under ADR-027 in `src/alveo/quality/`, release scripts, CI and release documentation. Verify SC-011-010 with `pytest tests/integration/test_release_gates.py tests/contract/test_core_distribution.py tests/contract/test_core_scenarios.py` and isolated Core builds and installs. [Evidence](evidence/core.md).

- [x] T011 [US2] FR-011-005 — Protect contributor state and staged changes with offline Kingfisher, verify GitHub history scanning and repository protection settings, and replace the release secret check. Test clean and sensitive inputs and record separate hosted evidence. [Evidence](evidence/secret-checks.md)

- [x] T012 [US2] FR-011-005 — Run CodeQL for Python and Actions, Trivy for both dependency locks and the OpenBot example image on pushes and pull requests. Preserve offline release image verification. Verify coverage and failure handling in local tests and hosted runs. [Evidence](evidence/secret-checks.md)

- [x] T013 [US2] FR-011-011 — Verify Release Please version mapping, lock consistency, changelog and first Core release PR. [Evidence](evidence/core-alpha.md)
- [x] T014 [US2] FR-011-011 — Exercise a single attested build, Core scenarios and installation of the same artifacts across all Core targets. [Verified inventory](evidence/core-alpha.md#attested-core-candidate)
- [ ] T015 [US2] FR-011-007, FR-011-011 — Test publication boundaries and verify the owner-approved GitHub prerelease and PyPI installation against the signed inventory. [GitHub verified, PyPI deferred](evidence/core-alpha.md#github-prerelease).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.

[Offline coordinator and distribution evidence](evidence/offline-coordinator.md).

[Standalone completion and local protocol evidence](evidence/sidecar-standalone.md).

[GitHub source publication preflight](evidence/source-publication-preflight.md).

The T006 documentation checks also cover consistent, readable diagram colors
in both README files. [Diagram evidence](evidence/readme-colors.md).

- [ ] T016 [US2] FR-011-011 — Verify and independently review the second GitHub Core alpha candidate, obtain the owner's release decision, and check installation of the published CLI with brief and batch help.
