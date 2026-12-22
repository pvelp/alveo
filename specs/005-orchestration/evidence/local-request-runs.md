# Local request run intake

## Verified behavior

The CLI can preview a Markdown or text request in a registered project without a
specification provider. The preview binds the file path and exact bytes to the project
registration, checkout, workflow route and owner-private journal. The file remains the
source of task text. The plan and receipt carry its path and SHA-256 digest.

The request tests verify stable previews, provider and input selection, review gates,
rooted file reads, and credential-shaped input rejection. They exercise rejection of
an edited request before enqueue, a different journal and an earlier registration.
The same tests verify an approved enqueue, current and stale checks, a missing source,
idempotent cancellation and retry. The Spec Kit-only API rejects a request receipt.
The request intake ends at the planned journal state. Scheduler admission and checkpoint
recovery retain their qualified input requirements.

Independent review checked pathname containment, coexistence with Spec Kit, registration
rotation, and cancellation authority. The follow-up verified that shared Sidecar calls
keep their Spec Kit default and that local request cancellation checks the registration
under the project lock through the journal append.

## Reproduce the checks

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_local_request_runs.py tests/integration/test_run_planning.py \
  tests/integration/test_feature_context_isolation.py
```

On 2026-12-12, the full suite passed 1,077 tests without skips on macOS ARM64,
CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. Ruff lint and format, strict mypy and
the Sidecar schema check passed.

An isolated macOS ARM64 `uv tool install` from the ALVEO wheel registered a disposable
project with provider `none`. The installed console command previewed, enqueued, checked
and cancelled its local request. The project had no Spec Kit directory. The wheel SHA-256
was `5a35734ae946c980a78ed80db31a1b594ea03963527c779137f524463281f7c8`.

The base revision was `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This digest covers the
local request implementation and test bytes in the verified worktree.

```sh
shasum -a 256 src/alveo/cli/runs.py src/alveo/context/feature.py \
  src/alveo/context/request.py src/alveo/orchestration/runs.py \
  tests/integration/test_local_request_runs.py | shasum -a 256
# 45e363822a2cd273977534a3b664d55468acdd1977309fdbc03488832ead4bd2
```

## Request hook replay

On 2026-12-12, a disposable provider-free project ran `hooks configure`, `run plan`,
`run enqueue`, `run cancel`, `hooks replay` and `hooks status` through the public CLI
with a private SQLite journal. Separate CLI calls resumed the checkpoint one event at a
time. Each configured observation appeared once and omitted the source filename and
request text. Reattaching the project required a new policy approval. Replay of the
fresh policy observed a new request and excluded the earlier registration's rows.
The same suite exercises Spec Kit project hooks and synchronous effect denials.

The three suites below passed all 53 tests on macOS arm64 with Python 3.13.8,
SQLite 3.54.1 and uv 0.11.7. Ruff lint, format and mypy passed for the changed hook modules.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/orchestration/test_hook_replay.py tests/integration/test_local_request_runs.py \
  tests/orchestration/test_effect_crash_windows.py

shasum -a 256 src/alveo/cli/hooks.py src/alveo/orchestration/events.py \
  src/alveo/orchestration/runs.py tests/orchestration/test_hook_replay.py | shasum -a 256
# 2e3437ba3b50c6e646eb3275e15a107407c176d88d5687fb7c0964ecc7e6a791
```

[Lifecycle hook checks](lifecycle-hooks.md) cover attachment, compaction,
pre-memory-write and release event producers.
[Earlier producer and recovery coverage](../../011-release/evidence/verified-wizards-and-journal.md#verified-foundations).
