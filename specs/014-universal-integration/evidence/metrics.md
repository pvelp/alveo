# T007 · Local pilot and regression checks

Darwin arm64, Python 3.13.8, 2026-12-19. [Twenty trials](startup.json)
from `.venv/bin/python tests/acceptance/benchmark_delivery.py --local 20`.
Each used a fresh temporary project and private store, three separate Python
processes, an existing environment and an immediate scripted confirmation.

| CLI interval | Observations | Median ms | p90 ms |
| --- | ---: | ---: | ---: |
| Launch to read-only plan | 20 | 346.3 | 352.0 |
| Launch through registration, including the plan | 20 | 697.2 | 705.3 |
| Separate return to next action | 20 | 342.5 | 350.3 |

The initial pilot passed an explicit project path and journal. No model calls,
installation, operator wait or host startup were timed in that baseline.

## Live first-use pilot

On 2026-12-20 the owner authorized all twelve live attempts in the
[first block](../../017-core-readiness/evidence/pilot.md). Six pairs covered
one small Python change after installation, alternating AB and BA. A used
direct Codex. B used ALVEO Balanced with a new backend and reviewer team per
attempt. Both used ephemeral Codex CLI 0.175.0 sessions, gpt-6.3-astra at
medium effort, text-only workers, identical starting files, a 900-second
deadline and offline Docker grading on macOS ARM64. The host ran tests on
behalf of both workers. A script drove the approved setup and assignments.
The development wheel SHA-256 was
`cab773a91fd18260557f59f6f51aee2b3db55a6774ac6c58f23de854f484f793`.

| From receipt of goal, ms | Direct median | Direct p90 | Balanced median | Balanced p90 |
|---|---:|---:|---:|---:|
| Work dispatched | 128.5 | 1202 | 11157.5 | 12053 |
| First worker output delta | 3780 | 4385 | 13279.5 | 15089 |
| First code proposal | 9504.5 | 9710 | 19356 | 20892 |
| First suite result | 9843.5 | 10047 | 21133 | 22757 |
| Common checks finished | 11084 | 11310 | 27575.5 | 28707 |

Nearest-rank p90 is the maximum of six. The timer ended before the separate
blind assessment. All six pairs took longer under Balanced through common
checks. Median within-pair delta was +16564 ms (+149.94% by median of paired
percentages). Mean time to dispatch accounted for 11018 ms of the 16415 ms
mean difference. The host initialized the two roles sequentially. Across
the six attempts each, A used six model turns and B used 24, excluding the
independent assessment. No attempts were missing, retried or timed out.

Both arms met all nine criteria on 6/6 first attempts. All submitted tests
passed with the change and exposed the original bug when run on the baseline.
A separate AI reviewer inspected the shuffled anonymous submissions and test
results without arm labels or timings. All twelve function implementations
were identical. This scenario cannot establish a general quality or speed
advantage. The private timing records omit code, prompts and chat identifiers.

This is partial evidence for T007. Human effort, interactive first use,
recovery and other scenarios remain unmeasured. The 24-hour follow-up
is pending. Missing observations stay unknown. No user acceptance time,
hourly throughput or escaped-defect rate is inferred from automated timings.

## Live ready-team pilot

On 2026-12-20 the owner requested warm runs of scenarios 1 and 3 from
the [catalog](../../017-core-readiness/evidence/pilot.md#scenario-catalog).
This experiment uses the same wheel, model and host as the first-use
block, **before** [adaptive delivery](../../018-adaptive-balanced/spec.md).
The direct thread or registered team with two confirmed roles was ready
before the timed goal. Each attempt had fresh sessions. No prior task
history, real project data or interactive operator was involved.

Five planned pairs per scenario alternated AB and BA, starting AB. The
scenarios were interleaved. The first B setup for scenario 1 failed after
1000 ms, before the goal or any model call. The harness rejected the
generated request template. Later setups validated a common neutral
template. The failed slot was retained without retry. Its A counterpart
passed in 11680 ms. Both are excluded from matched timings. Concurrent
local development and testing may have affected elapsed times.

| Scenario and milestone | Pairs | A median / p90 ms | B median / p90 ms | Median B − A ms |
|---|---:|---:|---:|---:|
| Reading label, code proposed | 4 | 9396 / 9638 | 10126.5 / 10615 | +864 |
| Reading label, first suite | 4 | 9732.5 / 9969 | 12049.5 / 12461 | +2456 |
| Reading label, common checks | 4 | 11145.5 / 11250 | 18348 / 18804 | +7337 |
| Publication filter, code proposed | 5 | 20035 / 20800 | 15031 / 16682 | −4757 |
| Publication filter, first suite | 5 | 20363 / 21125 | 17075 / 18616 | −2737 |
| Publication filter, common checks | 5 | 21704 / 22475 | 23410 / 24976 | +2153 |

Paired elapsed increases through grading were 65.68% and 10.33% respectively
(median within-pair changes). B finished the common checks later in all
nine pairs. It proposed code and reached the first suite earlier in every
multi-file pair. The median time between first proposal and submission
in B was 6950 and 6988 ms respectively, including reviewer turns of
2199.5 and 2135 ms. Total turns were 10 for A and 36 for B including
18 setup turns. Blind assessment is separate.

All 19 submissions passed the original test, the hidden suite, scope and
regression criteria and independent, shuffled AI review without arm labels.
The first scenario had six hidden checks. The four-file task used eight
for one shared publication rule on list and detail pages, including draft
and future visibility and the exact boundary. Nine of ten solutions combined
checks for both pages in at least one new method, reducing diagnostic isolation.
Median submitted method counts including the original were five in A and two in B.
The count does not measure branch coverage. No repairs were
needed. These small samples cannot establish a quality benefit. Keep
follow-up, active human time and recovery unknown. Anonymous records and
the local report remain outside the repository. No third arm was run.

## Default chat commands

[Forty follow-up trials](startup-default.json) used the current
[measurement protocol](../measurements.md) with no explicit path or journal.
Each cell shows median / p90 in milliseconds with 20 observations per column.

| CLI interval | Empty directory | Existing brief and HTML |
| --- | ---: | ---: |
| Launch to read-only plan | 363.4 / 368.4 | 379.0 / 384.6 |
| Launch through registration, including the plan | 725.2 / 738.1 | 763.2 / 779.9 |
| Separate return to next action | 356.8 / 364.2 | 363.8 / 368.0 |

These are different setups. Do not treat differences from the initial
pilot as causal effects. All 40 trials verified preview, registration and
return. Existing site trials checked the original files. The Markdown
renderer and JSON comparison now report first-pass observations, timeouts,
failed attempts, human and elapsed changes per acceptance, coverage and
paired milestone deltas. The synthetic calculation tests are not live data.

The context suite reproduced [six paired cases](../../008-knowledge/evidence/context-benchmark.json)
with 46.82% median reduction in estimated input tokens and preserved required
constraints. The 24-case stress matrix checked context selection at different
history lengths and fact positions. Neither experiment measures model accuracy
or development speed.

For paired runs, supply a JSON array of objects with `direct` and `balanced`
entries to `python tests/acceptance/benchmark_delivery.py --compare` on stdin.
See [fields and test examples](../../../tests/acceptance/test_delivery_metrics.py)
and the [protocol](../measurements.md). Report observed denominators and
missing data. No user action is required to run a normal project.

## Combined regression

110 tests passed in 42.85 seconds including the installed-wheel cases and
documentation. Ruff lint and formatting, mypy and sidecar schema checks passed.
This targeted run excludes the [separate browser run](office.md) and live services.

```sh
export PATH="$PWD/.venv/bin:$PATH" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{local_client,optional_clients,team_endurance,office_assignments,office_chat_selection,start_stack}.py tests/contract/sidecar/test_mcp.py tests/acceptance/test_{delivery_metrics,context_benchmark,context_rot,start_interactive_installed}.py tests/unit/test_office.py tests/acceptance/test_documentation.py
```

## Adaptive three-way pilot

On 2026-12-20 the owner authorized live comparison on synthetic inputs.
Direct Codex, the prior development wheel from the first-use pilot
(`cab773a9…`) and [adaptive Balanced](../../018-adaptive-balanced/evidence/verification.md)
(`eea37cc7e765ad267bd90dbdf31ea250a5a81907aee4fb03283dd4be76063686`)
used Codex CLI 0.175.0 app-server, gpt-6.3-astra medium, Python 3.13.8,
macOS ARM64 and offline Docker unittest. Both wheels identify as 0.1.0a1.
A script drove text-only ephemeral chats, approvals and tests. The clock
starts at the warm goal and ends at common checks for the first two
experiments, at final reviewed delivery for the third. It includes provider
waits. Roster preparation, external blind assessment and human acceptance
are separate. No model turn was resent by the harness. Runs overlapped.
These are exploratory observations under the [measurement protocol](../measurements.md),
with deviations below. T007 stays open.

### Ten consecutive tasks on the same roster

The first block supplied one read-only public test per module. Direct
completed 10/10 in 40611 ms with five held-out checks per task and blind
approval. Both teams passed the first visible suite but stopped with
`incomplete-review` on task one at 11379 / 14400 ms respectively.
No final submission, no measured hidden result and nine unattempted tasks
per team. The exact reason for incomplete coverage is unknown.

A separate block used fresh threads, revised instructions and six visible
read-only tests per module for all three arms. Each reused its own threads
across ten independent tasks in fixed order. The three arms ran concurrently.
The direct arm had one author. Each team had one author and one reviewer.
The host checked the exact files and a blind assessor scored shuffled final
code. All arms passed 10/10. Six of 50 withheld assertions repeated visible
ones. All final sets also passed 50 distinct post-hoc examples per arm.
That extra suite caught nine of ten original stubs, missing the access stub.
The extra checks are outside the timed protocol.

| Warm sequence, milliseconds | Direct | Prior | Adaptive |
|---|---:|---:|---:|
| Separate setup | 176 | 10148 | 12803 |
| First output median / p90 | 1790 / 3654 | 3086 / 4143 | 3561 / 3890 |
| First proposal median / p90 | 2891.5 / 4175 | 4547.5 / 5139 | 5012 / 5700 |
| First test result median / p90 | 3281 / 4503 | 6540.5 / 7126 | 7977 / 8757 |
| Common checks median / p90 | 4168.5 / 5188 | 13089 / 33935 | 16873 / 34230 |
| Median outside Codex turns | 1190 | 6759.5 | 10285.5 |
| Sum through checks | 66788 | 176175 | 228697 |
| Working turns / provider retry notices | 10 / 1 | 20 / 2 | 22 / 2 |

Median matched adaptive deltas were +12795.5 ms versus direct and +4636.5
versus prior. For the seven pairs per comparison without retry notices
the respective deltas were +12215 and +3958 ms. Adaptive took the light
route eight times. Publication visibility and draft permissions got full
review. Only the permissions task required repair and re-review. Its final
version explicitly checked the string type. Earlier submission bytes were
not retained for this case. No extra defect credit was inferred.

### Parallel milestone

One fixed-order run (prior, adaptive, direct) per arm delivered fares,
stop normalization and seat validation with three overlapping authors.
Each Balanced team also used a separate reviewer across three tasks.
Adaptive selected the full route. All three groups passed three original
and 19 withheld checks, their submitted suites, three individual reversion
checks and blind assessment. No repairs or retry notices.

| Milliseconds | Direct | Prior | Adaptive |
|---|---:|---:|---:|
| Setup | 155 | 22689 | 15140 |
| Overlap of three author turns | 10823 | 8594 | 8758 |
| Goal through common checks | 20642 | 42334 | 46777 |
| Setup plus delivery | 20797 | 65023 | 61917 |

Overlap measures outstanding turns, not simultaneous server computation.
Adaptive saved 7549 ms preparing roles and took 4443 ms longer after startup.

### Seeded review and repair

Three rotated trios used the same four-file ranking change. All first
submissions activated the identical implementation. Two open tests passed,
six hidden probes failed, two controls passed. This time direct Codex also
used a separate reviewer with the structured review and repair instructions.
One unrelated preparation stopped on a preview assertion after two roster
turns before dispatch. The measured nine attempts used 36 work turns and
12 roster turns. Each initial review found all six mechanisms, requested
one repair and approved the result on re-review. Two blind assessments
agreed. All 54 findings reproduced with zero unsupported findings. All nine
repairs passed eight hidden checks and the same 3000 diagnostic inputs.
Each submitted suite passed against a reference and detected all six
defects reintroduced individually. These are repeated observations on one
fixture. The first handoff was fixed, so this measures review and repair.

| Milliseconds, three runs per arm | Direct | Prior | Adaptive |
|---|---:|---:|---:|
| First review returned, median / p90 | 20775 / 21458 | 25024 / 25198 | 31167 / 54528 |
| Reviewed delivery, median / p90 | 52188 / 55848 | 56822 / 81736 | 82368 / 106176 |
| Outside Codex turns, median | 858 | 11969 | 21137 |
| Provider retry notices | 0 | 1 | 2 |

Median matched delivery deltas were +26520 ms versus direct and +25546 ms
versus prior. Independent grading could overlap re-review and its completion
time was not recorded. The three-run nearest-rank p90 is the maximum.

### Timing controls and limits

The prior environment contained 398 Python bytecode files and the new
environment had none. Workers disabled bytecode writes. A separate local
control alternated eight pairs per condition on the same ten-group
`team chat --status` journal with byte-identical output. Median times in
ms were 350.46 / 700.77 (prior / adaptive) as installed, 913.52 / 913.36
with empty isolated caches and 352.24 / 349.62 with populated caches.
This is one CLI operation. No correction was applied to the live durations.
Outside-turn intervals include subprocesses, validation, Docker, the driver
and other waits. They do not measure CPU time. Equalize caches and alternate
isolated runs before attributing differences to adaptive routing. Human
minutes, user-visible time to value, cost and escaped defects remain unknown.
There is no general speed or quality claim. Individual anonymous timings
stay local.
