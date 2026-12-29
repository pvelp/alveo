# Project operations in Office

Owner request for five parallel tracks after 032. [Decision](../../docs/project/adr.md#adr-094--project-operations-in-the-interactive-office).
Each numbered scenario is independently testable. New permissions require approval.

## P0

* FR-033-01 / US1. As an owner I describe one goal and see work split across
  available employees, deadlines, dependencies, independent waves and quality
  criteria. Reject stale, cyclic or unstaffed plans. Keep review, rework and
  critical decisions explicit. SC-01 requires a branched plan, a blocked successor,
  a rejected result and a reviewed retry before release of dependent work.
* FR-033-02 / US2. As a manager I recognize a person across refreshes by identity,
  appearance, role and profession, inspect their project history and performance,
  and keep preferences and decisions scoped to this assignment. SC-02 requires
  isolation across projects and changed bindings, including duplicate roles.
  Cross-project learning only through reviewed Evolution.
* FR-033-03 / US3. As an operator I work from the pixel Office, with goal entry,
  a keyboard-accessible draggable board, employee and team activity, answers,
  result review and alerts. SC-03 requires browser proof of safe transitions,
  accessible alternatives and immutable native progress. Files, project switching
  and live conversations require explicit scoped integrations.

## P1

* FR-033-04 / US4. As a new team I can choose a professional playbook in software,
  marketplace, travel, video, marketing, defensive security or business. SC-04
  requires distinct professional procedures, tools, criteria and qualification
  examples across all seven. Recommendations confer no tool authority.
* FR-033-05 / US5. As an ongoing business I can preview recurring work, identify
  missed occurrences, pause and recover. SC-05 requires ordered travel operations,
  duplicate protection, timezone and pause tests. Event sources and service
  delivery must preserve separate authorization and recovery.

## Boundaries

Keep one existing registration and team. No commercial content in fixtures,
logs or commits. The reference project is a read-only acceptance surface for
aggregate status. All write, scheduling, rework and provider cases use isolated
fixtures. Do not equate simulated provider results with live calls.

## Acceptance boundaries

* SC-01. In a synthetic registered software project, accepting one parallel
  proposal cannot release QA. After one corrected proposal and the other
  accepted reply, allow the next wave. Recheck earlier evidence and reject
  stale confirmations if an employee takes on native work.
* SC-02. Reusing the same employee in another business keeps the identity
  and avatar. Never inherit a chat, private Office note, assignment or
  authority. Procedure transfer requires pre-existing signed gates.
* SC-03. Both pointer and keyboard actions show the exact change before
  committing it. Accepting an Office draft must leave the authoritative
  project backlog and code untouched. The approved ADR-094 extension permits
  an explicit switch among existing projects, team and individual history
  from Office assignments, one verified reply at a time and selected PNG or
  JPEG previews. Reject obsolete versions, changed files, wrong assignments
  and requests for arbitrary paths. Do not copy client conversations.
* SC-04. Each recommendation includes work instructions, checks, suggested
  tools and a qualification case. A revoked procedure cannot be restored by
  viewing the corresponding role guide.
* SC-05. Session-only automatic creation is optional. No unapproved catch-up,
  delivery, retry or appointment of a replacement employee. Confirm a preview
  for missed work. Events and service receipts use existing authorized APIs.
