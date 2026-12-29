# Portable team tasks

[Spec](spec.md) · [Plan](plan.md) · [Local verification](evidence/local.md)

- [x] T001 [US1] FR-031-001 / SC-031-001 Read verified local bindings and surface pending work without writes. Test isolation and collisions.
- [x] T002 [US1] FR-031-002 / SC-031-002 After T001 and ADR-089, reserve, reconcile and reuse verified Codex views in the private journal. Test interruption and replay.
- [x] T003 [US2] FR-031-003 / SC-031-003 After T002, implement preview, durable send and recovery by receipt. Test duplicate, changed and uncertain input.
- [x] T004 [US2] FR-031-004 / SC-031-004 After T003, expose the flow through the installed Skill and CLI and verify compatibility.
- [x] T005 [US3] FR-031-005 / SC-031-005 After T004 and live owner approval, prove the round trip in both real clients. [Preflight](evidence/preflight.md) · [Host checks](evidence/desktop.md)
- [x] T006 [US4] FR-031-006 / SC-031-006 Before the live part of T005, verify a text advisor beside both native roles, mixed roster recovery and unchanged permissions. [Evidence](evidence/preflight.md#t006-mixed-teams)
