# Packaged employee selection in a Workspace

Run `uv run --locked pytest -q tests/integration/test_workspace_employees.py`.
The CLI and private-store tests exercise binding, exact role digest export, scoped lookup,
removal, repeated approvals and a different runtime in each project. One employee can
occupy one slot in each project. Unknown roles, employees or departments, mismatched
digests, incompatible runtimes and duplicate slots for one employee fail review. A
removed employee revision can be restored with its original definition. Reusing the
same revision with changed content requires a new revision. History is local to the
approving Workspace. Portable exports carry the selected profile and pinned role.

Independent review found two regressions during implementation. A removed revision
could be redefined, and an unrelated changed role could block project lookup. Both
cases have regression tests, along with identical employee IDs in two Workspaces.

This first check covered owner selection with an empty grant set. The existing
Workspace export remains an owner operation for the entire manifest.
[Professional profile and authority checks](employee-profiles.md) cover the
subsequent T017 work on qualification, separation and assignment revocation.

A second independent review passed 55 focused tests and exercised stale approval,
same-named slots for different employees, and import into a new store with the original
directory offline. The published guide's two-project example also ran outside the
checkout after installing the wheel into a fresh private uv tool store.

## Owner selection by role and review author

On 2026-12-12 seven new CLI cases first failed because the selection options were
absent. After implementation the public CLI selected the sole local architect and
reported a missing local QA assignment even though another project had one.
Ambiguous roles required a named choice. A named employee with another role was
rejected. When projects assigned Alex to different slots and runtimes, naming Alex
as an author excluded both assignments from reviewer selection. The CLI blocked
unknown and malformed authors and handled multiple contributors together. The
selected assignment retained its project scope and empty permission list.

The competency check uses the packaged role ID, reviewed version and pinned content
digest. The operator supplies author references at lookup time. Verification of actual authorship
and independent acceptance belongs to the coordinator. Current assignments remain
subject to a separate access decision before any employee reads project content.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_workspace_employees.py \
  tests/integration/test_workspace_sources.py tests/integration/test_workspace_cli.py \
  tests/integration/test_workspace_binding.py tests/contracts/test_role_team_schema.py \
  tests/contract/test_registry_foundation.py
```

The focused suite passed 97 tests. Ruff and mypy passed on the changed modules.
An isolated offline wheel install reproduced the two-project guide example. After
adding a second architect, unqualified selection reported a tie, while excluding
the original project's author selected the peer. Independent review covered the
assignment filter, author resolution and CLI selection.
