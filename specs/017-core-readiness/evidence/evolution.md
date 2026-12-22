# T023–T024 · Held-out evaluation and explicit recovery

2026-12-20 · macOS arm64 · Python 3.13.8 · synthetic projects and grader
observations, real local journals, policy validation and ephemeral signatures.

Two regressions failed before the change. A candidate lost on one task
but cleared the pooled minimum. The CLI still offered independent review.
The [comparator](../../../src/alveo/learning/evaluate.py) now checks each
independent fixture after validating all paired repetitions. Equal counts
make the signed sum equivalent to comparing means. A negative fixture delta
rejects the revision. The minimum overall gain and every mandatory assertion
remain separate gates. A single lower repeat with a higher task mean remains
visible. There is no change to previously signed history.

For 1.0.0 → 1.0.1, a score change from 100 to 90 and another from 100
to 200 produce a positive pooled delta of 45. The proposed revision was
rejected. Independent review requested a test starting with a live predecessor
selection. Its signed failing successor could neither advance nor be selected.
The original selection continued to resolve unchanged.

In the successful branch both versions received independent local approvals
and explicit same-owner selections. After signed rollback, the successor
was unavailable. Reopening the predecessor by its own pin returned the
original serialized procedure and digest. Both adoption records and the
earlier promotion history were preserved. Destination revocation then
blocked the old pin too. No automatic fallback, tool grant or real transfer
was exercised. Actual transfer remains under 009/T013.

The following run passed 107 tests. The final change to the test file moved
a lint suppression to the parameter it covers.

```sh
.venv/bin/pytest -q tests/contract/test_learning_evals.py tests/integration/test_{daily_learning,learning_promotion,learning_transfer,learning_discovery,recurring_practices,chat_learning,evolution_power_reuse,learning_practices}.py
```

| Input | SHA-256 |
|---|---|
| evaluate.py | 1520f1ac5bf916fdf73b7ecfeaa7ca6f9debd8e6d7c9af5ebeef645e1c09f9de |
| test_learning_evals.py | 3066cf3bf37bee1b555b4bd2147583d3eb40c0a3ab241b41d620dffbeaea63b5 |
| test_daily_learning.py | 6991699c1e438c7c43c56a6ca0f57ad963e0a417bee11aa24791608c23cc7cef |
| test_learning_transfer.py | 82ad8ad8c7d5224620b6380f948daea623aea03d5f6ab1318761526797d76e8e |
