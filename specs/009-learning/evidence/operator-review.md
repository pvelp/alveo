# Operator review verification

[T016](../tasks.md) covers FR-009-013 and SC-009-013 under
[ADR-065](../../../docs/project/adr.md#adr-065--operator-signature-on-the-final-evolution-review).
On 2026-12-18 the local working tree over c701f804eca59e4d58c5ab3df12c2571ac9d81fc
had candidate digest `e83ff5e0748d450a37669e508e914314fdcb3287ea5817b0d894ef928ced3c83`
during the final run and before the task status change. macOS ARM64,
CPython 3.13.8, SQLite 3.54.1, pytest 9.2.0 and cryptography 51.0.1.

Initial tests rejected the unknown review mode and failed on the missing
assessment transition. The first broader run hit a sandbox denial on the
existing uv cache during temporary installation. The same selection with
local cache access passed all 188 tests without skips. Ruff lint and
format passed for eight Python files. Mypy passed on 273 source files.

```bash
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_{operator_review,chat_learning,learning_promotion,learning_sanitization,learning_delivery,learning_discovery,evolution_capture,learning_transfer,daily_learning,adopt_procedure,evolution_power_reuse,experience}.py tests/contract/test_learning_evals.py
```

- [Operator protocol](../../../tests/integration/test_operator_review.py)
  verifies the exact legacy signing bytes, separated domains, denial of
  service signatures on final review, failed grading, expired decisions,
  evidence substitution, mixed lifecycle histories and withdrawal.
- [Chat intake](../../../tests/integration/test_chat_learning.py) and the
  [CLI promotion helper](../../../tests/integration/test_learning_promotion.py)
  exercise both signing protocols through a temporary source and recipient.
  The summary's decoded signing bytes match the canonical review command.
  The operator decision alone leaves the version inactive. A release service
  signature and a separate transfer signature are required. Revocation
  blocks subsequent resolution.
- [Power reuse](../../../tests/integration/test_evolution_power_reuse.py)
  checks both modes with a pinned dependency, missing and revoked
  dependencies and preservation of existing locks.

Disposable keys and synthetic grade observations verify local behavior.
No actual user's key, live service, publication or real adoption was used.
[Operator instructions](../../../docs/daily-learning.md#sign-the-final-review-as-the-alveo-operator)
apply to new templates. Do not edit the authority of an existing release.
