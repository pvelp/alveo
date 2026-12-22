# Adaptive execution verification

[Spec](../spec.md) · [Plan](../plan.md) · [Tasks](../tasks.md)

## Before approval

Pre-implementation consistency check on 2026-12-21 with Spec Kit 1.5.0
and the explicit 020 directory. Four requirements map to four tasks.
T004 requires all three delivery changes. Constitution III, IV and
Governance gated new author turns, grant expansion and additional execution
until the operator approved [ADR-078](../../../docs/project/adr.md#adr-078--adaptive-authorship-and-bounded-follow-up).
The preparatory changes left the accepted command, event and startup
schemas identical to the installed 019 control. No new grants were used.

## T001 · Initial recommendation

Run `tests/integration/test_adaptive_execution.py`. Only a light assignment
with one editable source file and one read-only test qualifies. The classifier
excludes conventional test helpers, including test directories and
`*_test.py`. At this stage the bound worker remained the recipient. The original 019
sequence gives eight eligible assignments. The existing risk heuristic
keeps tasks 4 and 8 on the full path. This is a static estimate.

## T002 · Journal and repair preflight

Run `tests/integration/test_repair_chains.py`. A fork, excess reservation,
orphan link, grant-bearing repair, changed recipient and changed scope
must fail during replay. Recovering a group does not renew its allowance.
Regression gates follow the repair chain, including prompt size checks
before accepting an objection with inherited evidence. The test for
outgoing size simulates an available slot without making a reservation.
The enforced maximum at this stage was one.

## T003 · Sampling and grading

Run `tests/contract/runtimes/test_mutations.py`. Deterministically sample
up to three changed Python expressions, preserving UTF-8 bytes outside
one infix operator. Skip test modules, unchanged expressions and ambiguous
sites. A reported failure alone cannot distinguish assertion failure from
an import error or a skip. Require explicit assertion evidence for a kill.
Different counts remain inconclusive. The sampler found 18 candidate
sites across the nine prior repaired submissions. No site appeared in
the original import-only handoff. No mutations executed. Sampling does
not guarantee coverage of stale field replacements.

## T004 · Matched comparison protocol and control preflight

Reuse [019 inputs and grading](../../019-delivery-performance/evidence/verification.md#t010-observations).
Use direct Codex, the installed 019 wheel and a frozen 020 wheel on the same
host. Use foreground sessions for both ALVEO builds. Keep the same model,
reasoning effort, tools disabled, offline Docker, source and test permissions,
hidden tests and blind rubric. No production code, identities or prompts
belong in published evidence. Use no other benchmark during timed runs.

1. Ten sequential tasks on one prepared team in each arm, direct then 019
   then 020. Measure setup, time to first output, total elapsed including
   stops, and paired time to verified completion. Report actual authors.
2. Three independent changes in parallel per arm, 020 then direct then 019.
   Measure overlap, warm duration, setup, integration and regression checks.
3. Six seeded defects in four files. Rotate three trios, 020/direct/019,
   direct/019/020, 019/020/direct. Record initial diagnoses, false positives,
   test sensitivity, actual repairs and timing to delivery or stop separately.
   Preserve the first-round output for a one-repair comparison. Label the
   extra opportunity in 020. Do not attribute its effect to model quality.

Control wheel SHA-256 `9c728933c6501aa62f1ce3aaa79cbd10518bb3a82896237ca5dd4ca30ebf03b6`.
The four distribution checksums passed before offline installation. Local
Docker preflight on that control confirmed all ten seeds fail their six
visible and five held-out tests as suites. The parallel seed passed the
three visible tests and failed the 19 hidden tests as a suite. The reference
passed both suites and each of three reversions failed the hidden suite.
The controlled activation passed two public tests and failed exactly six
of eight hidden checks. This preflight includes no fresh model trials or performance conclusions.

## Local verification record

During development 454 tests passed across the chat, milestone, recovery,
public surface and mutation suites. Independent code review identified
four issues. Regression tests failed before each correction and passed
afterwards. The cases cover oversized inherited evidence, test helpers,
ambiguous test failures, and malformed repair ancestry. The final focused
run passed 40 tests including the public compatibility inventory.
Ruff checked and verified formatting of 665 files. Mypy passed on 294
source files. Full CI, hosted providers and release qualification are
outside these checks.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/020-adaptive-execution
export SPECIFY_FEATURE_NO_PERSIST=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/integration/test_adaptive_execution.py tests/integration/test_repair_chains.py \
  tests/contract/runtimes/test_mutations.py tests/contract/test_public_surfaces.py
```

After all review fixes the wider retest passed 240 tests in 98.11 seconds.
This overlaps both preceding runs. Do not add the counts. The local
comparison preparation also checked byte equality against 019 of the
eleven fixture, rubric and supplementary files, all three host adapters
and the parallel scenario definitions up to the transport function.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/integration/test_{repair_chains,adaptive_execution,balanced,post_review,chat_delivery,chat_accept,group_advance,trivial_delivery}.py \
  tests/contract/test_public_surfaces.py tests/contract/runtimes/test_{mutations,chat_code,code_contract}.py
```

## Approved delivery changes

The operator approved ADR-078 on 2026-12-21. The opt-in fields and
compatibility boundary are described in [public interfaces](../../../docs/public-interfaces.md#adaptive-execution).
Compared generated schemas with the installed 019 control before updating
the two chat fingerprints and startup fingerprint. No existing required
field changed. The only modified existing constraint is the upper bound
of two on a recorded repair allowance. The command adds three optional
fields and startup adds one. Old group records keep their original limits.
The event adds optional grant and mutation evidence fields plus the
MutationProbe and Operator definitions. CLI, cycle, manifests and HTTP
fingerprints are unchanged.

### T001 · Author and reviewer isolation

`tests/integration/test_coordinator_author.py` exercises the CLI with
synthetic host receipts. It includes a real temporary journal, worktrees,
simulated checks, rejection of stale approval, spoofed author and self-review,
a repair in the original host, separate review and owner preview. Review
found attribution and resume issues. Added regression tests for initial role
guidance, worker metrics and waiting for an observed coordinator author.
This requires a host that can actually confine the author turn.

### T002 · Bounded retries

`tests/integration/test_repair_chains.py` and `test_start.py` cover
project ceilings, grant digest changes, exhausted and repeated attempts,
distinct corrections, inherited regression evidence and final acceptance
preview. Independent review caught an incorrect intervention after two
distinct failed proposals. The resume test verifies that the last
authorized repair can proceed and exhaustion restores the intervention.

### T003 · Probe evidence

`tests/integration/test_mutation_delivery.py` checks profile drift, receipt
and site validation, failed execution, unsupported edits and unmodified
integration. Final acceptance also rejects a changed runner identity.
`tests/contract/runtimes/test_mutation_runner.py` ran on the cached Docker
image without network. Three baseline tests passed. A comparison mutation
was killed, an arithmetic change survived and a division error was
inconclusive. The normal runner digest was unchanged.

### T004 · Frozen inputs

The local 020 Core wheel SHA-256 is
`6342afb7a09a5588b440397ba9fa333e438049204eda7ee410663c1aebfe61a1`.
All 377 packaged ALVEO files matched the workspace. Both installed wheels
had identical dependency versions, Python 3.13.8 and SQLite 3.54.1. The
private comparison manifest SHA-256 is
`8ee34afe6ec6b8af9c5902e4ed05f3e2f0cd0bb15c71e4ddd84b6251be5fe5d3`.
Both preflights passed. Development identifiers 019 and 020 denote
feature snapshots of the same package version.

### Final local checks

After correcting the review findings 223 tests passed in 104.46 seconds.
Ruff passed lint and formatting checks across 668 files. Mypy passed on
294 source files. No omitted test in this selection. This is a focused
regression run and does not qualify a release.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/integration/test_{coordinator_author,adaptive_execution,repair_chains,mutation_delivery,start,chat_session,worker_quality,foreground_coordinator,chat_cycle,trivial_delivery,group_advance,balanced,post_review}.py \
  tests/contract/test_public_surfaces.py tests/contract/runtimes/test_mutat*.py tests/contracts/test_agent_skills_format.py
```

## T004 observations

Codex CLI 0.175.0, gpt-6.3-astra medium, local ephemeral read-only
sessions with tools disabled. The original host and model harness ran
synthetic tasks. Independent grading used a separate blinded agent.
This is a small comparison of particular runs, without production data,
human acceptance time, cost measurements or a release claim.

### Ten tasks on one roster

| Observed ms unless stated | Direct | 019 | 020 |
|---|---:|---:|---:|
| Setup once | 687 | 8300 | 8687 |
| First output, median | 2099 | 1957 | 1960 |
| First proposal, median | 3408 | 3659 | 3405 |
| First suite, median | 3737 | 4378 | 4139 |
| Verified completion, median | 4342.5 | 8204 | 8384 |
| Outside model turns, median | 925.5 | 2600 | 2605 |
| Total excluding setup, including stops | 43565 | 81712 | 85441 |
| Accepted by the study rubric | 10/10 | 9/10 | 9/10 |
| Model turns excluding setup | 10 | 20 | 20 |

Medians use completed cases. All 28 submitted solutions passed six public
and five hidden cases each and blind inspection. The 020 coordinator
authored eight changes. The worker handled publishing and draft access.
Both ALVEO reviewers stopped the draft access task with incomplete review.
Their authors submitted the same file contents as direct. The common
grading step did not receive these stopped candidates. No extra edit was
allowed to the immutable test suite. On nine matched completions the median
020 difference was +517 ms against 019 (three faster) and +4438 ms against
direct (none faster). No retry notices. Moving authorship did not remove a
model turn. No observed end-to-end speedup in this sequence.

### Three parallel changes

One run per arm. Three authors worked on independent rail modules. Each
Balanced arm also used three reviews, with the original worker routing.
No mutation checks or extra repair permissions in this control.

| Observed ms | Direct | 019 | 020 |
|---|---:|---:|---:|
| Setup | 790 | 14080 | 11581 |
| First author reply | 9674 | 11012 | 9205 |
| Author request overlap | 9668 | 10425 | 8683 |
| Prepared team to final checks | 18944 | 28287 | 28427 |
| Including setup | 19734 | 42367 | 40008 |

All three sets passed three public and 19 hidden tests, failed the three
individual reversion checks as expected, and passed independent blind
inspection. Submitted suites passed 19, 19 and 20 tests respectively.
No retry notices. 020 saved 2359 ms including setup versus 019 but took
140 ms longer once prepared. The overlap is time with concurrent requests,
not evidence of server-side scheduling.

### Seeded review and repair

Three rotated trios completed all nine controlled activations. Independent
blind inspection of the nine initial reviews and repairs credited all six
defects in every case and found no unsupported finding. Each repaired
submission passed the public tests, submitted tests, eight held-out checks
and 3000 fixed supplementary cases. All nine suites failed on the seed,
passed on the reference and detected each of six individual reversions.

| Observed ms unless stated | Direct | 019 | 020 |
|---|---:|---:|---:|
| Initial review, median | 20199 | 23669 | 25494 |
| Delivery, median | 48244 | 55037 | 58804 |
| Delivery, maximum | 51831 | 55329 | 103145 |
| Outside model turns, median | 807 | 3539 | 4274 |
| Defects identified | 18/18 | 18/18 | 18/18 |
| Approved after one correction | 3/3 | 3/3 | 2/3 |
| Delivered | 3/3 | 3/3 | 3/3 |
| Suites catching obsolete score | 3/3 | 0/3 | 2/3 |
| Suites catching obsolete club | 2/3 | 0/3 | 2/3 |

The last two diagnostics reintroduced additional mistakes independently.
All solutions behaved correctly on the extra challenge. Two direct and
two 020 suites identified both variants. No 019 suite did. This diagnostic
did not determine acceptance. In 020 run one the first repair already
passed all original gates except reviewer approval. Its tests missed both
additional variants. After the reviewer requested more coverage, only
`test_roster.py` changed. The new suite identified both. The extra time
from the second review reply to delivery was 33784 ms. This was the only
second correction. The other two 020 runs finished in 57077 and 58804 ms.

The online sampler found no site in the initial import-only changes.
Across four corrected proposals six of eight sampled changes produced
matching-count assertion failures, two were inconclusive and none survived.
The human-readable concern about stale fields came from model review.
These probes cannot establish complete coverage. Preserve separate checks
for behavior and report limitations alongside any mutation counts.

### Interpretation

All 15 scheduled arms completed without a harness retry. The two
incomplete reviews remain failures in the sequence. No source was applied
to a real project. The manifest matched before and after the experiment.
Independent static assessment used blinded packs, with the final review
pack SHA-256 `8c6f73ef6304c8f0dbf78bae697ff7770d4ecb97aa9353a11efdde0de1f4e7c6`.
The private local report and eight-file anonymous data archive separate
setup, model turns, acceptance and supplemental diagnostics.

The extra repair completed one otherwise stopped review. It had a material
time cost. No overall speed benefit was demonstrated against direct Codex.
The first two scenarios ran once per arm in a fixed order. Only the last
scenario rotated the order, repeatedly using the same fixture. These
observations cannot establish differences across projects or isolate
causal effects of the new options. Retain the opt-in policy.
