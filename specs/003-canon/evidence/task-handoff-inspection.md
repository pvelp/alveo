# T010 canonical task handoff inspection

`alveo tasks inspect <handoff-id> --root <project> --store <journal> --json` compares the recorded proposal with the current task file. Exit 0 reports a ready proposal or an observed postimage. Exit 1 reports a stale proposal and an actionable reason. Exit 2 covers an unknown handoff or a failure to inspect the project or journal.

| Stale reason | Observation |
| --- | --- |
| `source-changed` | The current task document has a different digest. |
| `source-unavailable` | The source is missing, is a link or directory, or cannot be read within the file limits. |
| `verification-required` | The accepted task requires the trusted coordinator's current verification proof. |
| `revalidation-failed` | The recorded proposal, package, evidence, coordinator or journal revision failed revalidation. |

On 2026-12-12, 22 tests passed in `tests/integration/test_canonical_task_updates.py`. The tests use temporary registered projects and the real SQLite coordinator. Cases cover removal, replacement by a symlink or directory, an edit during revalidation, an omitted proof, and a supplied proof whose evidence has changed. Ruff lint and format checks passed for the two changed modules and the test file. Mypy passed for both modules.

```sh
uv run --locked --offline pytest -q tests/integration/test_canonical_task_updates.py
```

A local editor can save a new revision between an ALVEO digest check and a filesystem rename. The coordinator therefore stages the reviewed byte edit for the owner. [Existing publication and concurrency evidence](../../011-release/evidence/guarded-work-and-intake.md)

## Conditional branch publication

For FR-003-011, the trusted coordinator can now call
`preview_task_branch` and `apply_task_branch` in
`src/alveo/providers/specs/task_branch.py` with a published handoff. Only use
this path when the owner designates an existing branch as the sole canonical
source. The trusted host supplies the authenticated coordinator and human approver
and the exact approved preview digest. The checkout serves as a revision-bound
input. Refresh it from the canonical branch before planning subsequent work.

This profile supports an owner-controlled private local bare Git repository
(format 0, direct loose branch ref, simple branch name) with Git writers honoring
the standard ref lock. Keep repository contents and ancestors outside worker
control. The provider uses Dulwich, invokes no Git commands or hooks, and never
pushes or replaces an editor file. A lost receipt can be recovered against the
exact published commit and blob. A missing object, an ambiguous pending intent or
a divergent branch requires reconciliation. No branch replay follows a rollback.

Local verification on Darwin arm64, CPython 3.13.8, SQLite 3.54.1, Dulwich 1.2.21,
pytest 9.2.0, 2026-12-12 used temporary real repositories and the SQLite scheduler.

```sh
.venv/bin/pytest -q tests/integration/test_canonical_task_updates.py tests/orchestration/test_integrated_acceptance.py
```

All 55 cases passed, including 33 task update cases. A tree diff confirmed exactly
one changed path and one changed byte with BOM, CRLF, annotations, custom prose,
example fences, parallel and story markers preserved. Separate tests exercised
competing commits, concurrent applications, a held Git lock, symbolic redirects,
owner edits during intent creation, stale proof, incorrect actors, unpublished
canonical inputs, lost receipt, missing commit and rollback. Independent review identified a loose-object collision risk.
Regression tests confirmed rejection of an incorrect pre-existing object, a linked
object and a redirected object directory before the Git branch changed. Ruff lint and format
checks passed on the provider and test file. Mypy passed on the provider.

| Input | SHA-256 |
| --- | --- |
| spec.md | `50203ca318b5d10347824ba345413a54f4a71d83608569091f5bfbefdde41020` |
| task_updates.py | `44319176d4769fb90e5ee301355316e30934ef89d84d6bdccb7b6f569b4c51ad` |
| task_branch.py | `d6531b0282bc5c7226fcd7763e69d01b0debea35657194a5f8c5567e8519a201` |
| test_canonical_task_updates.py | `95576a024f87fd0c0ed78e7a9061bdf45a4e3839850b48e29765488b996ac432` |
