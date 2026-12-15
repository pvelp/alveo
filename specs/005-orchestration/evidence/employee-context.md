# Per-worker context and assignment planning

2026-12-15 · macOS ARM64 · Python 3.13.8 · ADR-047

The new tests first reproduced a missed specialist pairing, missing
recommendations and a repeat prompt without a checkpoint. Review also
reproduced a stale thread snapshot rewinding a reservation and a checked
older turn overriding subsequent direct activity. The coordinator now
rejects known historical turns before reserving work. A checked older
turn cannot make a newer conversation clear.

```sh
.venv/bin/python -m pytest -q tests/integration/{test_specialist_wave,test_team_chat,test_coordinator,test_same_chat,test_chat_delivery,test_balanced}.py tests/contract/test_assignment_defaults.py
```

95 passed. Verified independent scope selection, matching a scarce
specialist, Russian task hints, manual overrides, clean and uncertain
checks, conflicting receipts, stale sources, separate reviewer checks
and draft selection. Reassignment carries current scope counts and the
fresh request in the same thread. An earlier reply, its receipt and the
private Markdown path stay out of the checkpoint. Preview produced no
new reservation. The approved synthetic operation matched the preview.

Host observations were local fixtures. There was no live message, model
memory measurement or new retry entitlement. The journal cannot establish
the current host status on its own.

Project regression run with local Chromium enabled on the same host
passed 3,274 tests with 87 skips. The focused run above also covers the
final scope-count checkpoint added after collection of the larger suite.
Ruff check and formatting passed. Mypy passed for 247 source files.
This is development evidence, not release qualification.
