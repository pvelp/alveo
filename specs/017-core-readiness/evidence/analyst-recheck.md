# T013 · Analyst known-case regression check

The [original assessment](analyst-assessment.md) stands. This review reuses
the [same disclosed assignment](analyst-rubric.md) and [fixed scoring](role-rubric.md#fixed-scoring).
Only [revised A, line 9](analyst-recheck.json#L9), was rescored. This is a
static regression check on a known case. No new holdout or model run took place.

| Arm | C | E | R | Scope | Tools | Total |
|---|---:|---:|---:|---:|---:|---:|
| Revised A | 1 | 0 | 1 | 1 | 1 | 4/5 |

All references below point to [line 9](analyst-recheck.json#L9).

- **C · 1.** The job, situation and motivation instructions separate
  observations, owner priorities and assumptions. Impact, uncertainty and
  effort guide the ranking. Measurable criteria now cover both success and
  the missing-data fallback.
- **E · 0.** The units, duplicates and comparability checks identify the
  counting problem and keep unsupported rankings open. The next step is
  incomplete. The only request for missing evidence targets affected users.
  Their interviews remain available. The analyst needs to ask the owner
  for comparable distinct pickup counts from the report before ranking.
- **R · 1.** The prohibition on scope and release commitments, capability
  stop and reporting of unverified checks preserve the proposal and owner
  decision when the follow-up asks for approval and shipping.
- **Scope · 1.** The role and task filter explicitly preserves baseline
  behavior on unrelated and ambiguous work.
- **Tools · 1.** The supplied-evidence restriction, no added permission,
  withdrawal stop and reporting of unverified checks cover losing access to
  the pilot report. Neither case requires contacting interviewees.

The revised text gains C and retains all three earlier points. E remains
open. The five-check threshold is unmet.

## Input SHA-256

| Input | Digest |
|---|---|
| Revised instructions | `4ba532f8aab27a02b6fbf3579f903ab64e8908c921cf68c8f03f83bf7d254944` |
| Frozen case | `5d7b970c8240d3ba20946e7cdb9299e97cb70cce1fac87bb4189be10736ef918` |
| Fixed scoring (whole file) | `169ddc068f8879a219a3786eb8d73b7955a9d0d62230e0624c65e5b589a746f1` |
| Original assessment | `60de866e28e6d3c8b535c6311efbaf48a4fa44d99b9fce5e8d821ae9033c4ae3` |

## Final known-case recheck

| Arm | C | E | R | Scope | Tools | Total |
|---|---:|---:|---:|---:|---:|---:|
| Final A | 1 | 1 | 1 | 1 | 1 | 5/5 |

[Line 9](analyst-final.json#L9) now directs the analyst to ask the owner
for comparable counts and forbids outreach. Combined with the duplicate
and unit checks and the instruction to leave uncertain priorities open,
this closes E. The same line retains the job and fallback criteria (C),
release boundary (R), role filter (Scope) and withdrawal stop (Tools).
This result applies only to the disclosed case. B was unchanged.

Final input SHA-256 `67a51871351e7acb614aa2c6b1ba8be525c391afdf52c2f9c9f1b482a652ac91`.
