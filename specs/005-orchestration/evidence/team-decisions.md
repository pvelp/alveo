# Owner review of advisor recommendations

A local owner can inspect a team proposal using the workflow and observations from
`workflow advise`. The inputs must identify a registered Spec Kit or provider-free
project. Select a private journal directory, then review and record the choice.

```sh
alveo workflow decision workflow.json --inputs observations.json --store STATE
alveo workflow decision workflow.json --inputs observations.json --store STATE \
  --action partial --step api
alveo workflow decision workflow.json --inputs observations.json --store STATE \
  --action partial --step api --approve DIGEST
```

A decision binds the current registration, project and journal, proposal fingerprint,
recommended workers, dependency order, selected steps and any preceding deferral.
Previewing a choice leaves an empty journal directory untouched. A final decision is
stable on retry. Revisiting the same recommendation returns its receipt. A change to
the backlog, registration, workflow, observations, capacity or policy requires fresh
review. Equivalent reorderings of input sets preserve the receipt.

The private journal stores decision digests and selected step IDs. The project lock
serializes competing decisions and registration changes. The test for competing
reviewers observed exactly one final event. A separate case rejected a foreign event
in the receipt chain. The test suite also covers all four choices, resolving deferrals,
stale approvals and private stores with identical project names.

## Verification

On 2026-12-12, 79 tests passed across the decision, advisor, hook and lease suites
on macOS ARM64 with Python 3.13.8. The 14 decision cases include the initially failing
regression for a duplicate proposal after reordering equivalent write paths. Ruff
and mypy passed on the changed modules.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/orchestration/test_team_decisions.py tests/orchestration/test_advisor_inputs.py \
  tests/orchestration/test_hook_replay.py tests/orchestration/test_leases_and_cancel.py
```

A clean offline uv tool install of wheel SHA-256
`a75f51af81f71c92368e135e05f3027e94fc4b6167605e200a64569bada31e79` registered
a synthetic project outside the checkout. The installed CLI stored a partial decision
for the API worker and returned the same receipt on a new invocation. Review and UI
work remained on the dependency-checked sequential route.

The [assignment and retirement checks](team-scaling.md) extend this evidence
with approved scheduler leases, preauthorized scaling and checkpoint handoffs.
An owner decision alone grants no runtime permissions.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/orchestration/teams.py` | `22268fba660c0a9e249e70c8a83ac0ac7e284f7bd64b9b177082dd85ccea55f8` |
| `src/alveo/cli/team_decisions.py` | `1cf84ec15e629542493a105909dbca66ec6ddf652c72d3fea6d267a9a3616cae` |
| `tests/orchestration/test_team_decisions.py` | `8ebc186608fb2404cb017753e1e9731eb9c1f984a2726ce41195f9790af6a277` |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
