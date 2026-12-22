# Post-review recovery checks

[ADR-073](../../../docs/project/adr.md#adr-073--reopen-a-reviewed-proposal-on-verified-failure)
· [Regression tests](../../../tests/integration/test_post_review.py)

## SC-016-013

The original single-task reproduction stopped with `combined-failure` after
approval. In a newly authorized Balanced group the chat cycle now returns
a repair refresh. A fresh observation reserves the original author once.
The replacement requires a fresh test, independent review and integration.
The installed wheel test restarts the coordinator and rejects replay of
the same cursor. The zero-allowance and repeated-failure cases exhaust
the group. Historical grants, missing test counts and failures shared
between two tasks do not trigger automatic dispatch.

Independent review identified a stale integration worktree and an
inapplicable dispute option. Regression tests reproduced both issues.
The coordinator rechecks the failed checkout and permits disputes only
for actual requested changes.

## SC-016-014

A synthetic two-wave web milestone starts with an approved word counter.
A second module uses that counter to estimate reading time. A new check
reproduces a difference between precomposed and decomposed letters.
The check runs in the task's isolated snapshot. After failure the old
acceptance is unavailable. The replacement is tested with the pinned
regression, reviewed, and used to refresh the second module's input.
The child is retested and independently reviewed before integration.
The test stops with an unapplied patch.

The tests use temporary projects and synthetic chat replies. The default
suite injects deterministic runner results. For an offline Docker run,
set `ALVEO_WEB_STORE` to a prepared web cache and run
`pytest -q tests/integration/test_post_review.py -k unicode`.
This replaces only the runner fixture with the real web toolchain.
Host observations and approval replies remain fixtures.

Independent review covered attribution, replay, downstream ordering,
packet integrity and prompt bounds. The single-suite constraint prevents
another test file from accounting for a successful run. A second preview
of a completed identical probe is rejected. A three-wave fixture checks
that direct and automatic steps both wait for upstream review. Losing
the pinned regression packet blocks acceptance. A failed supplemental
test prevents approval even when ordinary checks pass. An uncertain
runner blocks the group.

## Verification

On 2026-12-20 the targeted macOS run passed 302 tests in 170.27 seconds,
including 18 post-review cases, the offline Docker web test and installation
of a temporary wheel with uv. It covered the assignment contract and these
integration modules in addition to the post-review cases: balanced, chat
acceptance, chat cycle, delivery, entry, coordinator decisions and waves,
foreground coordination, group advancement, local client, milestone delivery
and resume, same-chat recovery and team chat. No live chat credentials were
used in this run. Ruff checks and formatting passed on the nine changed
Python files. Strict mypy passed on 289 source files.

The final cases reject reopening an applied patch, respect zero remaining
repairs and reject an oversized augmented prompt during preview. Ordinary
and supplemental test counts are recorded separately at both test stages.
