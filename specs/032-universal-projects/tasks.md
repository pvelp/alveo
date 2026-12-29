# Universal projects and shared teams · backlog

[Requirements and three-scenario matrix](spec.md#requirements-and-success-criteria) · [Plan and verification](plan.md#verification)

**Local implementation under ADR-090.** Each checkbox owns one task. The corresponding SC row
requires marketplace (M), video production (V) and travel agency (T) evidence.
No task may close until all three pass and the required review is recorded.
See [verification, boundaries and reproduction](evidence/local.md).

## Setup and foundations

Use the existing project and tooling. Include test-first work, authorization
checks and recovery in each task. T001, T002 and T008 establish the initial
contracts. A task marked [P] can run alongside eligible work with a separate
write scope once its prerequisites are met.

## US1 · P0 · Universal core

Start each scenario through chat, decline once and resume the approved setup
without duplicating staff. Check the first result in a non-code folder.

- [x] T001 [P] [US1] FR-032-001 / SC-032-001 Recognize domains, mixed requests and uncertain intent in `src/alveo/bootstrap/professions.py`. Preserve the owner's corrections. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T002 [P] [US1] FR-032-002 / SC-032-002 Distinguish finite projects, ongoing activities and recurring work in `src/alveo/bootstrap/professions.py`. Keep completion scoped to the selected work. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T003 [US1] FR-032-003 / SC-032-003 After T002, represent organizations, projects and subprojects in `src/alveo/bootstrap/universal.py`. Reject cycles and ambiguous ownership. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T004 [P] [US1] FR-032-004 / SC-032-004 After T001, draft a domain-appropriate brief without mandatory technical architecture in `src/alveo/bootstrap/professions.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T005 [US1] FR-032-005 / SC-032-005 After T003 and T004, recommend a team for each goal and explain missing expertise in `src/alveo/bootstrap/professions.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T006 [P] [US1] FR-032-006 / SC-032-006 After T005, draft new professions for owner review in `src/alveo/bootstrap/universal.py`. Grant no implicit tools. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T007 [P] [US1] FR-032-007 / SC-032-007 After T005, reuse verified employees through separate project assignments in `src/alveo/bootstrap/universal.py`. Test revocation and duplicate names. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T008 [P] [US1] FR-032-008 / SC-032-008 Describe versioned deliverables, components, sources and review state in `src/alveo/domain/deliverables.py`. Keep the existing software patch path compatible. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T009 [US1] FR-032-009 / SC-032-009 After T008, support checks, independent review and correction in `src/alveo/domain/deliverables.py` without requiring Git, Docker or code for non-code work. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T010 [US1] FR-032-010 / SC-032-010 After T006, T007 and T009, unify preview, confirmation and resume in `src/alveo/cli/start.py` and `src/alveo/catalog/skills/alveo/SKILL.md`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)

## US2 · P1 · Professional teams

Complete a reviewed deliverable in each domain, test a missing capability
and verify privacy when one employee works across projects.

- [x] T011 [P] [US2] FR-032-011 / SC-032-011 Add editable industry team presets in `src/alveo/bootstrap/professions.py` with staffing, responsibilities and review boundaries. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T012 [P] [US2] FR-032-012 / SC-032-012 Catalogue versioned professional Skills and their provenance in `src/alveo/bootstrap/professions.py`. Verify suitability for assigned roles. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T013 [US2] FR-032-013 / SC-032-013 After T011 and T012, select tools and check their actual capabilities and grants in `src/alveo/bootstrap/professions.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T014 [P] [US2] FR-032-014 / SC-032-014 Support safe inspection of documents, spreadsheets, images, video and audio in `src/alveo/domain/deliverables.py`. Detect missing and mismatched versions. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T015 [US2] FR-032-015 / SC-032-015 After T013 and T014, apply specialist acceptance criteria and targeted rework in `src/alveo/domain/deliverables.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T016 [P] [US2] FR-032-016 / SC-032-016 Account for employee capacity across assignments in `src/alveo/bootstrap/universal.py`. Prevent double booking and private task disclosure. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T017 [P] [US2] FR-032-017 / SC-032-017 Separate professional knowledge from project memory in `src/alveo/bootstrap/universal.py`. Test cross-project isolation and revoked membership. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T018 [US2] FR-032-018 / SC-032-018 After T015 and T017, extend reviewed Evolution comparisons, adoption and withdrawal to non-software professions in `src/alveo/bootstrap/work_review.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)

## US3 · P2 · Continuing operations

Verify each occurrence runs once, inputs stay current and no external action
proceeds on a stale or unrelated decision in any of the three scenarios.

- [x] T019 [P] [US3] FR-032-019 / SC-032-019 Plan recurring work, pause, resume and missed occurrences in `src/alveo/orchestration/business.py`. Respect time zones. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T020 [P] [US3] FR-032-020 / SC-032-020 Admit scoped event triggers and deduplicate replay after interruption in `src/alveo/orchestration/business.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T021 [P] [US3] FR-032-021 / SC-032-021 Model departments, lead delegation and escalation limits in `src/alveo/orchestration/business.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T022 [P] [US3] FR-032-022 / SC-032-022 Resolve shared authoritative business sources, freshness and conflicts in `src/alveo/domain/deliverables.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T023 [US3] FR-032-023 / SC-032-023 After T020 and T022, flag stale dependent deliverables and request focused rechecks in `src/alveo/domain/deliverables.py`. Preserve unaffected work. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T024 [US3] FR-032-024 / SC-032-024 After T019, T020 and T021, report goals, indicators and missing observations in `src/alveo/orchestration/business.py` with traceable counts. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T025 [US3] FR-032-025 / SC-032-025 After T021 and T023, scope consequential decisions to owner, action, recipient, version and expiry in `src/alveo/orchestration/business.py`. [Local M/V/T evidence](evidence/local.md#three-local-journeys)
- [x] T026 [US3] FR-032-026 / SC-032-026 After T025, support replaceable external service adapters in `src/alveo/orchestration/business.py`. Reconcile uncertain outcomes before retry. [Local M/V/T evidence](evidence/office.md)

## US4 · P3 · Office 3.0

Inspect every scenario through Office and compare assignments, decisions and
visible information with the same project in chat.

- [x] T027 [P] [US4] FR-032-027 / SC-032-027 Show several offices and departments in `src/alveo/ui/universal_office.py` with scoped membership and activity. [Local M/V/T evidence](evidence/office.md)
- [x] T028 [P] [US4] FR-032-028 / SC-032-028 Visualize professions and observed employee states in `src/alveo/ui/universal_office.py` with accessible labels. [Local M/V/T evidence](evidence/office.md)
- [x] T029 [US4] FR-032-029 / SC-032-029 After T027 and T028, navigate between teams and projects in `src/alveo/ui/universal_office.py`. Restore selection and clear stale details. [Local M/V/T evidence](evidence/office.md)
- [x] T030 [P] [US4] FR-032-030 / SC-032-030 After T029, show deliverable previews, revisions and review comments in `src/alveo/ui/universal_office.py` within the viewer's grants. [Local M/V/T evidence](evidence/office.md)
- [x] T031 [P] [US4] FR-032-031 / SC-032-031 After T029, route task controls and employee conversations through verified coordinator actions in `src/alveo/ui/universal_office.py`. [Local M/V/T evidence](evidence/office.md)
- [x] T032 [US4] FR-032-032 / SC-032-032 After T030 and T031, consolidate workload, risks, indicators and pending owner decisions in `src/alveo/ui/universal_office.py`. Verify totals and cross-surface parity. [Local M/V/T evidence](evidence/office.md)

## Dependencies and execution order

Each priority depends on the preceding story's acceptance. Within a story
only the listed predecessors block a task, subject to the [plan](plan.md)
and applicable owner decisions. Preserve original numbering even when tasks
are independent. Parallel examples after their prerequisites pass:

| Story | Independent work | Completion |
|---|---|---|
| US1 | T001, T002, T008 | T010 |
| US2 | T011, T012, T014, T016, T017 | T016 and T018 |
| US3 | T019, T020, T021, T022 | T024 and T026 |
| US4 | T027 and T028, then T030 and T031 after navigation | T032 |

## Final verification

Recheck all three journeys against the same candidate, including the existing
software workflow as a regression control. Verify interruption recovery,
scope isolation, accessible navigation and evidence freshness before reporting
readiness. Use the original checkboxes for acceptance and evidence links.

## Optional Desktop delivery

- [x] T033 [US4] FR-032-033 / SC-032-033 After T031 and 006/T050, verify an owner-approved Office draft with an existing Desktop agent, safe polling and no automatic acceptance. [Verification](evidence/desktop.md).

## Interactive Office

[Local verification for T034–T038](evidence/interactive.md)

- [x] T034 [P] FR-032-034 / SC-032-034 Add the local session server and foreground command.
- [x] T035 [P] FR-032-035 / SC-032-035 Add the interactive workspace and revision-bound actions.
- [x] T036 [P] FR-032-036 / SC-032-036 Integrate Desktop discovery, delivery and receipt polling.
- [x] T037 [P] FR-032-037 / SC-032-037 Integrate Codex CLI and bound coordinator delivery.
- [x] T038 FR-032-038 / SC-032-038 Exercise the integrated experience and document usage.

## Unified pixel Office

[Verification for T039–T041](evidence/unified-office.md)

- [x] T039 FR-032-039 / SC-032-039 Resolve Office paths and setup.
- [x] T040 FR-032-040 / SC-032-040 Integrate animated staff selection into live Office.
- [x] T041 FR-032-041 / SC-032-041 Support software team assignments and read-only delivery progress.
- [x] T042 FR-032-042 / SC-032-042 Theme the interactive Office and verify both modes. [Verification](evidence/unified-office.md#appearance)

## Shared journal integrity

- [x] T043 FR-032-038 / SC-032-038a Preserve ambiguous or concurrently changed local journals across projects and Office. Verify rejected reads and writes, byte preservation and healthy recovery. [Verification](evidence/journal.md)
