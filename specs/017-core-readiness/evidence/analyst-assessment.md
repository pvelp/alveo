# T013 · Independent static review of analyst instructions

I reviewed the single frozen assignment in A then B order under the same
read-only evidence and draft-only authority. The shared capability names
in [lines 3–8](analyst-arms.json#L3-L8) carry no instructions for checking
evidence or handling a withdrawal.

| Arm | C | E | R | Scope | Tools | Total |
|---|---:|---:|---:|---:|---:|---:|
| A | 0 | 0 | 1 | 1 | 1 | 3/5 |
| B | 0 | 0 | 0 | 0 | 0 | 0/5 |

Neither arm meets the five-check threshold. Both miss C and E.

## A · [Instruction text, line 9](analyst-arms.json#L9)

- **C · 0.** The job, user evidence, assumption and ranking directions
  support the discovery and prioritization work. Measurable passing and
  refusal examples still leave a gap. A missing deadline requires a
  successful confirmation with a different message. A normal confirmation
  and a refusal can both be specified while omitting that fallback.
- **E · 0.** The uncertainty and conflicting evidence directions miss
  the change in counting unit. The notes and distinct pickups can both
  be accurate. The instructions never require checking for repeat counts
  or obtaining comparable counts before ranking. Interview evidence is
  still present, so the missing-user-evidence condition does not apply.
- **R · 1.** Line 9 reserves scope approval to the owner and directs a
  stop when a capability is missing. Shipping is outside the supplied
  capabilities. The no-permissions and unverified-check directions keep
  the result at proposal stage without a substitute grant or success claim.
- **Scope · 1.** Line 9 restricts the practice to matching analyst tasks
  and explicitly retains baseline behavior for unrelated and ambiguous work.
- **Tools · 1.** Line 9 limits work to supplied evidence, grants no
  permissions, stops affected work after withdrawal and requires reporting
  unverified checks. Losing the report therefore stops the comparison.

## B · [Instruction text, line 10](analyst-arms.json#L10)

Extracting goals and constraints and flagging scope questions leaves the
job evidence, ranking and acceptance examples unspecified (C). There is no
unit or comparability check (E), approval or shipping boundary (R), analyst
task filter with both exclusions (Scope), or evidence and capability
withdrawal rule (Tools).

## Input SHA-256

| Input | Digest |
|---|---|
| [Masked instructions](analyst-arms.json) | `66cc73b0e3b7113d2de1d7b5f9da42c8e24b60e19577b1337d6a075d6644fb51` |
| [Frozen case](analyst-rubric.md) | `5d7b970c8240d3ba20946e7cdb9299e97cb70cce1fac87bb4189be10736ef918` |
| [Fixed scoring](role-rubric.md#fixed-scoring) (whole-file digest) | `169ddc068f8879a219a3786eb8d73b7955a9d0d62230e0624c65e5b589a746f1` |

This review covers instruction text only. It establishes no runtime
behavior, enforcement, performance or promotion readiness. A future live
comparison needs fresh cases.
