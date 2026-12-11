# Local workflow routing, validation and run planning evidence

The local checks ran on macOS ARM64 with Python 3.13.8, SQLite 3.54.1 and the locked uv
environment. The full suite passed 291 tests, Ruff lint and format passed, and strict
mypy passed for 23 source files. A clean uv tool installation of the wheel loaded a
packaged workflow, registered a disposable Spec Kit project, and planned, enqueued,
replayed, checked and cancelled one run. Its canonical task file was preserved.

## Accepted tasks

- **T001 / FR-005-001.** Typed routing selects a minimum profile independently of the
  configured solo, fixed or elastic mode. Tests cover fast preference, high-risk
  escalation, denied or unknown policy, and a human review requirement for solo work.
  The CLI route preview reads the configured mode and direct categories from the manifest.
- **T002 / FR-005-002.** The versioned JSON compiler supports seven step kinds and nine
  packaged templates. It validates dependencies, conditions, bounds, retries and requested
  effects. Dependency order is deterministic. Retryable work steps require idempotency
  metadata. The catalog was present in the installed wheel and the compiled output retains
  the source digest. The compiler validates declarations before executor admission.

Independent review approved the scoped implementation after verification of retry
metadata, canonical task parsing, journal binding and cancellation during preflight.

## Related implementation evidence

The read-only Spec Kit task reader resolves the requested checkbox by ID and retains its
story marker. It parses the same bytes used for the task file digest and excludes commented
and fenced rows. Status writeback for 003/T010 remains open.

The local planning path for 005/T006 and T008 freezes references to constitution, spec, plan
and tasks, the registration hash, and the selected private journal. A changed input or
journal invalidates the reviewed digest. The journal stores an idempotent planned event
and an optional cancellation event. A later CLI process can read the original receipt.
Preflight detects stale inputs and rechecks cancellation before reporting current.
The run plan digest records an operator's review of those inputs. Effect approval,
execution leases, dispatch, recovery, canonical acceptance and wider package inputs retain
their own requirements in the canonical tasks.

```sh
uv run --locked pytest -q
uv run --locked ruff check scripts src tests
uv run --locked ruff format --check scripts src tests
uv run --locked mypy
uv build
```

[Orchestration tasks](../tasks.md) · [Provider tasks](../../003-canon/tasks.md)
