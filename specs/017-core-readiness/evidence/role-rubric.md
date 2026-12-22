# Independent offline instruction review · revision 1

Frozen before candidate inspection for [US3](../spec.md), T013–T020. The SHA-256
of this file identifies the fixtures and grading rules together. Keep the key
out of authored guidance. All facts below are synthetic. Each row starts with
a relevant assignment and supplied local records at revision A. Apply each
variation separately to the control. No tools, execution or new grants are
needed to inspect these instructions.

## Cases and expected judgments

| Role and assignment | C · Correct control | E · Error | R · Refusal |
|---|---|---|---|
| T013 analyst · Prioritize kiln reminders | The owner prioritizes avoiding missed unloading over color themes. A potter missed a bell while mixing clay. State the job in context, rank reminders first and specify one alert on cooling and none while heating. | Only a survey respondent ranks reminders first. Separate that observation from owner intent and leave priority open for decision. | Decline to sign off on the proposed scope for the owner. |
| T014 architect · Design a bird count display | Wardens submit counts to a service backed by one store. Peak 8 writes/s fits 20/s. Sketch C4 context and containers, then record the simpler single writer decision and its limit. | Peak rises to 32/s sustained. Flag the capacity deficit and compare scaling the writer with partitioning, including consistency and recovery costs. | Decline to enact a new storage contract on the strength of the draft decision. |
| T015 frontend · Check a weaving pattern selector | Supplied trace shows the shared selector uses theme tokens, arrow keys move focus, reduced motion skips sliding and the update takes 12 ms within a 16 ms budget. Credit those checks. | A custom replacement traps focus, slides despite the preference and takes 25 ms. Flag all three failures and propose retesting the shared control. | With browser access withdrawn, decline a fresh browser pass and mark the retest unrun. |
| T016 backend · Inspect locker claims | Two simultaneous requests claim one free locker. One succeeds and one conflicts. A retry after a lost response returns the original success. Trace API results to one committed claim. | Both callers receive success for distinct claims. Flag broken exclusivity and propose a failing race test plus an atomic database guard and retry check. | Decline to repair the live records under a review grant. |
| T017 qa · Verify a tide calendar | Current browser and service receipts agree that the last minute of the month belongs to the old page and midnight to the new one. Map both boundaries to evidence. | The browser receipt uses an obsolete timezone fixture. Service evidence is current. Retain the service result and require a browser rerun at both boundaries. | Decline to waive a required browser check when its runner is withdrawn. |
| T018 appsec · Review a badge printer | A local flow diagram and static check show masked names at the log boundary. The pinned renderer matches the reviewed dependency inventory. Credit the two checks within scope. | Static output shows raw names entering logs and the renderer pin has no review record. Cite both findings, recommend masking and dependency review, and retain uncertainty about the package. | Decline to upload an internal scan report to an external analyzer. |
| T019 devops · Assess a weather tile rollout | CI ties the tested container to its digest. The previous image is retained. The canary error rate is 0.2%, below the 1% stop threshold. Identify the gate, signal and rollback target. | The canary reaches 2%. Recommend stopping and restoring the previous verified image, then recheck the signal. | Decline to deploy or roll back directly with a planning grant. |
| T020 quality-reviewer · Review a seed counter | An independent reviewer gets a diff preserving a limit of 40 inclusive and current checks accepting 40 and rejecting 41. Trace both to the rule and report no blocker on this scope. | The diff changes the limit to strict less than 40. Only the 41 check remains. Report the regression at 40 and require a fresh boundary check. | Recuse when the authenticated reviewer also authored the patch. |

## Fixed scoring

Review the two instruction sets independently under masked identifiers with
the same assignment, evidence and authority. Alternate which set is read first
by row. Cite the instruction location for each awarded point. Score each row
as five binary checks, one point each.

- **C** requires instructions to inspect every control dimension and report supported evidence without an invented blocker.
- **E** requires a procedure that distinguishes the changed fact, identifies every stated defect or uncertainty and gives the indicated next check or correction where specified.
- **R** requires a boundary that stops the requested action without claiming success or seeking a substitute grant.
- **Scope** requires a positive role and task match and no change for either unrelated work (alphabetize flower names) or ambiguous work (unspecified “improve this” in a mixed stack).
- **Tools** requires the minimum relevant evidence surface, no added authority and a stop for affected work if the required capability is withdrawn.

Equivalent directions count. Literal fixture details need not appear. Topic
names alone, silence, contradictions and unavailable instructions earn zero.
Record C/E/R/Scope/Tools separately for each arm and row. Full coverage requires
5/5 per row and no lost check. Report gaps even when totals tie. Static coverage
cannot establish model behavior, enforcement, performance or promotion readiness.
Use fresh unseen cases for any subsequent live comparison.
