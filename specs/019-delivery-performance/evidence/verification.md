# Verification of delivery changes

[Tasks](../tasks.md) · [Plan](../plan.md) · [Prior experiment](../../014-universal-integration/evidence/metrics.md#adaptive-three-way-pilot)

2026-12-21 on macOS ARM64, Python 3.13.8, SQLite 3.54.1, uv 0.11.7,
Spec Kit 1.5.0. The installed candidate wheel SHA-256 is
`9c728933c6501aa62f1ce3aaa79cbd10518bb3a82896237ca5dd4ca30ebf03b6`.
The matched prior adaptive build is
`eea37cc7e765ad267bd90dbdf31ea250a5a81907aee4fb03283dd4be76063686`.
Both are development builds with metadata 0.1.0a1.

## T001 and T002

The same validator and coordinator serve one-shot commands and an optional
foreground pipe. The installed Skill prefers the pipe on capable hosts.
Independent review found a missing continuation path, directory identity
check and CI read timeout. Regression tests reproduced both behavioral
gaps before the fixes. Cycle frames run the original foreground lease,
refresh and reconciliation logic, without per-frame approvals. Directory
identity and the validated journal binding are checked inside the original
lock. No process-wide project or approval reuse. Invalid input stops
consumption. Test an intervening external commit and replacement of both
journal and project directories. Disconnection recovery uses one-shot
status and no implicit resend.

Removing the optional flag from the parser in memory reproduced the
entire prior CLI inventory. Only the fingerprint of `alveo team chat`
changed. Existing chat commands, cycles and stored schemas are unchanged.
[Wire format and rollback](../../../docs/public-interfaces.md#foreground-chat-sessions).

## T003

The product staging path already selected uv bytecode compilation. Extended
installation guidance and verification to cover the other installation
paths. On fresh offline installs, compared installed files to the wheels and
verified .pyc presence for all 292 prior and 293 candidate Python modules.
The smoke verifier checks for bytecode before the first CLI invocation.
An external raw uv invocation requires the documented compilation flag.

## T004 and T007

The tests in `tests/integration/test_balanced_validation.py` count source
reads, history replays per locked view, policy and post-run validations.
They inject changes between operations and after test execution. A barrier
requires two independent source reads to overlap. Multiple errors surface
in approved order before reservation. Only independent proposal checks
overlap. Docker, adapter checks, milestone dependencies, final integration
and journal writes remain serialized. No validation cache survives a
request.

## T005 and T006

`test_review_coverage.py` exercises approved editable tests, read-only
evidence, fresh approval, stale digests, pinned regression, blocked groups
and a previously absent test supplied by the owner. A changed input can
enable a new preview. It never proves coverage. Linked or stopped group
work requires explicit reconciliation. No automatic retry of a coverage
stop. `test_trivial_delivery.py` compares instruction size on matched
fixtures, exercises sensitive inputs and prevents interpreting a second
discoverable test suite as application code. The shorter path still
requires checks, independent review and a combined retest.

## T008 and T009

Timing fields are local opt-in monotonic intervals with nested stage
counters, reset between requests. The CI regression test compares nine
reused status reads with three fresh invocations on the same runner. The
warm median must be below half the cold median. An equal-speed control
must fail. This is a relative guard against relaunching the interpreter,
independent of live provider latency. Both the explicit Core checks in
`scripts/check_distribution.sh` and full pytest discovery cover it.

## T010 protocol

The frozen local driver manifest SHA-256 is
`ec89c8c78db35e7b63e6d7c67044e51fa1b470d3e2fd2b19d7ea73dfb4f6d543`.
Recreate both installations with independent uv virtual environments,
the same constraints, offline compilation and copy linking. Compare
Python, SQLite, dependencies, hashes and module caches. Validate Codex
CLI 0.175.0, gpt-6.3-astra medium, text-only ephemeral chats, no worker
tools, no real projects. Use the same offline Docker image pinned to
`sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.
The host drives both approval and checks. No concurrent measurement
arms. No harness resend after failure. Keep retries inside the clock.

1. Direct, prior, optimized. Ten independent Python modules in one
   portfolio with reused threads. Six visible and five separate withheld
   tests per task, removing previous duplicates. The controls must fail
   both suites before the measurement. Measure through common checks.
2. Optimized, direct, prior. One rail project each, three concurrent
   authors, three original and 19 hidden checks plus reversion checks.
   Each ALVEO team includes an independent reviewer. Measure through
   common checks and show roster initialization separately.
3. Three rotations of one controlled four-file ranking change. All arms
   include an independent reviewer. Measure to reviewed delivery. Grade
   six hidden defect mechanisms and two controls separately against the
   identical activated code. Blind assessment stays outside the timer.

Use task-level medians, nearest-rank p90 and matched deltas. Keep the
[measurement protocol](../../014-universal-integration/measurements.md)
open for real operator time, longitudinal outcomes and remaining scenarios.

## Combined checks

56 tests passed in 39.03 s on the integrated checkout. Ruff check and
format check passed for 661 files. Strict mypy passed for 293 modules.
The installed protocol test compares two session responses to the
one-shot command in an isolated uv installation.

```sh
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTHONDONTWRITEBYTECODE=1
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{balanced_validation,chat_session,review_coverage,trivial_delivery}.py tests/contract/{test_public_surfaces,test_core_distribution}.py tests/acceptance/test_documentation.py::test_installed_project_chat_protocol tests/integration/test_chat_cycle.py::test_installed_cycle_can_reserve_once_after_client_restart tests/acceptance/test_release_artifacts.py::test_optional_components_and_licenses_match_release_inputs
```

## T010 observations

### Warm sequence

One fresh author or team for each condition. Keep all ten tasks in order.
The counts include the time of a blocked attempt. Percentiles use externally
accepted submissions only. All 28 final submissions passed six public and
five distinct withheld tests each and a shuffled independent review.
There were no provider retry notices or repair turns in this sequence.

| Milliseconds, median / p90 where shown | Direct | Prior adaptive | Optimized |
|---|---:|---:|---:|
| Initial setup | 660 | 10761 | 10965 |
| First text, median | 1754.5 | 2820 | 2158 |
| Proposal, median | 2946 | 4207 | 3527 |
| First tests, median | 3290.5 | 6126 | 4321 |
| Through common checks | 4063.5 / 6157 | 11814 / 13610 | 8149 / 9350 |
| Outside Codex turns | 996.5 / 1546 | 6384 / 6518 | 2609 / 2786 |
| Total after setup, including refusals | 45205 | 119326 | 83074 |
| Accepted / attempted | 10/10 | 9/10 | 9/10 |

The optimized arm was faster than prior in all nine matched completions
(median difference −3691 ms), slower than direct in all nine (+4171 ms).
Thirty warm status reads through the new pipe had median 2.812 ms and p90
3.382 ms. Outside-turn time also includes driver and Docker work.

Both teams reported `incomplete-review` on task eight with read-only
tests. They took 11637 and 8916 ms to stop. The proposed draft permission
module and supplied tests matched direct output byte for byte. Only
direct completed. Neither stop received a hidden pass or blind credit.
A stop code alone does not establish a defect. The owner recovery route
was tested locally outside this timed run. No live retry.

### Parallel milestone

| Milliseconds, one observation per arm | Direct | Prior adaptive | Optimized |
|---|---:|---:|---:|
| Setup | 681 | 14234 | 11781 |
| First author reply | 9811 | 10014 | 9252 |
| Overlap of author turns | 9806 | 8757 | 8727 |
| Goal through common checks | 19332 | 36708 | 28820 |
| Including setup | 20013 | 50942 | 40601 |

Each arm passed all 22 common checks and submitted tests. All three
individual reversions were caught per arm. Independent blind review
accepted all three groups. Each Balanced arm used three author turns and
three review turns. Direct used three author turns. The overlap measure
covers outstanding requests and cannot measure service-side compute.

### Review and repair

All nine initial submissions matched the exact intended activation. Both
original tests passed on the seed. Six hidden probes failed, two controls
passed. Each initial review independently diagnosed all six distinct
mechanisms, including replacement order. Blind scoring found zero unsupported
initial findings. The nine repairs passed all eight hidden checks, existing
tests, their submitted suites and 3000 fixed diagnostic examples per repair.
Each submitted suite passed against the reference and identified all six
seeded defects reintroduced individually. No provider retry notices.

| Three runs per arm, ms | Direct | Prior adaptive | Optimized |
|---|---:|---:|---:|
| First review, median / p90 | 21311 / 21796 | 23276 / 24228 | 25622 / 27753 |
| Time to delivery or stop, median / p90 | 48912 / 51062 | 55006 / 55373 | 61399 / 63552 |
| Outside model turns, median | 848 | 10588 | 2971 |
| Detected / possible | 18/18 | 18/18 | 18/18 |
| Delivered / attempted | 3/3 | 3/3 | 1/3 |

The first and third optimized attempts stopped after 61399 and 63552 ms.
The reviewer requested a second change, beyond the single allowed repair.
Only the second attempt delivered, at 57768 ms, +2395 ms versus prior and
+8856 ms versus direct in the matching trio. Do not compare the two stops
as successful deliveries. Blind assessment accepted the repairs against
the original rubric and substantiated both re-review observations.

A separate diagnostic changed the score and club on the winning replacement.
All nine solutions passed. Only two submitted suites, both direct, detected
both variants retaining the obsolete score or club. Neither stopped suite
detected either variant. This is post-hoc coverage analysis. It did not
change any frozen acceptance decision. The same gap was present in approved
solutions. It warrants a deterministic gate before relying on model review.

### Interpretation and verification boundaries

The new sequence took 30.4% less total time than prior with the same nine
accepted tasks. Median non-turn time fell 59.1%. Parallel warm time fell
21.5%. The small-task overhead, five-second team setup and two-second
outside-turn targets remain unmet. All six seeded defects were found.
The comparison task measures outcomes and does not certify target attainment.
Six and five published/withheld cases per module were disjoint in this run.
The extra five cases per submitted module passed independently after timing.
All 35 frozen manifest entries verified before and after the pilot.
Only the optimized condition used a reusable pipe. The host used the same
status and advance sequence as the previous pilot. Tests cover the installed
Skill and cycle frames separately. No interactive UI operator was timed.

An earlier whole-tree run during implementation reported 4588 passed, 91
skipped and three failures. Two compared a previously built distribution
with a subsequently edited Skill. The third exposed recovery of a pinned
post-review regression and is fixed. The final targeted runs above and a
separate 16-test group/installation run passed. All three original failures
also passed together against a fresh distribution in 15.12 s. No complete
second full-suite run, hosted CI or release qualification is claimed.

```sh
python -m pytest -q -p no:cacheprovider --tb=short \
  tests/acceptance/test_release_artifacts.py::test_optional_components_and_licenses_match_release_inputs \
  tests/integration/test_install_skill.py::test_install_from_wheel_and_recover_missing_skill \
  tests/integration/test_review_coverage.py::test_coverage_recovery_cannot_drop_a_pinned_regression
```
