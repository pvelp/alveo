# Tasks: Runtime adapters and isolation

**Input** [Specification](spec.md) and [implementation plan](plan.md)

**Prerequisites** Owner approval of related ADRs and dependency readiness in the [project index](../../docs/project/index.md). Add each proof first and run it against the normal entry point after implementation.

## US1 - Verify runtime profiles

- [x] T001 [US1] Define typed ports, profile/mode records and normalized lifecycle, session and evidence types in `src/alveo/domain/runtime.py` (FR-006-001, FR-006-002). Prove optional operations, unknown event handling and domain-neutral serialization in `tests/contract/runtimes/test_adapter_port.py`. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).
- [x] T002 [US1] Implement credential-free discovery and version/flag/enforcement admission in `src/alveo/providers/runtimes/profiles.py` (FR-006-002, FR-006-003). Prove changed binary/configuration, unknown version, unavailable isolation and partial capabilities cannot satisfy a required profile in `tests/contract/runtimes/test_profile_admission.py`. [Local preflight](evidence/local-preflight.md). [Evidence](evidence/process-boundary.md#t002).
- [x] T003 [US1] Enforce argv, scoped working directory and environment, streaming bounds, cancellation, cleanup and durable outcome handling in `src/alveo/providers/runtimes/process.py` (FR-006-001, FR-006-003, FR-006-007). Prove runtime effect denial, redacted subprocess output, cancelled child cleanup, final-result race and failed stream handling in `tests/integration/runtimes/test_process_boundary.py`. [Evidence](evidence/process-boundary.md#t003).
- [x] T004 [US1] Project approved instructions, roles, skills and bootstrap into native documented locations in `src/alveo/providers/runtimes/native.py` (FR-006-004). Prove repeated projection, user-file preservation, canonical stage ownership and incompatible skill requirements in `tests/contract/runtimes/test_native_projection.py`. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).

## US2 - Execute in Codex

- [x] T005 [US2] Implement available Codex profiles, argv and event translation, supported approval/cancel/resume and native account handoff in `src/alveo/providers/runtimes/codex.py` (FR-006-001, FR-006-005, FR-006-007). Prove pinned JSONL and SDK or App Server contracts where selected, project session binding and distinction between terminal status and structured output in `tests/contract/runtimes/test_codex.py`. [Evidence](evidence/headless-and-local.md#t005-codex).
- [x] T006 [US2] Verify authenticated Codex invocation, structured result, native artifact collection, scope denial and supported cancellation/resume on the pinned version (FR-006-003, FR-006-005, FR-006-009). Capture observed version, isolation, exit status, usage availability and allowed/denied evidence in `tests/live/runtimes/test_codex.py`. [Evidence](evidence/native-codex.md).

## US3 - Execute in Claude

- [x] T007 [US3] Implement Claude Code and any selected Agent SDK profile, respecting native config, permission mode, available tools and entitlement in `src/alveo/providers/runtimes/claude.py` (FR-006-001, FR-006-006, FR-006-007). Prove event and schema mapping, unsupported approvals, invalid/cross-project resume, and lack of ambient MCP loading in `tests/contract/runtimes/test_claude.py`. [Evidence](evidence/headless-and-local.md#t007-claude-code).
- [ ] T008 [US3] Verify authenticated Claude invocation, result, artifact collection, observable permission denial and conditional cancellation/resume on the pinned profile (FR-006-003, FR-006-006, FR-006-009). Prove controlled scope for both shell and non-shell tools in `tests/live/runtimes/test_claude.py`. [Partial evidence](../011-release/evidence/integrated-journeys.md#outstanding-gates).

## US4 - Extend and publish capabilities

- [x] T009 [US4] Ship the versioned extension registry, example plugin and reusable harness under `src/alveo/providers/runtimes/generic.py`, `examples/runtime-plugin/` and `tests/contract/runtimes/` (FR-006-001, FR-006-008). Prove extension API mismatch and denial when capability claims exceed evidence in `tests/contract/runtimes/test_extension.py`. [Extension verification](evidence/extension.md).
- [x] T010 [US4] If selected, implement the optional OpenAI-compatible local model profile through the broker in `src/alveo/providers/runtimes/local_model.py` (FR-006-003, FR-006-008). Prove tool- and schema-unsupported fallback and broker enforcement in `tests/contract/runtimes/test_local_model.py`. [Evidence](evidence/headless-and-local.md#t010-local-model).
- [x] T011 [US4] Publish profile setup, exact tested versions, notices, limitations and verification commands in `docs/runtime-adapters.md` with evidence linked to the [integration audit](../../docs/project/integrations.md) (FR-006-002, FR-006-009). Verify the capability report covers every supported profile and differentiates fixture, probe and live results in `tests/contract/runtimes/test_evidence_matrix.py`. Include manual file, Work desktop, Work cloud and unavailable account capabilities separately (FR-006-012). [Verification results](evidence/runtime-matrix.md).

- [x] T012 [US4] FR-006-010, FR-006-012 — Prepare versioned task files, source manifests, local references and separately approved portable Markdown exports in the runtime and CLI paths. Depend on scoped workspace/employee selection, context assembly and 002 audience controls. Exercise least disclosure, single-copy instructions, secret and path exclusion, expiry, cleanup and old native projections with synthetic projects. [Initial owner-local preparation](evidence/task-preparation.md). [Evidence](evidence/file-exchange.md).
- [x] T013 [US4] FR-006-011 — After T012, bind file results and task transitions to coordinator state and the canonical task owner. Validate identifiers, declared output paths, base hashes, receipts, locks, source evidence and independent review. Prove concurrent edits survive, stale and foreign results fail, replay is idempotent and an unverified submission stays pending. [Evidence](evidence/file-exchange.md).
- [x] T014 [US4] FR-006-009, FR-006-012 — After T012 and T013, record an operator-authorized manual Work/Codex handoff on an entitled client using disposable content. Record selected mode, versions, accessible files, read/write and result acceptance. Record missing permissions or unavailable modes explicitly. Cloud transfer requires separately authorized destination and contents. [Manual transport evidence and operator acceptance](evidence/manual-codex.md#operator-decision).

## US4 — Operator delivery (FR-006-013, SC-006-005)

- [x] T015 [P] [US4] Implement pinned OpenBot Desktop discovery, agent selection, delivery and status. Verify local protocol and refusal cases. [Evidence](evidence/operator-delivery.md)
- [x] T016 [P] [US4] Implement a pinned Codex CLI transport using the existing adapter and an isolated operator profile. Verify bounded execution and proposal validation. [Evidence](evidence/operator-delivery.md)
- [x] T017 [US4] Integrate T015 and T016 with portable exchange, separate consent, scoped receipts and CLI documentation. Verify stale, duplicate and failed transfers. [Evidence](evidence/operator-delivery.md)
- [x] T018 [US4] Observe an approved real product cycle with Codex and Desktop, retain independent evidence for the actual clients and review the outcome. [Verification](evidence/product-cycle.md).

## US4 — Scoped code exchange (FR-006-014, SC-006-006)

- [x] T019 [P] [US4] Validate file selection, changes, patches and review findings against explicit scope. [Evidence](evidence/code-delivery.md)
- [x] T020 [P] [US4] Support bounded structured code replies on the pinned Codex and Desktop transports while preserving text delivery. [Evidence](evidence/code-delivery.md)
- [x] T021 [P] [US4] Run the approved unittest profile offline with limits and verify real container outcomes. [Evidence](evidence/code-delivery.md)
- [x] T022 [US4] Connect T019–T021 to the approved exchange and CLI, verify both client orders and stale or repeated actions, document operator usage. [Evidence](evidence/code-delivery.md)

- [x] T023 [US4] FR-006-013 — Verify Desktop 0.89.0 alongside 0.88.0, including version drift and the installed offline probe. [Evidence](evidence/desktop-089.md).

## US4 — Persistent Codex code work (P0)

- [x] T024 [P] [US4] FR-006-015, SC-006-007 — Build private Git materialization in src/alveo/providers/runtimes/chat_worktree.py and verify isolation, patches and real parallel worktrees in tests/contract/runtimes/test_chat_worktree.py. [Evidence](evidence/chat-code.md).
- [x] T025 [P] [US4] FR-006-015, SC-006-007 — Reuse Python scope and proposal contracts in src/alveo/providers/runtimes/chat_code.py. Test screened input, disjoint writes, repairs, review and combined snapshots in tests/contract/runtimes/test_chat_code.py. [Evidence](evidence/chat-code.md).
- [x] T026 [US4] FR-006-015, SC-006-007 — Connect T025 to src/alveo/orchestration/project_chats.py and chat_protocol.py. Exercise exact assignment, typed receipts, privacy and restart in tests/integration/test_chat_delivery.py. [Evidence](evidence/chat-code.md).
- [x] T027 [US4] FR-006-016, SC-006-008 — After T024 and T026 implement approved offline test claims, review, repair and integration in src/alveo/orchestration/chat_delivery.py. Test races, failures and fresh revisions in tests/integration/test_chat_delivery.py. [Evidence](evidence/chat-code.md).
- [x] T028 [US4] FR-006-016, SC-006-008 — After T027 document the flow in src/alveo/catalog/skills/alveo/SKILL.md and docs/cli-guide.md. Verify installed behavior, local Git and Docker results and independent review in evidence/chat-code.md. [Evidence](evidence/chat-code.md).

## US4 — Web projects in persistent chats (P0)

- [x] T029 [P] [US4] FR-006-017, SC-006-009 — Extend code_contract.py, chat_code.py and chat_worktree.py under src/alveo/providers/runtimes for explicit web scopes. Exercise Python isolation, aliases, repair and patch checks in tests/contract/runtimes/test_web_scope.py. [Evidence](evidence/web-profile.md).
- [x] T030 [P] [US4] FR-006-018, SC-006-010 — Pin and provision the image and verified archives in src/alveo/providers/runtimes/web_tools.py. Verify safe reuse, substitution and approvals in tests/contract/runtimes/test_web_tools.py. [Evidence](evidence/web-profile.md).
- [x] T031 [P] [US4] FR-006-018, SC-006-010 — Implement the fixed Node runner under src/alveo/providers/runtimes/web_runner.cjs. Verify HTML, CSS, JS, TS and test outcomes with synthetic cases. [Evidence](evidence/web-profile.md).
- [x] T032 [US4] FR-006-017, FR-006-018, SC-006-009 — After T029 through T031 connect testbox.py to the new runner and bind chat_delivery.py to the approved profile throughout each revision. Test dispatch, repair, review and integration in tests/integration/test_web_delivery.py. [Evidence](evidence/web-profile.md).
- [x] T033 [US4] FR-006-017, FR-006-018, SC-006-010 — After T032 verify packaging and offline Docker on a synthetic website in tests/acceptance/test_web_installed.py. Update the Skill, docs/cli-guide.md, notices and independent review evidence. [Evidence](evidence/web-profile.md).

## US4 — React and Next.js browser delivery (P0)

- [x] T034 [P] [US4] FR-006-019, SC-006-011 — Validate framework files and immutable browser cases in src/alveo/providers/runtimes/code_contract.py and chat_code.py. Cover profile isolation and invalid inputs. [Evidence](evidence/frontend.md).
- [x] T035 [P] [US4] FR-006-020, SC-006-011 — Prepare verified profiles in src/alveo/providers/runtimes/web_tools.py and src/alveo/cli/project_chats.py. Test preview, integrity and reuse. [Evidence](evidence/frontend.md).
- [x] T036 [P] [US4] FR-006-020, SC-006-012 — Implement offline React and Next.js builds in src/alveo/providers/runtimes/frontend_build.cjs. Exercise real production builds and failures. [Evidence](evidence/frontend.md).
- [x] T037 [P] [US4] FR-006-021, SC-006-012 — Implement isolated Chromium scenarios in src/alveo/providers/runtimes/frontend_browser.cjs. Exercise interactions, device, motion and negative checks. [Evidence](evidence/frontend.md).
- [x] T038 [US4] FR-006-019 through FR-006-021, SC-006-011 — After T034–T037 connect src/alveo/providers/runtimes/testbox.py and src/alveo/orchestration/chat_delivery.py. Verify bounded transfer, freshness, repair, review and combined verification. [Evidence](evidence/frontend.md).
- [x] T039 [US4] FR-006-019 through FR-006-021, SC-006-012 — After T038 verify the wheel in tests/acceptance/test_frontend_installed.py. Update Skill, docs/cli-guide.md, notices and independent review evidence. [Evidence](evidence/frontend.md).

## Daily work and team operations

- [x] T040 FR-006-022 — P1.14 Derive test and browser scenarios for review from expected behavior without accepting untrusted commands. [Evidence](evidence/visual-checks.md).
- [x] T041 FR-006-023 — P1.16 Verify lockfile dependencies and provision a bounded static Astro build from cached packages in isolated Docker. [Evidence](evidence/astro.md).
- [x] T042 FR-006-024 — P1.17 Capture private Playwright screenshots for visual review and retain no shared image content. [Evidence](evidence/visual-checks.md).
- [x] T043 FR-006-023, SC-006-023 — P1 Extend the reviewed Astro snapshot check to populated and empty collections in independent offline builds. Verify the installed compiler path, denial, stale input and negative content checks. [Verification](evidence/astro-collections.md).
- [x] T044 FR-006-023, SC-006-024 — P1 Verify explicit Balanced Astro work from assignment through failed tests, one repair, independent review and retested patch in a clean wheel. [Verification](evidence/astro-balanced.md).
- [x] T045 FR-006-025, SC-006-025 — P1 Detect build systems, test options and uncertainty for new and existing projects without running their code. [Verification](../001-platform/evidence/start-and-project-checks.md).
- [x] T046 FR-006-026, SC-006-026 — P1 Validate generic text scopes, private check settings, allowed extensions and immutable baseline tests. [Verification](../001-platform/evidence/start-and-project-checks.md).
- [x] T047 [P] FR-006-026, SC-006-026 — P1 Run the selected image offline with exact arguments and bounded JUnit evidence. Verify local Docker behavior. [Verification](../001-platform/evidence/start-and-project-checks.md).
- [x] T048 FR-006-013, SC-006-005 — Verify OpenBot Desktop 0.92.0 with the correct CLI digest and nonterminal delivery status. Retain the prior version pins and reject mismatched sessions. [Verification](evidence/desktop-092.md).
- [x] T049 FR-006-027, SC-006-027 — Add an optional independent Desktop review for an applied chat integration. Verify one-shot authority and receipt recovery with local fixtures. [Verification](evidence/product-cycle.md).

- [x] T050 FR-006-013, SC-006-005 — Pin OpenBot Desktop 0.95.0, verify the installed client and check session drift, pending and completed delivery without retry. [Verification](evidence/desktop-095.md)
- [x] T051 FR-006-013, SC-006-005 — Validate the automatic upgrade to 0.96.5 with the same CLI digest and a distinct session identity. [Verification](evidence/desktop-095.md#automatic-upgrade-to-0965).
