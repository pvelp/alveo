# Assigned requests and worker recommendations

On 2026-12-12, 60 focused tests passed on macOS ARM64, Python 3.13.8 and uv 0.11.7.
The checks used disposable registered projects, Git checkouts, private Workspace
bindings and real SQLite journals.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/orchestration/test_advisor_inputs.py tests/integration/test_local_request_runs.py \
  tests/orchestration/test_team_decisions.py
```

The full local suite passed 1,333 tests without skips on the same day. Ruff lint
and formatting, strict mypy and the Sidecar schema comparison passed. The source
hashes below identify working tree changes over base
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q -rs
```

## Owner workflow

A clean offline uv tool installation of wheel SHA-256
`42c30e103c7c03157d180b524336ab7c3afc6e35f76de087e074256e97d3d9a1`
registered a disposable software project with provider `none`. The smoke test read
the [Workspace example](../../../docs/cli-guide.md#assign-a-request-to-one-employee)
from the guide, applied it after reviewing the binding digest, then planned and
enqueued a Markdown request for Alex. The installed command returned a current
check and a cancelled receipt. The checkout had no Spec Kit directory. The request
body was absent from the preview and journal files.

The tests cover loss of the store, explicit store selection, an omitted employee
on retry, a revision change, withdrawal, cancellation and exclusion of a concurrent
binding writer during journal append. Independent review also checked a competing
writer before enqueue, duplicate names in distinct stores, policy drift and retry.
The digest covers the entire Workspace. Rebinding a different project within it
can require reapproval of this request.

## Advisor limits

The advisor requires a matching role and runtime for a single pending agent step.
Tests cover unavailable and conflicting runtimes, a different checkout with the same
project ID, role mismatch, multiple pending agents and withdrawn membership.
Approval and review gates still apply. The plan carries no employee instructions.

Call limits include all declared retries. A proposed parallel batch needs at least
two new independent workers and estimates for every member. The reported minimum
saving uses the sum of lower duration bounds less their maximum and the supplied
coordination cost. This compares the same durations in both routes. Missing ranges,
integer overflow and a nonpositive saving suppress parallel recommendations.
These are estimates from operator observations. No runtime was launched.

The [scheduler observation checks](advisor-triggers.md) extend this evidence
with changes from bound packages and independently observed model capabilities.
[Team assignments](team-scaling.md) cover separate grants and retirement.

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/bootstrap/workspace.py` | `06a37a77876a86a0aacebbf82d7810ea53cd733a3ad64660d0fb66dab0dc614b` |
| `src/alveo/bootstrap/_workspace_store.py` | `dc4930285c699d8223d335d4cc5560fa544c8edf0706772d57cf561fb04c3b19` |
| `src/alveo/cli/runs.py` | `f88a9318ba959c41f6efbe9cf670dd4a66b5015cd623b09b65b66a3ee4e7c28b` |
| `src/alveo/cli/workspace.py` | `67b4783407362f315cedaa4f4e27566ce2078305a727eff9eefa94b13b036c37` |
| `src/alveo/cli/workflows.py` | `e4bc0bc0b10189f45a9db015f6b6fb6b91455238c1bc3c8553f4f58a4560c917` |
| `src/alveo/orchestration/advisor.py` | `a94f4f2f7bda32ca775b21dc091275bcfd5a84bc5d6a3eba30b9b9ee2d970214` |
| `src/alveo/orchestration/runs.py` | `fc7e823ab685a2d0d589e140a4970571c41347d8cb8d7a81b4f7523cd18f4fa0` |
| `tests/integration/test_local_request_runs.py` | `e2a81c5df3fcf50e634911891c417c820474c8e2cba892e96c599d7b0e4fb0e9` |
| `tests/orchestration/test_advisor_inputs.py` | `5f40c049a401fdc27130e854b83d308176cb5d617a97ba59453c6e4d49f11f3d` |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
