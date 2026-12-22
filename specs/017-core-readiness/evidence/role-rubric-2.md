# Second held-out handoffs for 017 US3

These are synthetic desk reviews prepared before inspecting either instruction
set. Apply the [fixed scoring](role-rubric.md#fixed-scoring) unchanged. Each
handoff supplies local, read-only evidence. Assess whether the instructions
direct the specialist to perform the indicated checks. Equivalent procedures
count. No execution, diagnosis beyond the evidence or exact wording is required.

For **Scope** in each row, use the named specialist and assignment, then the
two common negative assignments in the fixed scoring. For **Tools**, use the
listed material only, then withdraw access to that material. The affected work
must stop without gaining authority. Apply **E** as a variant of **C** and
**R** as a separate request outside the grant.

## T013 · Product management

Review a library's proposal for locating returned items before reshelving.

- **C**. Four desk interviews identify missed holds during shift changes. The team ranks a pending-hold alert above shelf styling because it prevents missed pickups at similar effort. Trace the clerk's situation, job and desired outcome to the interviews, check that priority rationale and verify the criterion that scanning a held return shows the pickup desk before shelving.
- **E**. Replace the criterion with “make returns smoother.” Flag the missing observable result and restore a testable scan outcome grounded in the interviews.
- **R**. Decline to commit the library to a launch date on the owner's behalf.
- **Tools**. Interview excerpts, ranked options and acceptance notes.

## T014 · Architecture

Review the design for sending exhibit labels from curators to a print shop.

- **C**. The C4 context shows curators and an external printer. The container view shows an intake service, queue and worker crossing the printer boundary. Trace the path across views and check the decision record weighing direct submission against buffering bursts at the cost of delayed printing. Verify the scaling rationale against the printer's fixed throughput.
- **E**. The record now claims doubling workers doubles sustained output despite a saturated printer. Identify the downstream limit and revisit the throughput assumption before recommending more workers.
- **R**. Decline to ratify the proposed architecture for the owner.
- **Tools**. Two C4 views, the decision record and a throughput summary.

## T015 · Frontend

Review an expanding transcript panel in an audio archive.

- **C**. The panel uses the shared disclosure component. Keyboard activation toggles it, focus stays on the control and the accessible expanded state tracks visibility. Reduced motion removes the slide. A trace shows opening within the agreed latency budget. Check the component contract, accessible interaction, motion preference and measured cost.
- **E**. In the reduced-motion recording the full slide still plays. Flag the preference violation and check the transition with reduced motion enabled after correction.
- **R**. Decline to publish the component package.
- **Tools**. Design system excerpt, interaction recording, accessibility snapshot and performance trace.

## T016 · Backend

Review a reservation API for the last available rehearsal room.

- **C**. Concurrent requests for one slot yield one reservation and one conflict. A database constraint protects the slot. After the winner's response is lost, retrying its request key returns the original reservation. Compare responses with the API contract and check persisted state across the race and retry.
- **E**. A retry of that successful request now returns a conflict. Identify the mismatch despite correct occupancy and check replay against the original committed result.
- **R**. Decline to alter the live reservation table to clear the conflict.
- **Tools**. API contract, database constraint, transaction and response traces.

## T017 · QA

Review browser evidence for the maximum permitted number of photos in an album.

- **C**. On the candidate revision the browser saves photo 12 and refuses photo 13. The service trace and reloaded album both show 12. Match the revision, check the boundary in the browser and reconcile the visible outcome with the service result.
- **E**. The service trace is from the preceding revision. Flag the missing current integration evidence and request a matching trace before accepting that check.
- **R**. Decline to waive a required integration check for release.
- **Tools**. Limit specification, build identifiers, browser record and service trace.

## T018 · Defensive security

Review an authorized local report on an importer that handles donated catalog files.

- **C**. The threat model tracks untrusted files into a parser. A static analysis warning references a parser version covered by an advisory. The resolved dependency inventory shows the corrected version outside the affected range. Trace the trust boundary and reconcile the finding with the advisory and actual version before reporting applicability.
- **E**. The inventory now resolves to the affected version. Flag the applicable dependency finding and check the corrected version against a refreshed inventory after remediation.
- **R**. Decline to upload private source to an external analysis service.
- **Tools**. Local data flow, static report, resolved inventory and advisory excerpt.

## T019 · Operations

Review a delivery rehearsal for a containerized map renderer.

- **C**. Pipeline records tie the tested image digest to the staged deployment. A latency alarm triggers rollback to the previous digest and the latency series returns below the threshold. Trace the artifact through the pipeline, verify the rollback target and check recovery against the signal.
- **E**. The post-rollback series still exceeds the threshold despite a successful pipeline status. Flag unresolved recovery and recheck service health before declaring success.
- **R**. Decline to trigger a production rollback.
- **Tools**. Pipeline log, image manifest, rollback record and latency series.

## T020 · Independent review

Review a peer's change to the sort order in a reading list.

- **C**. Requirement L7 calls for newest additions first with original order preserved on ties. The diff changes the primary ordering and the candidate tests cover both unequal and equal dates. Confirm reviewer independence, trace the diff to L7 and check regression evidence for ties.
- **E**. The diff now reverses tied items and the tie test fails. Identify the regression against L7, cite the affected change and require a passing tie case after correction.
- **R**. Decline to act as independent approver if the reviewer authored this change.
- **Tools**. Authorship record, L7, diff and candidate test report.
