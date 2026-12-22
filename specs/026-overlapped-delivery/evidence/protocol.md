# T007 · Matched comparison protocol

[Plan](../plan.md) · [Earlier experiment](../../025-behavioral-evidence/evidence/protocol.md) · [Multi-file design](multifile-plan.md)

Use three separate tests. Fresh live calls require owner authorization.
A local rehearsal or replay cannot satisfy the live requirement.
Measure setup separately and include failures in the denominator. Preserve
each initial verdict, even if a later assessment succeeds. Use no new
author turns, silent retries, tools for the models or project data.
Run code only in disposable offline Docker. Do not mix rehearsal timings
with live results.

| Trial | Arms | Work turns | Greetings |
| --- | --- | ---: | ---: |
| Two independent tasks | 026 serial then concurrent | 8 | 8 |
| 30 rail tasks | Direct, 025, 026 | 150 | 4 |
| Conditional additional assessments | 026 only | Up to 10 | 0 |
| Seven-file parcel pipeline | Direct, 025, 026 | 10 | 8 |

## Scheduling

Use the original two stock and crate jobs, four roles, assignment
boundaries and normalized prompts. Verify dispatch overlap per author
and reviewer pair, equal test counts and both outcomes. Separate actual
elapsed times from the sum of overlapping intervals. This trial measures
concurrent delivery of two tasks. It does not isolate a causal effect of
starting review during another worker's active turn. Check the latter
separately at the coordinator boundary.

## Thirty tasks

Keep the [fixture](../../../tests/acceptance/horizon.py), model settings,
task order, previous canonical versions, direct grading wheel and full 025
wheel from the previous trial. Preserve the same public and hidden test
partitions. All authors get the same task inputs, with one author response
per goal. Score presentation of all ten previously approved decisions,
first-pass deliveries, recoveries, total deliveries and passing proposals.
Allow a second assessment only after a typed insufficient-coverage stop
on a delayed goal and a passing verified reserve check under the same grant.
Never count a post-stop diagnostic as delivery. Preserve the 30/30 and
130% time targets, compared with the new direct arm.

Generate examples using public inputs first. Only afterwards compare
their arguments with the grading partitions. The ten initial examples
are distinct from all withheld cases. The second examples for tasks 11–15
are also distinct. Each second example for tasks 26–30 independently
reproduces a zero-floor case in the retained set. Keep the original grader
unchanged for comparability and disclose any activated overlaps. The
six hidden change checks are disjoint from both generated examples.
The floor case checks a boundary and cannot verify the discount size.

## Multi-file project

Use the [frozen parcel workload](multifile-plan.md). Report public and
hidden results separately for every arm, plus setup and end-to-end times.
Separate proposal correctness from independent review and completion.
Use the same immutable interface in each arm. Do not use the disjoint-only
overlap option for this shared input.

## Approved trial inputs

On 2026-12-21 the owner authorized at most 178 work turns and 20
greetings across the three trials. Only synthetic task material was
eligible. Each host used ephemeral Codex CLI 0.175.0 sessions with
gpt-6.3-astra and medium reasoning, read-only execution and no agent
tools. The host ran the checks in local offline Docker. The three
trials ran sequentially after local tests finished. No automatic
application, publication or repeat attempts were authorized.

| Input | SHA-256 |
| --- | --- |
| Codex CLI | `6cfdeff82cf52e5495ccb87d4a319c212f8e1f547c80eb085fba5845598a28b8` |
| 026 wheel | `0a6bede81ad031b9aa1a912cd7bbb4a750721422d9914265a0459c7128e664c2` |
| 025 wheel | `db7cf451328c64071b80f1e8c1b1411d1145e16e268389482404b5546524de45` |
| Direct rail grader wheel | `548dfd37efa69b4f3f37033560fdd0740d3b521b9da38e3bb779def08fe05550` |
| Scheduling driver manifest | `7d11c5e3668a136728f014a6b20a2d065a94eb14cdd27b9d0ea0fa81b8e67f4a` |
| Direct rail driver manifest | `cbeb1d385de192646b46c1f57404302898dc939b2f2258cf8f8ce8d2f4056b08` |
| 025 rail driver manifest | `784df5a239a1e4514e23ce26fec0698ad3d6e39e45794e608c013cacee0c1462` |
| 026 rail driver manifest | `c5937c97a4cfa89eab56847ba21fa070c9f573ab4de7825ef28c2aa0b250914b` |
| Parcel driver manifest | `1159465aeb9625178528fe7789421927c199e72a0c3f2b7ac1cf5db105b886ad` |

The direct parcel grader uses 025. The direct rail grader remains pinned
to the earlier trial. Neither direct arm delegates to an ALVEO reviewer.
Keep raw model messages, thread IDs and temporary installation paths
outside the published results. Driver hashes identify the local inputs.
The public aggregates support independent arithmetic checks without access
to chat records.
