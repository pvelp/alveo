# Spec Kit installation and workflow checks on 2026-12-13

**Partial evidence for [011 T002](../tasks.md) and [003 T012](../../003-canon/tasks.md).**
The local run exercised Spec Kit 1.5.0 and ALVEO on disposable projects.
Both authenticated agent profiles remain unverified. See the
[integrated results](integrated-journeys.md) for the broader candidate checks.

## Local results

Nine focused checks passed in 4.53 seconds on macOS 26.6.2 ARM64 with
CPython 3.13.8, SQLite 3.54.1 and pytest 9.2.0. Ruff passed lint and format
checks on the changed test. The candidate digest stayed constant across
this focused run. An earlier collection of scenarios 1–4 reported 501 passes
in 56.51 seconds, but its source digest changed during collection and execution.
That collection cannot qualify a candidate.

1. The [acceptance test](../../../tests/acceptance/test_platform_and_canon.py)
   used the bundled assets in the pinned CLI to initialize a fresh Codex
   project and a fresh Claude project. Agent discovery was disabled at
   initialization. ALVEO found nine instructions per project, matched each
   against its installation manifest and reported execution as unverified.
2. In each project two concurrent features ran the upstream
   `create-new-feature.sh`, `setup-plan.sh` and `setup-tasks.sh` scripts.
   The native prerequisite check rejected the missing task list on both
   integrations. The test supplied one local task per feature using the
   returned custom template. The same check then found the right feature
   and task list. The specification and plan were scaffolds. The synthetic
   constitution and tasks came from the test.
3. ALVEO registered each project, planned and enqueued both features, and
   verified their provider, integration and current context. Editing one
   specification invalidated only its run. A third feature selected by
   the original CRLF marker retained its bytes and received no extra files.
4. The [dispatch test](../../../tests/integration/test_speckit_workflow_dispatch.py)
   ran a local gate through ALVEO and the real CLI. Reopening kept the run ID,
   missing permission blocked resume, and a repeated request caused no second
   resume. The test controls the local gate input. It conveys no owner approval.

In a separate disposable project the CLI listed the bundled Full SDD Cycle
1.0.2. Only the single review gate from the dispatch test ran. Both runs
paused with `review-spec` pending. The CLI returned the stored definition
and status, then accepted the indicated test input. The final status query
confirmed the same run ID and state. No feature marker was created.

| Native ID | Test input | Resume exit | Final status | Step |
|---|---|---|---|---|
| `25b236c8` | `spec_verdict=approve` | 0 | completed | completed |
| `a5aa5507` | `spec_verdict=reject` | 1 | aborted | failed |

## Unverified requirements

The [live checks](../../../tests/live/test_speckit_stages.py) reported two
skips because no owner-reviewed campaign was selected. No vendor session
ran. Scenario 2 still requires real supported agent stages and resulting
artifacts in an adopted custom project. Scenario 3 remains incomplete under
[SC-003-004](../../003-canon/spec.md) where an authenticated stage cannot
run. T012 requires managed Codex and Claude stage outputs, approval records,
canonical ownership and independent review of each disposition under the
[campaign procedure](../../../docs/releases/qualification.md).
The [alternate provider tests](../../../tests/contract/test_alternate_spec_providers.py)
exercise local contract fixtures. Neither OpenSpec nor cc-sdd was available
on the command path for an additional native run.

## Reproduction and pins

Use the [pinned tooling](../../../.specify/tooling/README.md) and project
environment from the repository root. Each spawned feature script receives
its own explicit feature path and disables marker persistence.

```sh
export UV_OFFLINE=1 SPECIFY_FEATURE_DIRECTORY=specs/011-release SPECIFY_FEATURE_NO_PERSIST=1
.venv/bin/python -m pytest -q -rs --tb=short tests/acceptance/test_platform_and_canon.py \
  tests/integration/test_speckit_workflow_dispatch.py::test_native_engine_owns_gate_and_resumes_once_after_reopening
.venv/bin/python -m pytest -q -rs tests/live/test_speckit_stages.py
```

For the two manual gate cases use the dispatch test's `GATE` string as
`review.yml` in a temporary Spec Kit project. Set
`SPECIFY_FEATURE_DIRECTORY=specs/001-work` and `SPECIFY_FEATURE_NO_PERSIST=1`.
Use `specify workflow run review.yml --json` once per input. Query
`workflow definition` and `workflow status` with that ID and `--json`.
Run `specify workflow resume RUN_ID --input spec_verdict=VERDICT --json`
and repeat the status query. Each replay receives a new ID.

| Input | Revision or SHA-256 |
|---|---|
| Git base with local changes | `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` |
| Focused candidate before and after | `b1e9e7384ba30e8c3bccdccb01a7f6dd666039ff1832d0918b4e21c54a8cacef` |
| Installed Spec Kit Git revision | `5e688358d1b016b4ea9ff0c06d463e0a526bdecf` |
| Tooling lock | `b5b50c744a853ccc21519f422b7373f863c2137455408f0dcb8b11bce0aadc3a` |
| Acceptance test | `1676b84d39461bf089a7137f01af267c3a8b510a60fbbfffae38a4540a5ebf28` |
| Dispatch test | `c3a31a067f7cb07a5573ef4037892de41e4745f1b1c3367b62bc81fdbc26514a` |
| Review gate YAML | `2e4a0539985b410c506b0f2a72cc3a9b3cfcbb296575ab648944be10b720f886` |
