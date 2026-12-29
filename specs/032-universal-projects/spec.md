# Universal projects and shared teams

[Plan](plan.md) · [Tasks](tasks.md) · [Project index](../../docs/project/index.md)

**Scope** · Local implementation and synthetic checks under
[ADR-090](../../docs/project/adr.md#adr-090--universal-projects-and-scoped-local-operations).
See the [local guide](../../docs/universal-projects.md) and [verification record](evidence/local.md).

## User scenarios and testing

An owner describes a goal in chat. The coordinator proposes the smallest useful
team, the materials each person needs, the first deliverable and how to check it.
A specialist can contribute to several projects while each project keeps its
own private information. An owner may run a single job without setting up a company.

### US1 · P0 · Start any kind of work from chat

Given a new or existing folder, propose a brief, a team and a first result.
The owner can correct the proposal or decline without creating anything.
On return, show the existing work and the next decision.

### US2 · P1 · Deliver work with qualified specialists

Given a brief, match available people and their capabilities to the work.
The reviewer can return a specific defect. The owner receives the revised
result with evidence and can reuse an approved professional method elsewhere.

### US3 · P2 · Run continuing operations

Given recurring work or a new event, coordinate departments against current
information. The owner can see what changed, pause a process and decide on
external actions separately from approving a draft.

### US4 · P3 · Manage the organization in Office 3.0

Given several active teams, move between offices, inspect the work, contact
the right employee and resolve outstanding decisions without losing scope.

### Three required scenarios

- **M · Marketplace** — Manage a store and one backpack listing. Start with
  two product records, photographs, a brand guide and a supplied marketplace
  checklist. Deliver copy, attributes and three images for one product.
  Change its capacity from 20 to 25 litres. Keep the second product intact.
- **V · Video production** — Produce a 30-second vertical video from supplied
  footage, a brief, licensed music and brand assets. Deliver a preview, captions
  and a title animation. Shift a cut by two seconds without changing total
  duration. Retain the option to commission a recurring series.
- **T · Travel agency** — Run ongoing sales, marketing and website work for a
  tour operator. Use two fictional customers, dated supplier offers and brand
  assets. Prepare a quote, social post and website update. Change one tour
  price. Protect customer details and preserve unrelated tours.

### Edge cases

An unknown profession, missing tool, ambiguous identity or conflicting source
must produce an actionable explanation. A mention of software cannot turn a
whole business into a software project. A role held in two clients counts as
one employee. A changed input, expired permission or interrupted external action
must prevent silent acceptance, replay or escalation.

## Requirements and success criteria

Each row defines one requirement and one measurable criterion. **All three
cells of every row are mandatory**, including for a normally one-off project
tested in a recurring series. Each cell states the expected observation.
The [verification plan](plan.md#verification) defines evidence and failure rules.

### US1 · P0 · Universal core

| Requirement and criterion | Owner outcome | M · Marketplace | V · Video production | T · Travel agency |
|---|---|---|---|---|
| FR-032-001 / SC-032-001 | Identify the domain and mixed goals from a description. | Recognize a listing, suggest no developers. | Recognize editing despite the animation tool name. | Keep sales and marketing when the site is mentioned. |
| FR-032-002 / SC-032-002 | Distinguish finite work, ongoing operations and recurrence. | Finish a listing while the store stays active. | Close one film and keep the weekly series optional. | Complete a campaign without closing the agency. |
| FR-032-003 / SC-032-003 | Organize work under an optional organization, projects and subprojects. | Separate two products under one store. | Separate two episodes under one series. | Keep sales, marketing and the web project distinct. |
| FR-032-004 / SC-032-004 | Draft an editable brief with audience, outcome, sources and constraints. | Request missing product facts. | Capture format, duration and audience. | Capture destination, channel and offer validity. |
| FR-032-005 / SC-032-005 | Propose a team sized to the goal and explain assignments. | Include product analysis, design and editorial review. | Cover editing, sound, design and animation. | Put developers only on the site and assign a travel specialist to offers. |
| FR-032-006 / SC-032-006 | Draft a missing profession with duties, limits and review criteria. | Propose a product stylist. | Propose a colourist. | Propose a destination specialist. |
| FR-032-007 / SC-032-007 | Reuse a verified employee with a distinct assignment for each project. | Reuse the store designer for both products. | Reuse that designer without store access. | Keep one designer identity across campaign and site. |
| FR-032-008 / SC-032-008 | Group versioned results with sources, authors and review state. | Link copy, attributes and three images to one listing. | Link preview, captions and animation to one cut. | Link quote, post and site draft to one offer. |
| FR-032-009 / SC-032-009 | Check non-code work in a plain folder and return failures for correction. | Reject a missing required field. | Reject a missing caption file. | Reject a quote based on an expired offer. |
| FR-032-010 / SC-032-010 | Start, revise and resume through one chat flow. | Resume the same listing after a restart. | Resume the latest cut without duplicating staff. | Return to the correct department and pending decision. |

### US2 · P1 · Professional teams

| Requirement and criterion | Owner outcome | M · Marketplace | V · Video production | T · Travel agency |
|---|---|---|---|---|
| FR-032-011 / SC-032-011 | Choose and customize reusable industry teams. | Preview a store team and remove one optional role. | Select a production team for a single film. | Combine sales and marketing teams without duplicate leads. |
| FR-032-012 / SC-032-012 | Select versioned professional Skills with provenance. | Show the product research procedure. | Show the sound mixing procedure. | Show the supplier verification procedure. |
| FR-032-013 / SC-032-013 | Match tools to work and confirm availability before promising output. | Flag an unavailable image editor. | Flag a missing animation renderer. | Flag a disconnected sales system. |
| FR-032-014 / SC-032-014 | Handle documents, tables, images, video and audio as reviewable files. | Preview a product sheet and three images. | Match video, soundtrack and captions by version. | Open an itinerary document and its price table. |
| FR-032-015 / SC-032-015 | Check domain rules and route specific defects back to their author. | Catch conflicting capacity on the cover. | Identify an out-of-sync caption by time. | Flag mismatched quote and post prices. |
| FR-032-016 / SC-032-016 | Allocate shared employees using workload across projects. | Count a designer's active listing once. | Defer an overlapping title request at capacity. | Offer a free colleague without revealing another client's tasks. |
| FR-032-017 / SC-032-017 | Separate professional knowledge from project memory. | Keep supplier costs private. | Keep unreleased footage private. | Keep customer details out of marketing. |
| FR-032-018 / SC-032-018 | Evaluate and withdraw professional improvements through Evolution. | Compare listing checks on held-out examples. | Evaluate timing guidance on a second cut. | Withdraw a stale offer-checking procedure and verify it is no longer selected. |

### US3 · P2 · Continuing operations

| Requirement and criterion | Owner outcome | M · Marketplace | V · Video production | T · Travel agency |
|---|---|---|---|---|
| FR-032-019 / SC-032-019 | Schedule recurring work with pause, resume and missed-run handling. | Produce one weekly catalogue review. | Pause a weekly episode and resume once. | Report a missed daily availability check. |
| FR-032-020 / SC-032-020 | Start eligible work from an event once. | Deduplicate a product update. | Deduplicate a new cut notification. | Deduplicate a new enquiry. |
| FR-032-021 / SC-032-021 | Delegate to department leads within their scope. | Send a photo issue to the catalogue lead. | Route a sound problem to the audio lead. | Reject sales approval by the marketing lead. |
| FR-032-022 / SC-032-022 | Identify authoritative shared sources and resolve conflicts explicitly. | Prefer the approved product sheet to old copy. | Keep one approved timeline for all tracks. | Stop on conflicting current supplier prices. |
| FR-032-023 / SC-032-023 | Reopen only affected results when their source changes. | Flag old capacity in copy and graphics, preserve the other listing. | Recheck dependent cues and titles, preserve unrelated shots. | Invalidate the affected quote, post and page only. |
| FR-032-024 / SC-032-024 | Report progress against goals from traceable observations. | Reconcile accepted listings with the catalogue. | Reconcile turnaround with submission and approval times. | Reconcile conversion with distinct recorded enquiries and bookings. |
| FR-032-025 / SC-032-025 | Require a scoped owner decision before consequential actions. | Listing review cannot authorize a price change. | Film approval cannot authorize upload. | A quote cannot authorize booking or payment. |
| FR-032-026 / SC-032-026 | Connect optional services with explicit capabilities and safe recovery. | Reconcile an uncertain listing submission. | Detect an interrupted media transfer. | Stop after an unconfirmed channel send without resending. |

### US4 · P3 · Office 3.0

| Requirement and criterion | Owner outcome | M · Marketplace | V · Video production | T · Travel agency |
|---|---|---|---|---|
| FR-032-027 / SC-032-027 | Display multiple offices and departments. | Open the store catalogue desk. | Open the production studio. | Switch between sales and promotion. |
| FR-032-028 / SC-032-028 | Show each employee's profession and actual work state. | Distinguish designer from analyst. | Distinguish editor from sound designer. | Show the tour specialist waiting for a supplier. |
| FR-032-029 / SC-032-029 | Navigate across projects and teams without losing the selection. | Return to the selected product. | Return to the selected episode and cut. | Return to the selected campaign and channel. |
| FR-032-030 / SC-032-030 | Inspect deliverables and review history inside Office. | Compare two cover versions. | Inspect a comment at its timecode. | See the offer revision behind a quote. |
| FR-032-031 / SC-032-031 | Manage tasks and contact the right employee from Office. | Request an image correction from its designer. | Pause the selected edit and open its editor's chat. | Address the intended agent despite identical display names. |
| FR-032-032 / SC-032-032 | Give the owner a single dashboard of work, risks and decisions. | Count the pending listing decision once. | Show delayed render and responsible role. | Show stale offers across departments without exposing customer data. |

## Key entities and assumptions

A workspace may represent an individual or an organization. Departments
organize people. Projects and subprojects organize work. An assignment connects
one employee to scoped work. A deliverable groups reviewable versions and their
sources. A process creates separate occurrences. An owner decision concerns
a specific action, audience and version.

No owner must configure departments, a code repository or a software methodology
to start a non-code job. Existing software projects retain their chosen workflow
and canonical records. The three scenarios are acceptance examples, not a closed
list of supported professions. Other domains must allow an editable proposal.

### Optional Desktop delivery from Office

- **FR-032-033 / SC-032-033** Under ADR-091 let the owner request one draft
  from an existing OpenBot agent for an active assignment. Preview the exact
  recipient and title. Require a durable claim before sending and bounded
  read-only receipt polling. Check three local scenarios, interruption and
  rejection, then record the separately authorized live scope.

## Interactive Office · ADR-092

Use a single owner session for one registered universal workspace. Preserve
existing snapshot commands. Exercise store, studio and agency with synthetic
inputs. No live model calls or change to installed profiles.

- FR-032-034 / SC-032-034 Start and stop a private local Office. Deny foreign origins, missing capability, malformed requests and access after expiry.
- FR-032-035 / SC-032-035 Show current assignments, decisions and risks. Create, start and pause tasks from the same page. Confirm changes against the exact revision.
- FR-032-036 / SC-032-036 Choose an existing OpenBot agent, preview one title, dispatch once, poll its receipt and reveal the answer on demand.
- FR-032-037 / SC-032-037 Run the same journey through an isolated Codex CLI profile. Support an existing bound Codex chat with an active trusted coordinator. Block stale identity and repeated sends.
- FR-032-038 / SC-032-038 Verify automatic updates, failure recovery, mobile layout, accessibility, compatibility and packaged startup with both providers.

## Unified pixel Office

- FR-032-039 / SC-032-039 Accept the current directory, a positional directory or --root. Resolve existing registrations and guide unregistered folders safely.
- FR-032-040 / SC-032-040 Show animated pixel staff with accessible task selection and live updates across project types.
- FR-032-041 / SC-032-041 Reuse software staff, expose recorded progress and support approved draft actions without changing code delivery state.
- FR-032-042 / SC-032-042 Default interactive Office to dark, allow keyboard switching to light and preserve the tab selection on reload independently of room lighting.

## Preserve shared journal history

- FR-032-038 / SC-032-038a. Reject ambiguous, unreadable or non-finite local
  history before projection or change in either private Office store. A
  conflicting edit observed during a transaction must stop replacement and
  preserve all projects. Reject numbers that cannot round-trip at the same
  value. Never include the contents in errors. Retain the
  existing store size limit and round-trip valid multilingual history.
