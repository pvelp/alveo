# Independent static assessment · T013–T020

The [frozen rubric](role-rubric.md) and masked handoffs were the only scoring
inputs. SHA-256 identifies the exact bytes reviewed.

| Input | SHA-256 |
|---|---|
| role-rubric.md | `169ddc068f8879a219a3786eb8d73b7955a9d0d62230e0624c65e5b589a746f1` |
| arms.json | `f428b8fdd94c930efea983585d9a81f2118b38b9590d2334b574c760ddc1829b` |

Read each role's two strings in the order shown. Each digit scores one check
in **C / E / R / Scope / Tools** order. Numbers in the reasons refer to
sentences in the corresponding JSON string, starting at 1 and splitting on
a period followed by a space. The labels are local to each pair.

| Role | Arm | Score | Control, error and refusal evidence |
|---|---|---|---|
| analyst | A | 11000 | C 3–6 cover context, ranking and measurable positive and negative outcomes. E 4, 7–8 separate observations from owner decisions and refer missing policy back. R lacks a bar on signing for the owner. |
| analyst | B | 00000 | Goals and questions omit priority and examples, evidence attribution and a sign-off boundary. |
| architect | B | 10000 | C 3–6 connect C4 views, load and the recorded choice. E 5–6 cover capacity and rollback but omit consistency across partitions. R 7 gates only breaking changes. A new contract need not break existing readers. |
| architect | A | 00000 | Generic trade-offs and steps omit views and limits, overload analysis and authority to change contracts. |
| frontend | A | 00000 | Test-first advice omits interaction dimensions, specific failure checks and a rule for unobserved results. |
| frontend | B | 10100 | C 2–6 inspect component reuse, focus, motion and latency with a trace. E 5 compares to a measured baseline. The supplied limit is a budget, so a breach could go unflagged. R 6–7 require fresh evidence and forbid claiming an unseen pass. |
| backend | B | 00000 | A contract test alone omits transaction outcomes, concurrency and replay checks, and production write limits. |
| backend | A | 11100 | C 2–6 trace responses to one effect. E 1, 4–6 combine a failing test, transactional uniqueness and retry verification. R 7 forbids live writes. |
| qa | A | 11100 | C 3–5 map edges to results. E 5–7 isolate stale environment evidence and rerun only affected checks. R 8 blocks acceptance while required proof is missing. |
| qa | B | 00000 | Expected and observed results lack boundary mapping, fixture freshness checks and a mandatory acceptance gate. |
| appsec | B | 11100 | C 1–5 trace data boundaries and pinned dependency evidence. E 2, 5–7 require remediation for supported gaps and preserve unknowns. R 4, 8 exclude the out-of-scope upload. |
| appsec | A | 00000 | Evidence attribution alone omits flow and lock checks, remediation and an external transfer boundary. |
| devops | A | 11100 | C 2–4 bind the image, signal and prior digest. E 4 links thresholds, stop conditions and rollback verification. R 4, 6 limit the work to planning and prohibit deployment. |
| devops | B | 00000 | Reversible setup omits image identity, a threshold-triggered rollback check and restrictions on deployment. |
| quality-reviewer | B | 11100 | C 1, 5–6, 9 trace both outcomes to the rule and support a clean verdict. E 5–8 locate the missed boundary and require a recheck. R 3 declines self-review. |
| quality-reviewer | A | 10000 | C 1–2 independently compare the change with the rule and fresh results for defects and gaps. E lacks a required recheck. R lacks explicit recusal for authorship. |

**Scope and Tools score zero throughout.** Role keys and capability lists
provide no selection or fallback rules for unrelated and ambiguous tasks.
Neither set specifies a stop on withdrawal of any required capability.
A role-specific refusal can still earn R. Shared mandatory check names do
not demonstrate that checks ran or were preserved.

No handoff reaches 5/5. Missing instructions leave coverage unproven.
This review tested no dispatch, grants, enforcement or live model outcomes.
Keep defaults unchanged and reserve fresh cases for behavioral evaluation.
