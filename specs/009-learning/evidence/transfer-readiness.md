# T013 preparation and disposable project checks

Partial evidence for [T013](../tasks.md) and
[ADR-063](../../../docs/project/adr.md#adr-063--local-adoption-by-one-owner-of-two-projects).
The real project acceptance criterion remains open.

On 2026-12-18, local checkout over c701f804eca59e4d58c5ab3df12c2571ac9d81fc,
macOS ARM64, Python 3.13.8, SQLite 3.54.1, cryptography 51.0.1, pytest 9.2.0.
The implementation, focused tests and specification fingerprint was
`731a7d4b1075cb9d5db90ecbeeb7132cab98d28abe168d7da13bc513697f622f`.
Hash the sorted repository-relative paths below, each followed by one ASCII
space, its lowercase SHA-256 and LF, then SHA-256 the resulting UTF-8 bytes.

- `src/alveo/cli/{__init__,daily_learning,transfer_check}.py`
- `src/alveo/learning/resolution.py`
- `tests/integration/test_{daily_learning,learning_transfer}.py`
- `specs/009-learning/{spec,plan}.md`

## Offline regression

The first preflight test failed on the missing command. Both initial joint
approval cases failed on the unknown mode. After implementation the following
selection passed 164 tests. Ruff checks and formatting passed on all six
Python files. Mypy passed on 272 source files.

```bash
UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \\
  tests/contract/test_learning_evals.py \\
  tests/integration/test_{learning_transfer,learning_promotion,daily_learning,adopt_procedure,evolution_power_reuse,learning_delivery,learning_discovery,learning_sanitization,evolution_capture,locked_skill_lifecycle}.py
```

- Preflight reports setup issues without opening an event store, creating
  a directory, emitting keys or inferring trust. The two commands' different
  owner filenames remain distinct.
- Separate registered fixtures used SQLite journals, transient Ed25519
  keys, distinct promotion identities and synthetic evaluation receipts.
  One joint signature authorized only the exact source, destination and
  release in its own domain. Partial identity matches, changed pins,
  mixed signatures and replacement across modes failed.
- At the deadline a new adoption failed while the original selection
  remained readable. Lookup, replay and fresh preview failed after source
  rollback or revocation. No source event, task reference or permissions
  were recorded in the target selection. Repeating adoption was idempotent.
- A deterministic fixture applied the transferred state checks to frozen
  observations. It rejected always-changing and always-stationary output
  and accepted the expected pair. This demonstrates plumbing only. It
  measures neither real browser behavior nor agent performance.

## Operational boundary

No real candidate, signature, release, transfer or withdrawal was created.
Real proof requires an eligible verified source task, independent evaluation
and release, a reviewed owner decision for the pair, a destination check
and a separately signed withdrawal followed by denied reuse. Keep private
project evidence outside this repository.
