# Local SQLite execution-state verification

Date 2026-12-11. The application environment uses Python 3.13.8 with SQLite 3.54.1
on macOS ARM64. The journal is a library used in contract tests. Coordinator wiring and
backup/restore across external effects and artifact generations remain open in [tasks](../tasks.md).

- The SQLite backend gates concurrent WAL use on an upstream fixed version. The CLI
  reports the same linked-library check without opening a database.
- Scoped event append and replay survive reopening. Concurrent appenders preserve unique
  scope/sequence and idempotent request identity. A mismatched duplicate is rejected.
- Schema initialization rolls back on failure. Incompatible and foreign DBs preserve their
  state. The storage boundary requires a private owner-provisioned host-local directory.
- SQLite Online Backup includes committed WAL data and preserves schema identity. Snapshots
  publish without replacement. Existing destination files, recovery files and dangling links
  are preserved. Tests cover a competing publication and recovery file created during backup.

```sh
uv run --locked pytest -q tests/contract/test_local_storage.py
uv run --locked pytest -q
uv run --locked ruff check scripts src tests
uv run --locked ruff format --check scripts src tests
uv run --locked mypy
```

All 42 local-storage contract cases and 173 total tests passed. Ruff, format and strict
mypy passed. Independent review identified the orphan recovery-file case, which was fixed
and rechecked with regression tests. This is local implementation evidence.
