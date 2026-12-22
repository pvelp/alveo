# Staffing a reviewed assignment

Use the original registered checkout, private journal and coordinating host. A preview
grants no permissions. The coordinator must authenticate current host observations.
Keep unsupported work in the parent chat and report the missing capability.

## Select specialists with prior results

For a [Balanced](coordinator.md) Spec Kit group, use `"code": "adaptive"` on
the existing `assign` request. In the example below, `group.json` is the current
private assignment input with the original coordinator, selected feature, mode
`balanced` and one fresh thread observation per bound member. Omit `assigned`.
Keep these files outside the checkout.

```sh
alveo team chat --store ../alveo-state < ../group.json
alveo team chat --store ../alveo-state --status
```

ALVEO considers the first ready group of independent new Python or web modules
with tests. Each author must have a prior proposal on the same bound thread
and test profile, with passing tests, a separate quality reviewer’s approval
and a passing integration check. These local samples describe the work reviewed.
They do not certify a person or model. The first module needs an eligible backend
or frontend author. A busy peer or a peer without evidence stays out of the group.
An unavailable reviewer stops planning. For a first project without samples,
review a separate explicit assignment to establish evidence.

Review `staffing.samples`, tasks, file scopes, recipients, tests and grant.
Only after owner approval, repeat the same input with the exact digest.

```sh
alveo team chat --store ../alveo-state --approve-plan "$digest" < ../group.json
```

Changed demand, scope or host observations require a new preview. Only the
authenticated host can deliver reserved calls. Reconcile all outstanding calls
before scheduling another group. Status lists adaptive assignment slots in
`staffing.held` and `staffing.released`. A terminal report releases the slot.
The roster, recorded proposal and independent review requirements remain in place.
A released slot says nothing about unrelated activity in a chat.

## Require specific models

For a qualified headless coordinator, add `role_models` to the existing
`policy` object in [workflow observations](cli-guide.md#review-a-team-recommendation).
Use the exact names approved for that host. These names are illustrative.

```json
{"role_models": {"backend": "engineer", "frontend": "designer"}}
```

```sh
alveo workflow advise workflow.json --inputs observations.json --json
```

A nonempty map requires coverage of every selected role. The standalone CLI
cannot verify a live model inventory and will stop with this policy. The input
file cannot supply the evidence. Omitting the map preserves ordinary advisory
behavior. Never remove an approved restriction to get past a failed check.

A trusted coordinator passes current `model_settings` to `team_decision`,
`preview_assignment` and `assign_worker`. The advisor checks the exact role,
Skill versions, complexity preference, profile, model availability, expiry and
verified `--model` capability. The assignment binds the selection and evidence.
Use the adapter’s `assignment_plan` with that assignment’s `model_route` for the
separate process approval. Pass the same assignment in `HeadlessGrant.assignment`.
The broker rechecks the approved command, lease, isolation, live grant and model
receipt for a fresh invocation. A mismatch or failure stops that invocation.
Reconcile uncertain effects before any retry. The adapters never switch to a
default model on failure. Live provider support requires independent qualification.
This path does not change a model in an existing chat.

## Request scoped peer help

Use [temporary delegation](cli-guide.md) only when the owner requests it.
The authenticated host must confirm that the requesting employee owns the parent,
the request starts at depth zero and the two temporary workers are independent.
The host must enforce fresh, text-only contexts without tools, workspace access
or further delegation. Verify that both workers can be interrupted. Without
these guarantees, keep the work local and sequential.

Choose one question from `tests`, `risks` or `interface`. Select one printable,
literal excerpt of at most 240 characters from the current task summary or
Markdown request. Review it for private content. For example, if the request
includes “requirements for a portfolio”, the private input could be

```json
{
  "actor": "frontend",
  "peer": "qa",
  "depth": 0,
  "question": "tests",
  "excerpt": "requirements for a portfolio",
  "capabilities": {
    "fresh_context": true,
    "text_only": true,
    "no_delegation": true,
    "free_slots": 2,
    "independent_review": true,
    "interruptible": true
  }
}
```

Use the registered role and one parent. For Spec Kit, replace `--request request.md`
with `--feature specs/001-site --task T001` and use the exact task excerpt.

```sh
alveo run delegate --store ../alveo-state --role frontend --request request.md < ../peer.json
```

Check the exact helper and checker prompts. Both receive the selected excerpt.
The helper supplies specialist advice. The separate quality reviewer independently
checks the parent requirement. Neither can accept work. The group needs four
project slots including the coordinator and accountable employee. After explicit
owner approval, repeat the same command with `--approve-plan "$digest"`. Only the
host can launch each part once after a successful reservation. The CLI cannot
authenticate, launch, interrupt or message host threads.

```sh
alveo run delegate --store ../alveo-state --status
alveo run delegate --store ../alveo-state --stop "$digest"
```

Use `--stop` only to request interruption. Check status before launching or
continuing. When stopped, halt both threads through the host and verify their
final states. The reservation persists across restarts. Never relaunch an unknown
turn. Once all outcomes are known, supply the observed role, outcome and original
thread UUID for each part. Only a cancelled part can omit a thread ID.

```json
{
  "helper": {"role":"qa", "outcome":"returned", "thread":"00000000-0000-0000-0000-000000000001"},
  "checker": {"role":"quality-reviewer", "outcome":"returned", "thread":"00000000-0000-0000-0000-000000000002"}
}
```

```sh
alveo run delegate --store ../alveo-state --finish "$digest" < ../outcomes.json
```

Use real host observations in place of example UUIDs. The CLI checks distinct
IDs and exact roles and discards the IDs. The host must authenticate them.
Any `failed` or `cancelled` part, a stop request or a stale parent blocks the
result. Two returns on a current parent allow review only. Integrate in the
parent and complete normal independent review and acceptance separately.
