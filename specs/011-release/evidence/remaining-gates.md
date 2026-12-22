# Local acceptance evidence for the remaining gates

The [release plan](../plan.md#local-evidence-for-the-remaining-acceptance-checks)
distinguishes local verification from signed live receipts.

## Candidate and scope

On 2026-12-18 (Europe/Moscow) the development checkout over
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` identified itself as
`0.1.0a1`. Its candidate digest was
`998a6ef316343e0b91dc75bf232fd0a9a149fed1e0b520a73619fc3814fa041d`.
Use that digest for comparison. The checkout has local changes. No
release or publication is authorized by this report.

The missing-file test in [test_core_scenarios.py](../../../tests/contract/test_core_scenarios.py)
failed first when removing operator review left an empty missing-file list.
After correcting [the journey mapping](../../../src/alveo/quality/scenarios.py),
all 16 tests in that module passed. The regression drops each new required
file in isolation and requires the affected journey to report `not-run`.

## Integrated verification

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python scripts/verify_scenarios.py "$PRIVATE/core.json" --profile core
```

Core passed 4,025 tests in 250 files on macOS ARM64, Python 3.13.8,
SQLite 3.54.1 and pytest 9.2.0. All 13 local journeys passed. The report
passed `verify_suite` against the recomputed candidate digest. Collection
was complete within Core. Its 92 explicit exclusions are outside that count.
The SHA-256 of the report is
`1a25fa43c492a3bedf2e69acf5bf418f04734506f886d9e83509f2b089323f4b`.
The collection digest is
`d2be6e45c2b9807d29e18dff7b2ba63eac509ab0bde57360777617f0a9f403be`.

The eight platform and canon cases included native Spec Kit setup for
both integrations. No authenticated agent stage ran. The installed
registry passed three cases. Chat lessons, operator review and learning
transfer passed 13, 6 and 13 cases respectively on disposable fixtures.
The 14 local channel tests passed. Ruff lint and format checks covered
588 Python files, strict mypy passed on 273 source files and
`python scripts/export_sidecar_schema.py --check` passed.

Extra checks ran separately. Keep the original Core report intact.

- Chromium exercised the synthetic team office at 1400 and 390 CSS pixels.
  The installed Balanced startup, project check and Astro protocol
  tests passed in offline Docker.
- Both native AI-DLC cases passed with the
  [pinned 2.12.0 assets](../../005-orchestration/evidence/aidlc-upstream-contract.md).
  The first install with umask 077 changed the generated inventory because
  it masked archive mode bits. All 2,950 runtime file hashes matched.
  Reinstalling inside a second mode-0700 temporary home with umask 022
  reproduced the exact inventory digest without changing the verifier.
- The remaining 73 provisioned Docker cases passed in 470.82 seconds
  using the previously approved local Astro, web and browser stores.
  Together with the three cases above, this covers all 76 Docker execution
  cases excluded from Core. These runs used synthetic inputs.

Of the 92 exclusions, 82 passed separately (76 Docker execution cases,
two Compose, two native AI-DLC, one office browser and one offline Codex
Skill test). This gives 4,107 distinct passing cases across runs. Ten
host-dependent checks remain unverified. The separate runs do not
constitute a signed Full campaign. Overlapping tests in the Compose,
live and focused suites count only once.

## Distribution checks

For [001 T001](../../001-platform/tasks.md), [011 T005 and T009](../tasks.md),
one full package inventory was built offline. SHA-256 digests follow.

| Input | SHA-256 |
|---|---|
| SHA256SUMS | `8f782290b4fbee79408eb653ef16270e5cdbe06bc78ec960ed00d787248fd0ea` |
| wheel | `40520409ef99279eb995e04bba64d8886c41dd4ae7df24b0219f680172c27fb1` |
| sdist | `26e72b95553110b5d9b3360e880cbe27ccaf4af8937fa14d93d9ba82377cc9d3` |

| Platform | Python | uv | uv wheel and sdist | pipx 1.8.0 wheel |
|---|---|---|---|---|
| macOS ARM64 | 3.13.8 | 0.11.7 | Both passed | Passed |
| Linux ARM64 | 3.13.18 | 0.13.14 | Both passed | Passed |
| Linux x86_64 under emulation | 3.13.18 | 0.13.14 | Both passed | Passed |
| WSL2 | Unavailable | — | Not run | Not run |

Reproduce the uv commands from the [offline matrix](../../001-platform/evidence/offline-matrix.md).
The Linux installation containers used the pinned uv image, read-only
inputs, `--network=none` and `--pull=never`. Separate download containers
received public dependency lists without the checkout. The full inventory
checks in `verify_installations` accepted all three receipt pairs including
the architecture, version, artifact digests and SQLite 3.54.1 WAL check.
SHA-256 of the JSONL receipt pairs in table order follows.

```text
15c88b1639906c8dff54c09010b2afc84f2fb699563e2d65762719ef8ceb00a6
b740cafc9a3cb733ee61a15ea6eacfbbd21ca3de72fcf3b94e865e3b4bcf3fc1
ea9d14f7156109b26c412c69c1b1ee90c9495ffb3f97f8d3942e5efeca10e6d9
```

The [pipx procedure](installed-distributions.md#linux-arm64-pipx-compatibility-follow-up)
used separate temporary homes, offline wheel directories and the same
constraints. All three checks verified the executable path, version,
help, bash/fish/zsh completion, doctor, WAL, dependency consistency and
removal of the environment and entry point. The working directories
remained empty. Public index installation of ALVEO stays deferred for
[011 T015 and T019](../tasks.md).

## Host and transfer boundaries

- For [004 T015](../../004-registry/tasks.md), the disposable Codex
  0.175.0 executable matched the [reviewed hash](../../006-runtimes/evidence/native-codex.md)
  and passed macOS strict code signature verification. The installed-wheel
  test `test_offline_codex_skill_lifecycle` observed neither project,
  only the selected project, neither after withdrawal and neither after
  restoring the old lock. Both stale checks passed. No model was invoked.
- For [007 T008](../../007-sidecar/tasks.md), running
  `ALVEO_COMPOSE_TEST=1 python -m pytest -q tests/integration/sidecar/test_compose.py`
  passed five checks including real Compose startup, loopback health and
  an AG-UI smoke request. The licensed Intelligence deployment remains
  unverified.
- For [009 T013](../../009-learning/tasks.md), two authorized read-only
  journal replays produced byte-identical reports with three suggestions
  across four tasks. The integrations recorded four, two and eight checks.
  All suggestions remained private and ineligible for direct promotion.
  No chat transcripts or source references are included here. Independent
  assessment and evaluation, operator approval and real transfer with
  subsequent withdrawal remain outstanding.
- `python -m alveo audit readiness --profile full --json` listed eight
  observations with 59 required checks. Core with managed Codex listed
  four observations with 28 checks. No campaign was selected.
  `verify_scenarios.py --profile core-codex` exited 1 with `not-run`.
  The unconfigured `tests/live` suite passed 39 local tests and skipped
  11 checks. The disposable Skill check above was rerun separately.
  The [remaining host requirements](vendor-verification.md) for
  [003 T012](../../003-canon/tasks.md), [006 T008](../../006-runtimes/tasks.md)
  and [011 T002, T004 and T009](../tasks.md) still require independent
  evidence for this candidate.

The following inventory comes from the Full checklist. The number in each
row counts required assertions, not passed tests. Generating this table
requires no accounts or credentials.

| Observation | Expected version | Assertions | Signed receipt |
|---|---|---:|---|
| Codex worker | 0.175.0 | 9 | Absent |
| Codex Skill | 0.175.0 | 5 | Absent |
| Codex Spec Kit | 0.175.0 | 6 | Absent |
| Work/Codex handoff | manual-v1 | 8 | Absent |
| Claude Code worker | 2.1.345 | 11 | Absent |
| Claude Code Skill | 2.1.345 | 5 | Absent |
| Claude Code Spec Kit | 2.1.345 | 6 | Absent |
| CopilotKit OpenBot Intelligence | 1.2.16 | 9 | Absent |

Two other checks need a disposable authorized Codex worker and a
provisioned Intelligence deployment. The Desktop review and earlier
manual handoff retain their original scope.

## Workspace and context

Running `python tests/acceptance/benchmark_context.py` with the approved
full-document baseline reproduced a median 46.82% reduction in estimated
initial context. Each pair kept identical quality fields, zero missing
constraints, zero invalid citations and zero repeated reads. The table
reports estimates and a single local assembly timing in milliseconds.

| Preset | Full | Selected | Reads each | Full ms | Selected ms |
|---|---:|---:|---:|---:|---:|
| marketing-research | 498 | 273 | 6 | 24.17 | 8.54 |
| copywriting | 562 | 277 | 7 | 27.85 | 7.67 |
| pm-status | 522 | 269 | 7 | 27.28 | 7.40 |
| feature-development | 609 | 283 | 8 | 30.94 | 7.82 |
| security-review | 476 | 265 | 6 | 23.53 | 7.02 |
| technical-writing | 461 | 261 | 6 | 24.19 | 7.20 |

In the 24 synthetic cases from `python tests/acceptance/benchmark_rot.py`,
all three current facts appeared in 12 of 12 selected contexts with a
summary and 6 of 12 without one. Three cases in each group also contained
retired facts. Both benchmarks used zero model calls. Neither measures
actual model retention, billing or provider token usage.
