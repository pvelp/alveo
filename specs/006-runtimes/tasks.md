# Tasks: Runtime adapters and isolation

**Input** [Specification](spec.md) and [implementation plan](plan.md)

**Prerequisites** Owner approval of related ADRs and dependency readiness in the [project index](../../docs/project/index.md). Add each proof first and run it against the normal entry point after implementation.

## US1 - Verify runtime profiles

- [x] T001 [US1] Define typed ports, profile/mode records and normalized lifecycle, session and evidence types in `src/alveo/domain/runtime.py` (FR-006-001, FR-006-002). Prove optional operations, unknown event handling and domain-neutral serialization in `tests/contract/runtimes/test_adapter_port.py`. [Evidence](../011-release/evidence/offline-coordinator.md#completed-task-evidence).
- [ ] T002 [US1] Implement credential-free discovery and version/flag/enforcement admission in `src/alveo/providers/runtimes/profiles.py` (FR-006-002, FR-006-003). Prove changed binary/configuration, unknown version, unavailable isolation and partial capabilities cannot satisfy a required profile in `tests/contract/runtimes/test_profile_admission.py`.
- [ ] T003 [US1] Enforce argv, scoped working directory and environment, streaming bounds, cancellation, cleanup and durable outcome handling in `src/alveo/providers/runtimes/process.py` (FR-006-001, FR-006-003, FR-006-007). Prove runtime effect denial, redacted subprocess output, cancelled child cleanup, final-result race and failed stream handling in `tests/integration/runtimes/test_process_boundary.py`.
- [x] T004 [US1] Project approved instructions, roles, skills and bootstrap into native documented locations in `src/alveo/providers/runtimes/native.py` (FR-006-004). Prove repeated projection, user-file preservation, canonical stage ownership and incompatible skill requirements in `tests/contract/runtimes/test_native_projection.py`. [Evidence](../011-release/evidence/sidecar-standalone.md#completed-task-evidence).

## US2 - Execute in Codex

- [ ] T005 [US2] Implement available Codex profiles, argv and event translation, supported approval/cancel/resume and native account handoff in `src/alveo/providers/runtimes/codex.py` (FR-006-001, FR-006-005, FR-006-007). Prove pinned JSONL and SDK or App Server contracts where selected, project session binding and distinction between terminal status and structured output in `tests/contract/runtimes/test_codex.py`.
- [ ] T006 [US2] Verify authenticated Codex invocation, structured result, native artifact collection, scope denial and supported cancellation/resume on the pinned version (FR-006-003, FR-006-005, FR-006-009). Capture observed version, isolation, exit status, usage availability and allowed/denied evidence in `tests/live/runtimes/test_codex.py`.

## US3 - Execute in Claude

- [ ] T007 [US3] Implement Claude Code and any selected Agent SDK profile, respecting native config, permission mode, available tools and entitlement in `src/alveo/providers/runtimes/claude.py` (FR-006-001, FR-006-006, FR-006-007). Prove event and schema mapping, unsupported approvals, invalid/cross-project resume, and lack of ambient MCP loading in `tests/contract/runtimes/test_claude.py`.
- [ ] T008 [US3] Verify authenticated Claude invocation, result, artifact collection, observable permission denial and conditional cancellation/resume on the pinned profile (FR-006-003, FR-006-006, FR-006-009). Prove controlled scope for both shell and non-shell tools in `tests/live/runtimes/test_claude.py`.

## US4 - Extend and publish capabilities

- [ ] T009 [US4] Ship the versioned extension registry, example plugin and reusable harness under `src/alveo/providers/runtimes/generic.py`, `examples/runtime-plugin/` and `tests/contract/runtimes/` (FR-006-001, FR-006-008). Prove extension API mismatch and denial when capability claims exceed evidence in `tests/contract/runtimes/test_extension.py`.
- [ ] T010 [US4] If selected, implement the optional OpenAI-compatible local model profile through the broker in `src/alveo/providers/runtimes/local_model.py` (FR-006-003, FR-006-008). Prove tool- and schema-unsupported fallback and broker enforcement in `tests/contract/runtimes/test_local_model.py`.
- [ ] T011 [US4] Publish profile setup, exact tested versions, notices, limitations and verification commands in `docs/runtime-adapters.md` with evidence linked to the [integration audit](../../docs/project/integrations.md) (FR-006-002, FR-006-009). Verify the capability report covers every supported profile and differentiates fixture, probe and live results in `tests/contract/runtimes/test_evidence_matrix.py`.
