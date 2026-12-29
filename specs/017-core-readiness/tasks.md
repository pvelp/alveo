# Stable Core readiness

Each priority uses the same-numbered user story, requirement and acceptance
criterion below. [P] allows parallel work on disjoint files when dependencies
are satisfied. Record tests and proof before closing a row. Linked existing
tasks remain the sole status record for their work.

## P0 · US1 · FR-017-001 / SC-017-001

PyPI publication and clean `uv tool install alveo-cli` are [011/T015 and T019](../011-release/tasks.md)
(on hold). The live no-terminal plugin journey from goal through acceptance
and restart remains [014/T004](../014-universal-integration/tasks.md).

- [x] T001 [P] [US1] Diagnose missing environment prerequisites and choose the least intrusive safe recovery through src/alveo/bootstrap/start_environment.py. Reuse authorized setup and verify offline, missing and stale tools. [Proof](evidence/environment.md)
- [x] T002 [P] [US1] Provide one-action Codex plugin installation from integrations/codex/ with client compatibility and offline fallback. Prove discovery and removal in a clean approved profile. [Proof](evidence/plugin.md)
- [x] T003 [P] [US1] Produce one concise stage summary with verified outcomes, unresolved work and next decision in src/alveo/orchestration/ and bootstrap/start.py. Check CLI and chat parity, partial evidence and privacy. [Proof](evidence/coordination.md)
- [x] T004 [US1] After T001, T003 verify command-free new and existing project paths with the installed Skill across setup, return and acceptance in tests/acceptance/. Keep authenticated plugin proof in 014/T004. [Proof](evidence/coordination.md)

## P1 · US2 · FR-017-002 / SC-017-002

- [x] T005 [US2] After T003 advance an approved goal through eligible tasks to one decision in src/alveo/orchestration/chat_cycle.py. Test cancellation, partial availability and dependent work. [Proof](evidence/coordination.md)
- [x] T006 [US2] After T005 resume the same grant on restart in src/alveo/bootstrap/start.py. Cover pending, confirmed, revocation and ambiguous groups. [Proof](evidence/coordination.md)
- [x] T007 [P] [US2] Identify stalled workers with bounded evidence in src/alveo/orchestration/coordinator.py. Distinguish stale evidence, slow work and unknown delivery. [Proof](evidence/coordination.md)
- [x] T008 [US2] After T007 propose reassignment in src/alveo/orchestration/teams.py. Verify role eligibility, independence, old-grant invalidation and separate approval for changed recipients. [Proof](evidence/coordination.md)
- [x] T009 [P] [US2] Detect observable context loss and recover in the same chat using src/alveo/orchestration/chat_context.py. Verify false positives, one reminder and safe stop. [Proof](evidence/coordination.md)
- [x] T010 [US2] After T005, T007 continue eligible independent work through temporary provider outages, with bounded recovery and no ambiguous resend in src/alveo/orchestration/. [Proof](evidence/coordination.md)
- [x] T011 [P] [US2] Filter and deduplicate owner-only attention in src/alveo/orchestration/notifications.py. Test quiet routine progress, stable decisions and genuinely new blockers. [Proof](evidence/coordination.md)

## P2 · US3 · FR-017-003 / SC-017-003

Use the [role assessment](../016-team-delivery/agent-plan.md). Each specialty
needs a scoped practice, tool fit, negative triggers, withheld examples and
independent scoring. Serialize changes to shared defaults.

- [x] T012 [P] [US3] Build a role evaluation harness in tests/acceptance/ against the existing catalog with positive, unrelated, ambiguous and withdrawn capabilities. [Proof](evidence/roles.md)
- [x] T013 [US3] After T012 qualify product discovery, JTBD, prioritization and acceptance criteria in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T014 [US3] After T012 qualify architecture, C4, decision records and scaling trade-offs in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T015 [US3] After T012 qualify accessibility, design systems, motion and frontend performance in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T016 [US3] After T012 qualify APIs, database consistency, concurrency and failure handling in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T017 [US3] After T012 qualify browser, integration, edge and stale-evidence checks in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T018 [US3] After T012 qualify defensive threat modeling, static analysis and dependency review in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T019 [US3] After T012 qualify delivery pipelines, containers, rollback and observability in src/alveo/catalog/. [Proof](evidence/specialists.md)
- [x] T020 [US3] After T012 qualify independent diff review, regressions and requirements traceability in src/alveo/catalog/. [Proof](evidence/specialists.md)

## P3 · US4 · FR-017-004 / SC-017-004

Real cross-project transfer and withdrawal remain [009/T013](../009-learning/tasks.md).

- [x] T021 [P] [US4] Verify automated extraction of recurring project practices with duplicate, unverifiable and revoked sources in src/alveo/learning/. [Proof](evidence/recurring.md)
- [x] T022 [US4] After T021 generate a private Skill candidate from verified lessons without activation or source disclosure in src/alveo/learning/. [Proof](evidence/recurring.md)
- [x] T023 [US4] After T022 compare predecessor and candidate on withheld tasks and reject weaker versions in src/alveo/learning/evaluate.py. [Proof](evidence/evolution.md)
- [x] T024 [US4] After T023 exercise an exact rollback with preserved history and withdrawn grants in src/alveo/learning/ and tests/integration/. [Proof](evidence/evolution.md)

## P4 · US5 · FR-017-005 / SC-017-005

The direct versus Balanced live campaign remains [014/T007](../014-universal-integration/tasks.md).

- [x] T025 [P] [US5] Extend the existing paired measurement protocol with a matched direct, subagent and Balanced comparison in src/alveo/ui/ and tests/acceptance/. Validate denominators, missing outcomes and all eight targets. [Proof](evidence/comparison.md)
- [ ] T026 [US5] After T025 and 014/T007 run the authorized third arm, compare equivalent tasks, record setup and first action, manual commands, active time, escaped defects, overhead, recovery and duplicates in evidence/. Publish only supported conclusions. [Offline rehearsal](evidence/pilot.md)

## P5 · US6 · FR-017-006 / SC-017-006

- [x] T027 [P] [US6] Inventory and freeze public interfaces, configuration, schemas and protocols in docs/ and tests/contract/ with compatibility tests before the release candidate. [Proof](evidence/interfaces.md)
- [x] T028 [US6] After T027 test upgrade from published artifacts, rollback and project state preservation in tests/acceptance/ across Core platforms. [Proof](evidence/upgrade.md)
- [x] T029 [P] [US6] Exercise 50–100 sequential tasks with real CLI and journal on a disposable project in tests/integration/test_team_endurance.py. Check order, interruption, replay rejection and preserved state. [Proof](evidence/endurance.md)
- [x] T030 [US6] After T006, T029 inject crashes at durable boundaries and verify recovery without duplicate work in tests/integration/. [Proof](evidence/coordination.md)
- [x] T031 [US6] After T027, T028, T030 conduct independent security audit of the frozen candidate and verify remediation in evidence/. [Proof](evidence/security-review.md)
- [x] T032 [US6] After T004, T006, T011 prepare and verify onboarding, troubleshooting, recovery, upgrade and limits in README.md and docs/. [Proof](evidence/coordination.md)
- [ ] T033 [US6] After T028, T031, T032 conduct a consented closed beta with independent operators and resolve release blockers in evidence/. [Operator protocol](evidence/beta.md)
- [x] T034 [US6] After recording the T033 scope decision rehearse the reviewed switch from beta to stable in release-please-config.json, scripts/ and .github/workflows/. Verify tag, package, approvals, signatures and rollback. Publication requires a separate decision. [Local evidence](evidence/core-1-local.md#source-and-artifacts)
- [ ] T035 [US6] After T008–T010, T013–T020, T024, the T026 decision and T034 reconcile scope with 011, verify one clean integrated revision and present the stable candidate for owner review.

## Core 1.0 release path

[Owner decision](../../docs/project/adr.md#adr-099--one-core-distribution-for-individual-projects-teams-and-companies)
· [Support matrix](../../docs/releases/core-1.md)
· [Revised candidate with 037/US6](evidence/core-company-imports.md)

T026 and T033 are deferred by the owner for this scope. They stay open
for future measurement and carry no pass credit. Their completion is not
a prerequisite for local rehearsal or the selected Core decision. No push,
external CI, beta distribution, release or change to PyPI was approved.

This is the decision order for GitHub Core. Existing tasks below keep their
original status in one place. Version numbers for a second beta, RC and stable
release remain proposals until reviewed. No external action is authorized by
this list.

### 1 · Set the public baseline

- [x] T036 [US6] Reconcile a clean branch from public main with the local source and verified beta.1 inventory. Verify the publication allowlist, secrets scan and release metadata before an authorized integration PR. [Local evidence](evidence/core-1-local.md#source-and-artifacts)
- [x] T037 [US6] Freeze the reviewed support matrix for post-beta changes, including Office, Codex, OpenBot and multi-team operations. Require named critical journey tests for the shipped scope and document unsupported effects. [Local evidence](evidence/core-1-local.md#core-scenarios)

Use [037/T001–T016](../037-business-portfolio/tasks.md) for the local
business increment. A local validation cannot qualify an external service.

### 2 · Qualify the integrated beta

- [ ] T038 [US6] After T036–T037 run CI on the integrated revision, exercise clean install and recovery from public beta.1 with existing registrations, journals and team history on macOS ARM64 and Linux ARM64 and x86-64. [Upgrade gate, native evidence pending](evidence/core-1-local.md#native-recovery-gate-for-t038) · [Local Linux rehearsal](evidence/core-linux-local-2026-12-27.md) · [Integration CI scope](../../docs/project/adr.md#hosted-integration-checks-before-10)
- [x] T042 [US6] FR-017-006 · Check the six T038 recovery reports against the reviewed package inventory offline. Verify rejection of inconsistent and incomplete reports and distinguish local rehearsal from hosted evidence. [Offline verification](evidence/core-1-local.md#t042--inspect-recovery-reports-offline-2026-12-27)
- [x] T039 [US6] Repeat independent security and privacy review on the frozen changes including dashboard records, scope boundaries and distribution. Fix findings and recheck affected proofs. [Local evidence](evidence/core-1-local.md#independent-review)
- [x] T040 [US6] Validate both quick starts, operator examples, chat recovery and accessibility against the candidate package. Authorize and verify any public beta separately via feature 011. [Local evidence](evidence/core-1-local.md#operator-and-company-checks)

Verify installed Codex through [014/T004](../014-universal-integration/tasks.md).
Exercise key supported OpenBot and meeting paths through
[035/T017, T027, T032](../035-company-operations/tasks.md). Mark experimental
features explicitly and retain every live acceptance requirement.
Keep deployment-specific and signed transfer checks with their existing owners.

### 3 · Validate with people

For a future user trial use T033 for independent operators and T026 for the three-way comparison,
with [014/T007](../014-universal-integration/tasks.md),
[030/T006](../030-autonomous-quality/tasks.md),
[035/T012](../035-company-operations/tasks.md) and
[036/T029](../036-company-intelligence/tasks.md) for attributable measurements.
Report uncertainty and missing evidence separately. Targets are not results.

### 4 · Rehearse and release

T034 after the operator decision covers beta-to-stable automation. T035 after
the T026 decision, T034 and T036–T040 must reconcile one revision, artifacts and support
matrix against [011](../011-release/tasks.md). Verify protected decisions,
signatures, rollback and installed downloads for the chosen channel.

- [ ] T041 [US6] After T035 and explicit owner approval, publish the reviewed stable Core artifacts under feature 011 controls and independently verify inventory, public links and a fresh installed start.

PyPI stays paused under 011/T015 and T019. WSL2, licensed Intelligence,
additional model clients and third-party adapters retain their qualification
tasks. Do not silently include them in the support matrix.
