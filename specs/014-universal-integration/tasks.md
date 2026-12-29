# Universal integration tasks

## P0 · First use

- [x] T001 [P] FR-014-001 / SC-014-001 Read-only MCP tools. [Proof](evidence/mcp.md)
- [x] T002 [P] FR-014-002 / SC-014-002 Installable local Codex plugin. [Proof](evidence/clients.md)
- [x] T003 FR-014-003 / SC-014-003 Start from one sentence. [CLI proof](evidence/clients.md)
- [ ] T004 FR-014-004 / SC-014-004 Complete Codex delivery. [Discovery](evidence/clients.md) and [offline acceptance](evidence/regression.md) passed. Live delivery pending.

## P1 · Everyday work

- [x] T005 [P] FR-014-005 / SC-014-005 Office controls. [Proof](evidence/office.md)
- [x] T006 [P] FR-014-006 / SC-014-006 Endurance. [Synthetic proof](evidence/endurance.md)
- [ ] T007 [P] FR-014-007 / SC-014-007 Speed, usability, quality and context. [First-use and ready-team pilots](evidence/metrics.md) and [adaptive three-way comparison](evidence/metrics.md#adaptive-three-way-pilot). [Matched repeat](../019-delivery-performance/evidence/verification.md#t010-observations). Other scenarios and human measures pending.

## P2 · Optional clients

- [ ] T008 FR-014-008 / SC-014-008 Optional OpenClaw and Lobster adapters. [Local checks, native clients pending](evidence/clients.md#t008--local-status-boundary)

## P1 · Optional Google clients and Gemini models

- [x] T009 FR-014-009 / SC-014-009 Audit Google clients, migration paths and SDK compatibility in docs/project/integrations.md. Record required decisions in docs/project/adr.md. [Assessment and local checks only](evidence/google.md).
- [ ] T010 [P] FR-014-010 / SC-014-010 After T009 verify reusable Skill and optional scoped MCP in integrations/antigravity/ and tests/acceptance/. Test one-sentence startup and return.
- [ ] T011 [P] FR-014-011 / SC-014-011 After T009 add an optional Gemini provider in src/alveo/providers/runtimes/ with failure and authority tests in tests/contract/runtimes/.
- [ ] T012 FR-014-012 / SC-014-012 After T010 and T011 verify mixed teams, restart and safe handoff through src/alveo/orchestration/ and tests/integration/.
- [ ] T013 FR-014-013 / SC-014-013 After T012 run authorized host and model trials in tests/live/ using measurements.md. Record results in evidence/ and update integrations/README.md.

## Installed clients

- [x] T014 [P0] FR-014-002 / SC-014-002 Verify plugin installation and recovery on the separate bundled Codex client in a disposable profile. Preserve refusal of unverified versions and separate live delivery under T004. [Verification](evidence/clients.md#bundled-client-discovery)

## Local startup

- [x] T015 [P0] FR-014-007 / SC-014-007a Reduce unrelated CLI work on direct starts. Verify parity, project preservation, approvals, completion, public surfaces and paired wheel timings. [Installed comparisons and regression checks](evidence/direct-start.md)
