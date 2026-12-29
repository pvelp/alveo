# One project and one team across local clients

[Plan](plan.md) · [Tasks](tasks.md) · [ADR-089](../../docs/project/adr.md#adr-089--one-local-project-and-reusable-employee-identities)

## US1 · P0 · Open my existing project

FR-031-001 / SC-031-001 From the same registered directory, recover known
OpenBot employee identities and Codex project chats without modifying the
project or starting an agent. Never infer identity from names, a copied
checkout, or an arbitrary Desktop agent list. An unseen employee needs
explicit selection. Report missing evidence and unresolved work.

FR-031-002 / SC-031-002 Review one exact mapping. Attach confirmed chats
and create only missing Codex views after approval. Keep separate employees
with identical roles distinct. Reopening must produce zero creation calls.
Handle interruption before and after the host responds without replacing a
worker or duplicating a chat. Never create an OpenBot agent.

## US2 · P0 · Talk to the same person

FR-031-003 / SC-031-003 Address an employee from their own Codex chat.
Preview and approve one text assignment. Bind the receipt to the exact
project, employee, thread, session and request. Never pass through secrets,
host permissions or other conversations. Surface failure or uncertainty
without silent retry, reassignment, task completion or acceptance.

FR-031-004 / SC-031-004 Explain and operate the flow from the installed
coordinator Skill. Return to the same OpenBot recipient after switching
clients. Never treat a chat view as a second independent reviewer.

## US3 · P1 · Prove continuity

FR-031-005 / SC-031-005 Test OpenBot → Codex → Codex → OpenBot with a
real isolated employee and owner-approved calls. Verify the same files,
no extra employees or duplicate task, matching reply and unchanged grants.
Record simulation separately. Do not change the frozen beta.

## US4 · P0 · Keep the existing native team

FR-031-006 / SC-031-006 Allow a dedicated OpenBot text advisor alongside
a fully assigned native roster. Require the existing approvals. Preserve
native roles, registration, capacity, chat ownership and every pending
decision. Surface the linked advisor on a normal return to a mixed team.
