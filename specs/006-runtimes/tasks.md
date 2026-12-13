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
- [ ] T018 [US4] Observe an approved real product cycle with Codex and Desktop, retain independent evidence for the actual clients and review the outcome.

## US4 — Scoped code exchange (FR-006-014, SC-006-006)

- [x] T019 [P] [US4] Validate file selection, changes, patches and review findings against explicit scope. [Evidence](evidence/code-delivery.md)
- [x] T020 [P] [US4] Support bounded structured code replies on the pinned Codex and Desktop transports while preserving text delivery. [Evidence](evidence/code-delivery.md)
- [x] T021 [P] [US4] Run the approved unittest profile offline with limits and verify real container outcomes. [Evidence](evidence/code-delivery.md)
- [x] T022 [US4] Connect T019–T021 to the approved exchange and CLI, verify both client orders and stale or repeated actions, document operator usage. [Evidence](evidence/code-delivery.md)

- [x] T023 [US4] FR-006-013 — Verify Desktop 0.89.0 alongside 0.88.0, including version drift and the installed offline probe. [Evidence](evidence/desktop-089.md).
