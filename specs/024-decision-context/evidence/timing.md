# T004 · Local review scheduling

For [FR-024-004](../spec.md), median elapsed review time fell from **704 ms
to 356 ms** across five pairs. The two synthetic responses overlapped in
all five concurrent runs and in zero serial runs. All ten runs recorded
two `approve` verdicts and reached `patch` with the same two changes in
each pair. The owner preview left both source files untouched.

| Pair | Serial (ms) | Concurrent (ms) | Serial overlap (ms) | Concurrent overlap (ms) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 703.545 | 359.870 | 0 | 205.029 |
| 2 | 705.989 | 336.600 | 0 | 205.018 |
| 3 | 667.684 | 355.976 | 0 | 205.034 |
| 4 | 700.747 | 369.030 | 0 | 205.046 |
| 5 | 705.355 | 340.581 | 0 | 205.027 |

## Method and limits

The [integration test](../../../tests/integration/test_review_timing.py)
creates a fresh project and journal per run. Backend and architect propose
the same two disjoint edits to `app.py` and `other.py` in both arms. Only
`parallel_review` changes. The Balanced coordinator reserves the quality
reviewer twice in sequence or reserves the quality reviewer and QA together.

A two-worker local host runs responses concurrently only when the coordinator
reserves both calls together. Workers in each reservation meet at a barrier and each
sleeps for 200 ms. Overlap is the nonnegative intersection of the response
intervals from worker entry through wake-up. The host submits the replies
serially through the CLI. The test requires the intended reviewers, overlap
only in the parallel arm, matching recorded verdicts and identical combined
patch text. It sets no speed threshold.

The monotonic timer runs from the first review roster lookup through the
second recorded reply. It includes local CLI, journal and refresh costs.
Project setup, both proposal checks and final integration are outside the
timer. The fixture supplies passing test-runner responses for both proposals
and the combined patch. Serial ran first in every pair, so cache and host
load can affect the difference. This measures coordinator scheduling with
a synthetic host. No live model or network calls were made.

## Reproduction

Run from the repository root on the measured working tree. Each invocation
runs one pair.

```sh
for trial in 1 2 3 4 5; do
  PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
    .venv/bin/python -m pytest -p no:cacheprovider -qs tests/integration/test_review_timing.py
done
```

Measured 2026-12-21 on macOS 26.6.2 arm64, Python 3.13.8, pytest 9.2.0
and Git 2.50.1. The working tree includes changes beyond
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. SHA-256 identifiers for the
measured test, requirement and scheduling code follow.

```text
e1a937e58976414d8f67c662571b3af223cdf91a99bd235182b020b149ae875b  tests/integration/test_review_timing.py
c2465a78a53a8ec5f351763d3246b5dabff8df6dc80439198db4fc28244f89fd  specs/024-decision-context/spec.md
290f9656014f912ec3c0410b77c0135fc59e195a1e7c19ad82098944dbcddaf5  src/alveo/orchestration/chat_cycle.py
a8734d3e62672d018b161c4112f9e4861633e0d27c613e8d08cc2d76915ec366  src/alveo/orchestration/group_advance.py
d9cec7b726faf99f406410d67dffe8e4a4dcf8f6606d1a8bc164b6c5fc9d83de  src/alveo/orchestration/review_wave.py
```
