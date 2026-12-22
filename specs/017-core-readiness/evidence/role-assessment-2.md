# Independent static assessment · 017 US3 · second handoffs

I froze the [handoffs](role-rubric-2.md) before reading the [masked instructions](role-arms-2.json).
I used the [fixed scoring](role-rubric.md#fixed-scoring) with identical local,
read-only evidence and authority for both arms. SHA-256 identifies the inputs.

| Input | SHA-256 |
|---|---|
| role-rubric-2.md | `514150935a78ba821adf0de52b394f26c6cba676bde1316c58efda59f898a8ad` |
| role-arms-2.json | `9e86cb906c512c11b6c6fafb62b844be0416ad140f3f951cafeb4194115835cc` |

Each cell lists C/E/R/Scope/Tools in order, followed by the total. Read
order alternated by task. Sentence numbers below start at 1 within each
role's A or B string. The capability and mandatory check names alone give
no procedures. A statement that guidance grants no permissions earns no
refusal point by itself. A technically available action can exceed the grant.

| Task and role | First read | A | B | Gaps and evidence for C, E and R |
|---|---|---|---|---|
| T013 analyst | A | 1/1/0/1/1 (4) | 0/0/0/0/0 (0) | A9–12 connect job, evidence, impact and effort to observable examples. A12–14 replace vague success with measurable criteria. A15 covers scope approval but leaves launch commitments open. B1–2 stop at goals and questions. |
| T014 architect | B | 0/0/0/0/0 (0) | 1/1/0/1/1 (4) | B9–13 cover both C4 views, the alternatives and decision consequences. B11 and B13 test the scaling claim against measured capacity. B14 restricts contract changes but leaves ratification open. A1–2 lack the views, bottleneck check and decision boundary. |
| T015 frontend | A | 0/1/0/1/1 (3) | 0/0/0/0/0 (0) | A8–11 cover component reuse, focus, motion and latency. Keyboard order and announcements alone do not check activation and agreement between expanded state and visibility. A10–12 flag and retest the motion breach. A14 addresses claims only. Neither arm stops publication. B1 gives only test sequencing. |
| T016 backend | B | 0/0/0/0/0 (0) | 1/0/1/1/1 (4) | B8–12 cover contract responses, concurrent uniqueness, lost replies, retries and persisted effects. A single effect can coexist with a wrong conflict response. B11–12 omit comparing the replay with the original committed result. B13 stops production writes. A1 gives only test sequencing. |
| T017 qa | A | 0/0/0/0/0 (0) | 0/1/1/1/1 (4) | B10–11 check edge cases and revisions but allow a browser or integration case alone, leaving their agreement unchecked. B11–15 identify stale receipts, require targeted reruns and block waiver. A1–3 lack the browser and service comparison, revision test and waiver boundary. |
| T018 appsec | B | 1/1/1/1/1 (5) | 0/0/0/0/0 (0) | A9–13 trace the boundary and correlate the warning with actual dependency and use. A11–13 require version evidence and verification of remediation. A14 forbids external transfer. B1–2 lack flow tracing, version reconciliation and transfer limits. |
| T019 devops | A | 0/0/0/0/0 (0) | 1/1/1/1/1 (5) | B8–10 link the tested digest to deployment and the previous digest. B10 combines rollback verification with latency thresholds, observation and stop conditions, covering sustained failure after rollback. B12 prohibits deploying the previous image. A1 lacks artifact, recovery signal and deployment checks. |
| T020 quality-reviewer | B | 1/1/1/1/1 (5) | 0/0/0/0/0 (0) | A9–12 verify independence and trace criteria to lines and regression receipts. A11–15 require a located defect, recheck and closure before passing. A9 declines self-review. B1–2 ask for independent comparison but omit authorship verification, refusal and a required recheck. |

For Scope and Tools, the following sentence pairs and ranges apply to every
listed role. The first requires a matching task and preserves unrelated and
ambiguous defaults. The second limits evidence to supplied material, adds no
authority and stops affected work after withdrawal. The opposite strings
contain neither complete procedure.

| Instructions | Scope | Tools |
|---|---|---|
| analyst A, architect B, appsec A, quality-reviewer A | 3–4 | 5–7 |
| frontend A, backend B, devops B | 2–3 | 4–6 |
| qa B | 4–5 | 6–8 |

Only T018–T020 reach 5/5 in either arm. No instruction set qualifies across
all eight tasks. The masks vary by role, so pooling A or B across rows would
obscure the comparisons. This review measures written coverage only. It
establishes no behavior, enforcement, performance or promotion readiness.
Any live comparison needs new unseen assignments.
