# Tasks: Quality, packaging and releases

**Input**: [Specification](spec.md), [implementation plan](plan.md), and [project dependencies](../../docs/project/index.md#backlog-and-dependency-graph).

Write the referenced test before implementation and verify the expected failure, then run it after the change. Track results and the integrated revision in the evidence record. Review scopes and prerequisites before scheduling parallel work.

## User Story 1 — Verify the full product

- [x] T001 [US1] Deliver FR-011-001 in `src/alveo/quality/evidence.py` and `src/alveo/quality/converge.py`. Verify SC-011-001 with `uv run --locked --extra registry pytest tests/integration/test_release_gates.py` and record that stale or absent proof blocks acceptance and signed owner approval only permits policy-authorized waivers. [Evidence](evidence/candidate-verification.md).
- [ ] T002 [US1] Deliver FR-011-002 in `src/alveo/quality/scenarios.py`. Verify SC-011-002 with `uv run --locked pytest tests/acceptance/test_platform_and_canon.py` and record that acceptance scenarios 1–4 pass with current artifact versions and real SDD invocations where required. [Partial evidence](evidence/native-sdd.md). [Vendor proof boundaries](evidence/vendor-verification.md).
- [x] T003 [US1] Deliver FR-011-003 in `src/alveo/quality/scenarios.py`. Verify SC-011-003 with `uv run --locked pytest tests/acceptance/test_workflows_and_knowledge.py` and record that acceptance scenarios 5–8 pass on an integrated revision with deterministic protection checks and evidence. [Evidence](evidence/integrated-journeys.md#local-scenarios).
- [ ] T004 [US1] Deliver FR-011-004 in `src/alveo/quality/live.py`. Verify SC-011-004 with `uv run --locked --extra registry pytest tests/live/test_runtime_acceptance.py` and record that acceptance scenarios 9–10 emit local and live receipts, and missing live preconditions remain visible as not run. [Partial evidence](evidence/integrated-journeys.md#outstanding-gates). [Additional verification](evidence/vendor-verification.md).
- [x] T008 [US1] Deliver FR-011-008 in `src/alveo/quality/scenarios.py`. Verify SC-011-008 with `uv run --locked pytest tests/acceptance/test_aidlc_evolution.py` and attach provenance, canonical ownership, backend qualification and Evolution isolation receipts. [Evidence](evidence/integrated-journeys.md#local-scenarios).
- [ ] T009 [US1] Prove FR-011-009 and SC-011-009 after the owning workflow, registry, workspace, knowledge and adapter deltas land. Exercise the [CR regression sequence](plan.md#cr-v21-regression-sequence) on a clean install with synthetic data. Attach the unchanged baseline journeys, gated migration and restore, cross-workspace isolation, six-preset benchmark and manual client receipts to one integrated revision. Record unavailable checks separately. [Partial evidence](../006-runtimes/evidence/manual-codex.md). [Installed migration and benchmark](evidence/workspace-installed.md). [Two-project isolation](evidence/employee-isolation.md). [Local regression check](../009-learning/evidence/chat-lessons.md#reproduction).

## User Story 2 — Ship installable and maintainable artifacts

- [ ] T005 [US2] Deliver FR-011-005 in `pyproject.toml`, `.github/workflows/` and `.gitlab-ci.yml`. Verify SC-011-005 with `uv run --locked pytest tests/acceptance/test_release_artifacts.py` and record that isolated uv installs and artifact digests validate published intent on each target platform, with offline mandatory checks separate from opt-in vendor checks. [Partial evidence](evidence/installed-distributions.md#runtime-image). [Offline installation matrix](../001-platform/evidence/offline-matrix.md).
- [x] T006 [US2] Deliver FR-011-006 in `README.md`, `SECURITY.md`, `CONTRIBUTING.md` and `docs/`. Verify SC-011-006 with `uv run --locked pytest tests/acceptance/test_documentation.py` and record that doc examples invoke real installed command paths and generated schema/API references match the integrated release. For CR v2.1 cover workspace selection, migration backup and recovery, reviewed handoff, client limits, benchmark interpretation and the optional Obsidian view in the existing user and operations guides. [Evidence](evidence/installed-distributions.md#documentation-and-artifacts).
- [x] T007 [US2] Deliver FR-011-007 in `src/alveo/quality/release.py` and `docs/releases/`. Verify SC-011-007 with `uv run --locked --extra registry pytest tests/acceptance/test_release_record.py` and record that acceptance scenario 11 proves completeness and a prepared record cannot claim publication or untested capabilities. [Evidence](evidence/candidate-verification.md).

- [x] T010 [US2] Deliver FR-011-010 under ADR-027 in `src/alveo/quality/`, release scripts, CI and release documentation. Verify SC-011-010 with `pytest tests/integration/test_release_gates.py tests/contract/test_core_distribution.py tests/contract/test_core_scenarios.py` and isolated Core builds and installs. [Evidence](evidence/core.md).

- [x] T011 [US2] FR-011-005 — Protect contributor state and staged changes with offline Kingfisher, verify GitHub history scanning and repository protection settings, and replace the release secret check. Test clean and sensitive inputs and record separate hosted evidence. [Evidence](evidence/secret-checks.md)

- [x] T012 [US2] FR-011-005 — Run CodeQL for Python and Actions, Trivy for both dependency locks and the OpenBot example image on pushes and pull requests. Preserve offline release image verification. Verify coverage and failure handling in local tests and hosted runs. [Evidence](evidence/secret-checks.md)

- [x] T013 [US2] FR-011-011 — Verify Release Please version mapping, lock consistency, changelog and first Core release PR. [Evidence](evidence/core-alpha.md)
- [x] T014 [US2] FR-011-011 — Exercise a single attested build, Core scenarios and installation of the same artifacts across all Core targets. [Verified inventory](evidence/core-alpha.md#attested-core-candidate)
- [ ] T015 [US2] FR-011-007, FR-011-011 — Test publication boundaries and verify the owner-approved GitHub prerelease and PyPI installation against the signed inventory. [GitHub verified, PyPI deferred](evidence/core-alpha.md#github-prerelease). [Local channel verification](evidence/channel-confirmation.md).

## Dependency order

Use the global feature dependencies in the project index. Within the feature, finish shared typed interfaces and deterministic controls before workflows or integration cases. Parallel tasks require disjoint write scopes and frozen inputs.

[Offline coordinator and distribution evidence](evidence/offline-coordinator.md).

[Standalone completion and local protocol evidence](evidence/sidecar-standalone.md).

[GitHub source publication preflight](evidence/source-publication-preflight.md).

The T006 documentation checks also cover consistent, readable diagram colors
in both README files. [Diagram evidence](evidence/readme-colors.md).

- [x] T016 [US2] FR-011-011 — Verify and independently review the second GitHub Core alpha candidate, obtain the owner's release decision, and check installation of the published CLI with brief and batch help. [Published CLI verification](evidence/core-alpha-2.md).

## US2 — Chat-start qualification

- [x] T017 [US2] P0.10 SC-011-012 — After platform T020 and orchestration T029 verify a clean installed path in tests/acceptance/test_start_installed.py and a real owner-authorized project with native Codex. Record separate evidence. [Installed and live verification](evidence/native-chat-delivery.md).
- [x] T018 [US2] P0.1 FR-011-012 — Qualify and publish the next GitHub Core release under docs/releases/publishing.md. Verify protected approval, inventory and installed startup. [Local channel verification](evidence/channel-confirmation.md). [GitHub release and installed checks](evidence/core-alpha-3.md).
- [ ] T019 [US2] P0.2 FR-011-012 — After T018 and separate approval verify the matching PyPI inventory and clean uv tool install alveo-cli under docs/releases/publishing.md. [Local channel verification](evidence/channel-confirmation.md).

## US1 — Observation readiness

- [x] T020 [US1] FR-011-004 — Expose a read-only live evidence checklist and preflight via `alveo audit readiness`. Test the base wheel, redaction, profile separation and changes during group verification under ADR-049. [Verification](evidence/readiness.md). T004 remains a separate live gate.

- [x] T021 [US2] P0 FR-011-013 — After ADR-051 stage a verified wheel and switch the dedicated uv CLI with one approved operation. Exercise real installs, invalid pins, failed updates and rollback. See T019 for the separate PyPI path. [Verification](evidence/local-update.md).
- [x] T022 [US2] P0 FR-011-013 — Simplify switching between already prepared dedicated uv installations. Resolve the current launcher, show an exact preview and rollback, reuse the existing approval boundary and verify stale targets without using a registry. [Evidence](evidence/staged-update.md).
- [x] T023 [US2] FR-011-012 — Qualify and publish GitHub Core alpha.4 under [the release procedure](../../docs/releases/publishing.md). Compare the published inventory and verify installed startup, stack advice, resume and the demo office. Keep PyPI separate. [GitHub release and installed checks](evidence/core-alpha-4.md).

## US2 — Public beta qualification

- [x] T024 [US2] FR-011-014 / SC-011-014 Freeze feature work after 030, inspect the public file set, run security and platform CI and integrate the reviewed changes on green. [Verification](evidence/core-beta-1.md).
- [x] T025 [US2] FR-011-014 / SC-011-014 After T024 inspect the Release Please beta PR, rehearse Verify and Core candidate and present the exact proposal for owner review. [Verification](evidence/core-beta-1.md).
- [x] T026 [US2] FR-011-014 / SC-011-014 After T025 and owner approval verify the merged candidate, independent review, signed decision, protected GitHub deployment and installed public assets separately. PyPI remains subject to T019. [Publication and installed checks](evidence/core-beta-1.md#t026--github-publication).
- [x] T027 [US2] FR-011-014 / SC-011-014 Block cross-feature patch suggestions before repeating the beta rehearsal. Verify explicit selection, multiple ready patches and return with a different default feature. [Evidence](evidence/beta-resume.md)
