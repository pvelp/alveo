# Universal projects and shared teams · delivery plan

[Spec and scenario matrix](spec.md) · [Backlog](tasks.md) · [Constitution](../../.specify/memory/constitution.md)

## Summary

The owner approved all four priorities for local development and synthetic
verification under [ADR-090](../../docs/project/adr.md#adr-090--universal-projects-and-scoped-local-operations).
Independent contract work can proceed in parallel. Acceptance remains ordered.
Keep external effects, installation, background operation and migration out
of these checks. Record results in [local evidence](evidence/local.md).

## Technical context and reuse

Build on the local Python CLI, installed chat Skill, existing project registry,
private journal, knowledge sources, delivery checks and Office. Preserve the
same underlying project across chat and CLI. Keep Office a view of those
records. A host-specific feature must advertise availability and limitations.
No new service, storage migration or tooling dependency is selected here.

| Story | Existing boundaries to consult | Proposed work |
|---|---|---|
| US1 | [Workspace](../../docs/project/adr.md#adr-017--workspace-identity-and-source-ownership), [portable team](../031-portable-team/spec.md), [canonical sources](../003-canon/spec.md) | Extend startup, role selection and deliverables. Preserve plain-folder operation. Reuse an employee only through an explicit project assignment. |
| US2 | [Registry](../004-registry/spec.md), [runtimes](../006-runtimes/spec.md), [Evolution](../009-learning/spec.md) | Review supported upstream tools, licenses and media handling before adding integrations. Keep professional learning distinct from project history. |
| US3 | [Orchestration](../005-orchestration/spec.md), [knowledge](../008-knowledge/spec.md), [authority](../002-security/spec.md) | Reuse occurrence tracking, provenance and approval records. Reconcile uncertain outcomes before any retry. |
| US4 | [Workforce](../015-autonomous-workforce/spec.md), [team delivery](../016-team-delivery/spec.md) | Project existing observations into Office. Use the same permissions, coordinator and receipt checks for actions from every surface. |

## Constitution check

- Preserve one owner per source, including each software subproject's existing
  Spec Kit backlog. Keep AI-DLC for software work. Preserve unrelated files.
- Start with read-only discovery. Preview setup from one request, ask only
  for missing decisions and permit cancellation without writes. Do not start
  clients, install tools, send messages or publish as a side effect of planning.
- Review substantial design choices and expanded authority in the
  [project ADR](../../docs/project/adr.md) before the affected work. In
  particular, the existing client bridge does not authorize cross-project
  identity sharing, data transfer, background work or external publication.
- Separate employee identity, assignment, project memory, approved reusable
  procedure and credentials. Reject ambiguous identity, revoked access, stale
  evidence and self-review across clients. All consequential actions need
  current authority even before the richer controls in T025 are available.
- Preserve versioned interfaces and the current installation path. Check
  backward compatibility and migration or rollback before changing contracts.

## Delivery sequence

The [task file](tasks.md) owns dependencies and status. Deliver US1 → US2 →
US3 → US4. Within each phase, run independent work only with disjoint files,
resources and permissions. First validate a store listing in a plain folder,
then the equivalent video and travel flows before advancing. The store is
the first example, never a substitute for the other two. Preserve the existing
software journey as a regression check throughout.

## Verification

The matrix in [spec.md](spec.md#requirements-and-success-criteria) is the
only scenario definition. Each task maps to its matching FR and SC number.
For each of 32 rows, check **M, V and T independently** against that row.
There are **96 required task–scenario results**. A pass in one domain cannot
substitute for a missing, skipped, failed or stale result elsewhere.

Use fictional projects and controlled inputs first. Record expected and
observed outcomes, source and artifact revisions, environment, tool versions,
reproduction steps and review evidence. After a relevant change, rerun affected
checks. Link the evidence from the original task at acceptance. Keep fixture,
installed, interactive and authorized live results distinct. Simulations
cannot establish live integration support. No live operator data, credentials,
real publications or purchases belong in test fixtures.

For each story exercise the normal path plus refusal, interruption and recovery
where applicable. Include the following cross-cutting checks in the existing tasks.

- US1 · Start from one chat request per domain. Verify zero writes on decline,
  no duplicate assignments on return and no forced software workflow.
- US2 · Return one defective deliverable, verify the corrected version, and
  check that shared staff expose zero unauthorized project details.
- US3 · Replay the same trigger, alter one source and withdraw a grant.
  Expect one occurrence, only affected work stale and no unauthorized effects.
- US4 · Compare Office, CLI and chat against the same recorded events.
  Check identity, workload, decisions and active scope after switching views.
  Exercise small screens, keyboard navigation and reduced motion.

Before acceptance require independent review of material work and all relevant
checks for the exact revision. Record operator effort, time to first useful
proposal and time to the reviewed result separately from waiting for approval.

### Optional Desktop delivery

After T031 and 006/T050, test the Office request through the CLI against
the installed transport protocol. Keep outbound work outside the project lock.
Bind the claim to the exact task, employee and client. Never retry a send.
Verify display on a refreshed offline page. Keep live evidence separate.

## Interactive Office

ADR-092 supersedes the offline-only constraint for an opt-in foreground
session. Separate the local HTTP boundary, web UI and workspace transactions.
Use fixed JSON operations, same-origin authenticated POST and packaged
assets. Poll projections without exporting answers. Process provider jobs
off the browser request path. Use the existing journals and approved client
boundaries. Test CLI, temporary listeners, browser and coordinator protocol
independently, then check the same candidate together. No public hosting.

## Unified pixel Office

Use ADR-093, the existing room painter, authenticated session, private draft transactions and validated chat roster. Verify CLI resolution, no migration, browser selection and provider boundaries.

Use shared surface, control and feedback colors for both Office themes. Check narrow screens, dialogs, replies, reload and independent lighting in Chromium.

## Shared journal integrity

T043 applies [ADR-107](../../docs/project/adr.md#adr-107--preserve-ambiguous-or-concurrently-changed-local-journals)
to the existing workspace transaction in bootstrap/universal.py. Test first
with two disposable workspaces and a registered software fixture. Exercise
duplicate entries at several depths, non-finite numbers, invalid Unicode,
over-limit and valid large files, same-size edits, disappearance and replacement
during save. Verify byte preservation, cleanup, normal retries and normal
concurrent use. Reuse the manifest decoder's JSON validation under the store's
own size limit. Exercise decimal round trips including underflow. Include the
integrity cases in the mandatory fifth journey. Preserve ordinary approvals
and the current lock protocol.
