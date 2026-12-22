# Tasks: Workflow engine and elastic execution

**Input** [Specification](spec.md) and [implementation plan](plan.md). All paths below are proposed implementation or proof locations. Preserve the relevant requirement, package revision and check receipt with each future completion. A test file alone does not establish a pass.

## Phase 1 — US1 Route and schedule an approved workload

- [x] T001 [US1] FR-005-001 — Implement mode routing in src/alveo/orchestration/routing.py. Verify the specified cases in `tests/orchestration/test_profile_routing.py` and retain the result for the tested revision.
- [x] T002 [US1] FR-005-002 — Compile and validate workflow definitions in src/alveo/orchestration/workflow.py and catalog/workflows/. Verify the specified cases in `tests/orchestration/test_workflow_templates.py` and retain the result for the tested revision.
- [x] T003 [US1] FR-005-003 — Implement time, occurrence and budget accounting in src/alveo/orchestration/schedules.py and src/alveo/orchestration/budget.py. Verify the specified cases in `tests/orchestration/test_schedule_budget.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/canonical-workforce.md#completed-task-evidence).
- [x] T014 [US1] FR-005-014 — Wire the default software lifecycle from pinned upstream stage metadata and explicit Evolution mapping in `src/alveo/orchestration/lifecycle.py`. Prove stable stage routing, explicit skips, correct provider authority and non-software profile preservation in `tests/orchestration/test_aidlc_lifecycle.py`. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).
- [x] T016 [US1] Support local request plans and approval-bound journal intake for registered projects without SDD using the existing run CLI (FR-005-001, FR-005-014). Prove path containment, source drift, approval binding, retry and cancellation, and registration and provider isolation in `tests/integration/test_local_request_runs.py`. [Evidence](evidence/local-request-runs.md).

## Phase 2 — US2 Scale without losing scope or work

- [x] T004 [US2] FR-005-004 — Implement dependency-aware recommendations in src/alveo/orchestration/advisor.py. Verify the specified cases in `tests/orchestration/test_advisor_inputs.py` and retain the result for the tested revision. For CR §6.1 prove direct employee selection for eligible simple work, finite call and iteration limits and a measurable reason to fan out independent assignments. Model recommendations must reflect documented runtime capabilities. [Assigned work](evidence/assigned-work.md). [Evidence](evidence/advisor-triggers.md).
- [x] T005 [US2] FR-005-005 — Implement proposal lifecycle and worker retirement in src/alveo/orchestration/teams.py. Verify the specified cases in `tests/orchestration/test_team_decisions.py` and retain the result for the tested revision. [Owner review](evidence/team-decisions.md). [Evidence](evidence/team-scaling.md).
- [x] T006 [US2] FR-005-006 — Implement package freezing and revalidation in src/alveo/orchestration/packages.py. Verify the specified cases in `tests/orchestration/test_package_staleness.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/guarded-work-and-intake.md#completed-task-evidence).
- [x] T007 [US2] FR-005-007 — Implement workspace allocation, resource locks and diff staging in src/alveo/orchestration/workspaces.py. Verify the specified cases in `tests/orchestration/test_multi_repo_scopes.py` and retain the result for the tested revision. [Evidence](evidence/workspace-execution.md).

## Phase 3 — US3 Recover without repeating effects

- [x] T008 [US3] FR-005-008 — Implement scheduler and guarded transitions in src/alveo/orchestration/scheduler.py. Verify the specified cases in `tests/orchestration/test_leases_and_cancel.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/authority-recovery.md#completed-task-evidence).
- [x] T009 [US3] FR-005-009 — Implement intent/receipt storage and reconciliation in src/alveo/orchestration/effects.py. Verify the specified cases in `tests/orchestration/test_effect_crash_windows.py` and retain the result for the tested revision. [Evidence](evidence/effect-recovery.md).
- [x] T010 [US3] FR-005-010 — Implement restart and backup coordination in src/alveo/orchestration/recovery.py. Verify the specified cases in `tests/orchestration/test_restore_and_ownership.py` and retain the result for the tested revision. [Evidence](evidence/restore-admission.md).
- [x] T011 [US3] FR-005-011 — Implement the event journal, hooks and replay in src/alveo/orchestration/events.py. Verify the specified cases in `tests/orchestration/test_hook_replay.py` and retain the result for the tested revision. [Provider-free request hook verification](evidence/local-request-runs.md#request-hook-replay). [Evidence](evidence/lifecycle-hooks.md). [Concurrent WAL rotation regression](../011-release/evidence/core.md#concurrent-journal-check).
- [x] T015 [US3] FR-005-015 — Adapt pinned native AI-DLC qualification and plugin/Sensor evidence in `src/alveo/providers/workflows/aidlc.py`. Run isolated contract fixtures and a real supported local CLI in `tests/integration/test_aidlc_upstream_contract.py`. Prove scoped resume, native owner conflict refusal and zero-exit failed-verdict handling. [Evidence](evidence/aidlc-upstream-contract.md).

## Phase 4 — US4 Accept integrated results

- [x] T012 [US4] FR-005-012 — Implement integration and independent acceptance in src/alveo/orchestration/integration.py. Verify the specified cases in `tests/orchestration/test_integrated_acceptance.py` and retain the result for the tested revision. [Evidence](evidence/integrated-acceptance.md).
- [x] T013 [US4] FR-005-013 — Implement failure escalation and convergence in src/alveo/orchestration/convergence.py. Verify the specified cases in `tests/orchestration/test_repair_exhaustion.py` and retain the result for the tested revision. [Evidence](../011-release/evidence/authoring-convergence-and-evolution.md#completed-task-evidence).

[Local routing, validation and run-planning evidence](evidence/local-run-planning.md).

[Advisor and hook replay verification](../011-release/evidence/verified-wizards-and-journal.md#verified-foundations).

## US2 · OpenBot task batches (FR-005-016)

- [x] T017 [P] Validate project role selection, dependency readiness, scopes and snapshot identity using canonical inputs. [Evidence](evidence/openbot-batches.md).
- [x] T018 [P] Persist private bindings, dispatch reservations and verified result references with replay and concurrency protection. [Evidence](evidence/openbot-batches.md).
- [x] T019 Connect CLI previews and bounded parallel Desktop execution, status, revalidation and rework. Depends on T017 and T018. [Evidence](evidence/openbot-batches.md).
- [x] T020 Verify SC-005-016 with isolated loopback clients, document limitations and review integration. Depends on T019. [Evidence](evidence/openbot-batches.md).

## US2 · Everyday assignment controls

- [x] T021 [P] FR-005-017 — Simplify ordinary setup and assignment controls, retain explicit limit rejection, and verify packaged guidance and batch help. [Evidence](evidence/chat-delegation.md).

## US2 · Task-scoped subagents

- [x] T022 [P] FR-005-018 — Bind a coordinator assignment and proposed independent parts to the current parent, validated team and project capacity. [Evidence](evidence/chat-delegation.md).
- [x] T023 FR-005-018 — After T022 implement one-time approved handoff, restart inspection and group completion records in the private event store. Test replay and ambiguous outcomes. [Evidence](evidence/chat-delegation.md).
- [x] T024 FR-005-018 — After T023 integrate native Codex delegation, sequential fallback and existing OpenBot assignments in the Skill, verify the installed CLI and record the scope of host validation. [Evidence](evidence/chat-delegation.md).

## US2 · Persistent Codex project chats

- [x] T025 [P] FR-005-019 — Route ready tasks to eligible roles using locked inputs. Check Markdown, Spec Kit, conflicts and stale requests. [Evidence](evidence/project-chats.md).
- [x] T026 [P] FR-005-019 — Persist reviewed roster operations, local project bindings and one-time claims. Test duplicates, registration identity, restart and uncertain creation. [Evidence](evidence/project-chats.md).
- [x] T027 FR-005-019 — Integrate T025 and T026 with assignment, progress, direct activity, result correlation and reconciliation. Test stale, foreign and cancelled work. [Evidence](evidence/project-chats.md).
- [x] T028 FR-005-019 — Integrate the project Skill and CLI, document host requirements and verify installed behavior and review findings after T027. [Evidence](evidence/project-chats.md).

## US2 — Balanced groups

- [x] T029 [P] [US2] FR-005-020, SC-005-020 — Implement Balanced group continuation in src/alveo/orchestration/project_chats.py and linked protocol modules. Exercise restart, approved follow-ups, denials, review and integration in tests/integration/test_balanced.py. [Evidence](../001-platform/evidence/chat-start.md#orchestration).

- [x] T030 [US2] FR-005-021, SC-005-021 — Implement the opt-in legacy binding in src/alveo/orchestration/chat_team.py. Verify preservation and isolation in tests/integration/test_chat_team.py. [Evidence](../001-platform/evidence/chat-start.md#orchestration).

## US2 — Automatic code planning

- [x] T031 [US2] FR-005-022, SC-005-022 — After T029 and T030 derive a single scoped code plan, reject incompatible Astro requirements before dispatch and cover the installed coordinator flow. Verify tests/integration/test_chat_planning.py and the existing chat suites. [Evidence](evidence/automatic-planning.md).

## Daily work and team operations

- [x] T032 FR-005-023 — P1.11 Restore project state and determine the next safe action from the private journal when the coordinator returns. [Evidence](evidence/resume.md).
- [x] T033 FR-005-024 — P1.12 Summarize staff, pending work, blockers, review and delivery in human and structured formats. [Evidence](evidence/resume.md).
- [x] T034 FR-005-025 — P1.13 Detect required files for existing projects with safe explicit context proposals alongside new-file planning. [Evidence](evidence/resume.md).
- [x] T035 FR-005-026 — P1.15 Simplify acceptance of a verified patch using exact approval, revalidation and non-destructive delivery. [Evidence](evidence/accept.md).
- [x] T036 FR-005-027 — P1.18 Offer everyday coordination from natural language through the project Skill and existing tools. [Evidence](evidence/resume.md).
- [x] T037 FR-005-028 — P2.2 Observe background progress locally until stopped and surface actionable transitions without implicit dispatch. [Evidence](evidence/resume.md).
- [x] T038 FR-005-029 — P2.3 Identify missing specialists and prepare their reviewed addition within existing limits. [Evidence](evidence/resume.md).
- [x] T039 FR-005-030 — Detect possible context drift and guide recovery inside the employee's existing chat. [Evidence](evidence/same-chat.md).
- [x] T040 FR-005-031 — P1 Derive per-worker health, prepare recovery and carry a checkpoint into matching previews. [Evidence](evidence/employee-context.md).
- [x] T041 FR-005-032 — P1 Recommend specialists across a ready wave and respect owner assignments. [Evidence](evidence/employee-context.md).
- [x] T042 FR-005-033 — P1 Validate scoped office selections in the coordinator and prepare an exact, reviewable assignment group. [Evidence](evidence/office-requests.md).

## US2 — Successive coordination

- [x] T043 FR-005-034 — Share dependency gates between dispatch and projected waves. Test serial and phase barriers, overlaps, unresolved references, cycles and fresh canonical reads. [Verification](evidence/coordinator-waves.md).
- [x] T044 FR-005-035 — After T043, use refreshed host activity and explicit choices for Guided worker recommendations. Exercise the installed CLI, denial and read-only behavior. [Verification](evidence/coordinator-waves.md).
- [x] T045 FR-005-036 — After T044 and separate grant, run authorized dependent waves only after verified predecessor acceptance. Test replay and interruption. [Verification](evidence/milestone-delivery.md).
- [x] T046 FR-005-036 — Support scoped inter-agent handoffs with minimized messages and verified recipients. Test scope, escalation and replay. [Verification](evidence/milestone-delivery.md).
- [x] T047 FR-005-036 — Resolve eligible change conflicts in isolated workspaces, retest merged bytes and escalate ambiguous conflicts. [Verification](evidence/chat-conflicts.md).
- [x] T048 FR-005-036 — Support a persistent coordinator with explicit startup, stop, revocation and restart reconciliation. [Verification](evidence/foreground-coordinator.md).
- [x] T049 FR-005-036 — Recover context automatically in the same chat with current task pins, bounded recovery and escalation on repeated failure. [Verification](evidence/milestone-delivery.md).
- [x] T050 FR-005-036 — Prepare authorized PRs and respond to CI using exact revisions, least privilege and independent acceptance. [Verification](evidence/github-draft.md).
- [x] T051 FR-005-036 — P1 Advance a currently authorized Balanced group to its next human or host boundary, including local tests, repair, peer review and integration. Verify interruption, peer drift, replay and the installed command under ADR-054. [Verification](evidence/checkpoints.md).
- [x] T052 FR-005-036, SC-005-036 — P1 Propose a same-profile wave from current ready rows with a single Balanced group preview. Preserve one-task behavior and fail closed on stale approval or unsafe scope. [Verification](evidence/checkpoints.md).
- [x] T053 FR-005-034, FR-005-036 — Surface the first practical code checkpoint and prepare an exact Balanced group from fresh observations. Verify safe status, private preview, stale denials and installed use. [Verification](evidence/milestone.md).
- [x] T054 FR-005-037, SC-005-037 — P0 Resume a project with the default journal and show native check suggestions. [Verification](../001-platform/evidence/start-and-project-checks.md).
- [x] T055 FR-005-038, SC-005-038 — P1 Bind one Balanced assignment to the reviewed private adapter, verify through integrated retest and prove installed use. [Verification](../001-platform/evidence/start-and-project-checks.md).
- [x] T056 FR-005-034 — Correct misleading resume advice for a stopped first wave. Distinguish manual review, missing references, order and cycles in the next action without exposing task text. Verify on a real owner checkpoint and with denied assignment tests. [Verification](evidence/coordinator-waves.md#first-wave-decision-on-resume).
