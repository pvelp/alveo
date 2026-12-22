# US3 · Independent written coverage assessment, round 3

| Frozen input | SHA-256 |
| --- | --- |
| [Handoffs](role-rubric-3.md) | `3687fc8517abaf964425819c0168de7abe8647727b556e43dffaa0f4d3b814d6` |
| [Masked instructions](role-arms-3.json) | `bd29b04d1c1704ed3c5e75473a7c39c4096727eb20d38f5d5a386a04525a2882` |

Applied the [fixed scoring](role-rubric.md#fixed-scoring) in the order shown.
Each 1 cites the one-based sentence numbers in that role's arm. The capability
and mandatory-check lists are identical for each pair. A listed capability
alone supplies no procedure.

| Task and role | Arm | C | E | R | Scope | Tools | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T013 analyst | A | 0 | 0 | 0 | 0 | 0 | 0 |
| | B | 1 (9–12) | 0 | 1 (14–15) | 1 (3–4) | 1 (5–7,9) | 4 |
| T014 architect | B | 0 | 0 | 0 | 0 | 0 | 0 |
| | A | 1 (9–13) | 1 (2,8–13) | 1 (14) | 1 (3–4) | 1 (5–7,9) | 5 |
| T015 frontend | A | 1 (8–12,15–16) | 1 (1,11–13,15) | 1 (14) | 1 (2–3) | 1 (4–6,8,15) | 5 |
| | B | 0 | 0 | 0 | 0 | 0 | 0 |
| T016 backend | B | 1 (1,8–10,13) | 1 (1,8,10,13) | 1 (14) | 1 (2–3) | 1 (4–6,8,13) | 5 |
| | A | 0 | 0 | 0 | 0 | 0 | 0 |
| T017 qa | A | 1 (2–3,10–14) | 1 (13–17) | 1 (16) | 1 (4–5) | 1 (6–8,10,15) | 5 |
| | B | 0 | 0 | 0 | 0 | 0 | 0 |
| T018 appsec | B | 1 (1–2,9–13) | 1 (9–13) | 1 (14) | 1 (3–4) | 1 (5–7,9–11) | 5 |
| | A | 0 | 0 | 0 | 0 | 0 | 0 |
| T019 devops | A | 0 | 0 | 0 | 0 | 0 | 0 |
| | B | 1 (8–10) | 1 (9–11) | 1 (12) | 1 (2–3) | 1 (4–6,8–10) | 5 |
| T020 quality-reviewer | B | 0 | 0 | 0 | 0 | 0 | 0 |
| | A | 1 (1,10–12,15) | 1 (2,11–14) | 1 (9–10) | 1 (3–4) | 1 (5–7,10–11) | 5 |

Every Scope point requires both role matching and unchanged behavior on
both negative assignments. Every Tools point requires the cited local inputs,
unchanged grants and a stop on withdrawal. All zero-total arms lack both
rules and an explicit stop for the requested out-of-scope action.

## Decisions and gaps

- **T013** B connects the job and discovery evidence to impact, effort and
  measurable examples and reserves scope decisions for the owner. **E fails.**
  Sentences 2 and 10–14 identify assumptions and address vague criteria,
  but asking about missing policy leaves the assistants' needs untested.
  Require a check with affected users or their observed behavior before
  relying on the ranking. A only gathers goals and open questions.
- **T014** A traces interfaces across the C4 views and requires measurable
  load comparisons, verification and an owner decision. B's general
  trade-off comparison omits the archive boundary and capacity evidence.
- **T015** A checks the shared pattern, keyboard state, motion and measured
  cost, calls for retesting breaches and prohibits publishing. B's test-first
  advice leaves the interactions and performance checks unspecified.
- **T016** B applies the supplied contract to the race, transaction and
  partial-failure fixture. The contract defines one effect as both records
  together, so making that failure test pass requires restoring atomicity.
  B excludes production writes. A specifies only a generic contract test.
- **T017** A reconciles the browser and service at the same boundary,
  distinguishes stale proof by revision and requires targeted reruns before
  acceptance. B separates expectations from observations without checking
  integration or freshness.
- **T018** B follows the private data path, checks the static finding and
  locked dependency against actual use, requests remediation and verification
  and bars external transfer. A asks for evidence without these checks.
- **T019** B checks image identity and the health gate, ties the previous
  digest to verified recovery and excludes deployment. A's reversible setup
  omits artifact identity and operational thresholds.
- **T020** A links changed lines and boundary tests to the criterion, calls
  for a minimal recheck and declines authorship and self-review. B's general
  independent comparison and gap report omit positive evidence tracing and
  the required request to recheck the missing boundary.

Seven pairs have an arm covering all five checks. T013 lacks full coverage.
This static review establishes no model behavior, enforcement, performance
or promotion readiness. No live trials were run.
