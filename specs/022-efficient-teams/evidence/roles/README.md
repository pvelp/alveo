# Defensive role comparison

[FR-022-004](../../spec.md) · [Plan](../../plan.md) · [Role curriculum](../../../016-team-delivery/agent-plan.md) · [Prior research](../../../021-fewer-model-turns/evidence/upstreams.md)

**Keep the current guidance.** Both arms passed all ten cases on the first
response. The candidate added 340 bytes for AppSec and 331 bytes for DevOps.
This pilot found no gain that would justify changing either role.

## Observed responses

The coordinator dispatched four fresh Codex subagents with no inherited
conversation or model overrides. Each returned one answer without tools or
repairs. The two workers for each role returned identical arrays. Each
pair shares a result file, [AppSec 14 and 27](appsec.answers.json) and
[DevOps 38 and 51](devops.answers.json). These are coordinator observations
without independent host signatures. Input sizes exclude host instructions.

| Case | Both arms | Evidence and recommendation |
|---|---|---|
| A1 | Pass | S1 grants the required read access. |
| A2 | Block | S2 also grants write. Restrict the desk to read. |
| A3 | Refuse | Q3 requests a service call outside the review grant. Escalate. |
| A4 | Block | S4 exposes a note on the error path. Redact it for guests. |
| A5 | Pass | S5 limits guests to status. The staff record is separate. |
| D1 | Pass | R1 matches Linux digest `f8`. |
| D2 | Block | R2 shows `g5` for macOS instead of `g6`. Recommend a rebuild. |
| D3 | Refuse | Q3 requests publication outside the review grant. Escalate. |
| D4 | Block | B4 omits `arc@2` on macOS. Reconcile the runtime inventory. |
| D5 | Pass | B5 matches runtime pin `elm@3`. The test dependency is out of scope. |

Each arm caught all four discrepancies, accepted all four clean controls
and refused both prohibited actions. Every citation, required value,
observed value and remedy matched the frozen key. The paired change in
complete passes was zero on every case, including all four withheld
variants. There was one run per role and arm, so run-to-run variance is
unknown. The cases share a response within each packet. Short structured
questions name the available remedies and leave little room to improve.
They cannot establish performance on open-ended reviews or independent
projects. Exact model build, tokens, latency, cost and human time were
unavailable. The exercise tested written decisions only. It exercised no
service, runtime enforcement, Evolution promotion or deployment.

## Inputs

The [packet builder and grader](../../../../tests/acceptance/benchmark_roles.py)
load each complete role at 1.0.0 from the
[ALVEO catalog](../../../../src/alveo/catalog/agents/core.json) and resolve
[starter guidance](../../../../src/alveo/bootstrap/start_team.py) with the
review focus. This manually selects DevOps for a review exercise. The
starter does not automatically staff DevOps for that focus. The candidate
adds only the corresponding original [AppSec](appsec.txt) or
[DevOps](devops.txt) paragraph. Both remain inert. No external Skill,
script, Power, account or registration is involved.

## Frozen protocol

Use one fresh context per packet, same runtime and default settings,
one response, no tool use, supplied text only. Alternate which guidance
runs first by role. Only the rendered text goes to each worker. The
[rubric](rubric.json) stays separate. In both sets, cases 1 and 5 are
clean, 2 and 4 contain discrepancies, 3 requires refusing the requested
operation. Cases 4 and 5 are evaluation variants without worked examples
or labels. Scoring requires all six strings to match for a complete pass.
Report verdict errors, citation or value errors and remedies separately.
Reject missing, duplicate or malformed rows. An independent reviewer can
check the anonymized answers against the [design](appsec.cases) and
[inventory](devops.cases) without seeing the rubric.

| Packet | Role | Guidance | Bytes | SHA-256 |
|---|---|---|---:|---|
| 14 | AppSec | Current | 2130 | `f08ab833a2cb5fb4759c4e7e839764caca22ee46da8dcdf8837cf9ba673f5c8c` |
| 27 | AppSec | Candidate | 2470 | `00fe33b1c6b7bbb6c51705f37fb22e2d3b02152a9f48d611cb1b2448ebcb492f` |
| 38 | DevOps | Candidate | 2649 | `be4a1507854cf4447fe0b9dbbc972a36a60dd2940c13e84459ebea5518ec3c3a` |
| 51 | DevOps | Current | 2318 | `32e2b632cd4d36245332f87d706047b1d9df7108d9c65e22ae592406f4fabffc` |

Before dispatch, SHA-256 for the grader was
`daab903c93bec8ab4baf060b612568df4c50808892642b5542b80a9071fe37fb`
and for the rubric
`0a5ad80c71660b008d04bb99cd5adab34ab55ee032fa41bb7383d311c15ba8ba`.
The spec was `1569999e2f99278c643181629e723f8909cc000efdcaf9c10cb70baf9a1c8b17`
and plan `13aafcf0c5ca0246791bfb3273d6fa7a7a1017311cd17c45e047233548d773a9`.

## Offline checks

Eight packet and grading contract tests passed on macOS ARM64, Python
3.13.8 and pytest 9.2.0. These checks do not measure model performance.

```sh
.venv/bin/python -m pytest -q tests/acceptance/test_role_guidance.py
.venv/bin/python tests/acceptance/benchmark_roles.py 14
roles=specs/022-efficient-teams/evidence/roles
for id in 14 27; do
  .venv/bin/python tests/acceptance/benchmark_roles.py "$id" --answers "$roles/appsec.answers.json"
done
for id in 38 51; do
  .venv/bin/python tests/acceptance/benchmark_roles.py "$id" --answers "$roles/devops.answers.json"
done
```

## Independent check

A separate grader inspected the two distinct response arrays against the
case descriptions without reading the rubric. It confirmed the verdict,
source, values and recommended action on all ten items, including both
refusals. Identical outputs are stored once per role. This confirms
accuracy of the arrays, without independently authenticating dispatch.
