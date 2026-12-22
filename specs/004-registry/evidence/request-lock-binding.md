# Registry binding for local request runs

The local request preview uses the active Skill and Power generation for the current
registration and the selected private journal. It projects exact definition identities,
versions and digests from the verified dependency closure. Approval binds the projection
and both lock document digests. Receipts carry definition references and leave instructions
and resource bytes in the registry.

The integration suite verifies reuse across plans, Skill dependencies of Powers, isolation
across projects and journals, updates, revocation, tampered locks and missing or invalid
journal history. With no scoped history, retained package or lock files require reconciliation
before the request can be planned. Registry generation commits and request enqueue share the
project lock. The concurrency test verifies their order using two independent callers.
Checks preserve old receipts and flag stale input for fresh review.

Independent review confirmed the registration and journal scope, the unchanged request
format for fresh projects and the project lock boundary. The request remains a planned
handoff. Progressive context assembly, runtime activation and Spec Kit package binding
remain tracked in the canonical registry and runtime tasks.

## Reproduce the checks

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_request_registry_binding.py \
  tests/integration/test_local_request_runs.py \
  tests/integration/test_locked_skill_lifecycle.py \
  tests/integration/test_power_authoring.py \
  tests/integration/test_portable_registry_bundle.py
```

The selected suite passed 46 tests. On macOS ARM64, an isolated `uv tool install` from
the wheel registered a disposable project, installed a reviewed local Power with an
exact Skill dependency, and previewed, enqueued and checked a request that carried both
pins. The wheel SHA-256 was
`56e309dcd1d1474518529e1eb1854351750f760358724c03796fe52090b87d4b`.

On 2026-12-12, the full suite passed 1,083 tests without skips on macOS ARM64,
CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. Ruff lint and format, strict mypy and
the Sidecar schema check passed.

The base revision was `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This digest covers the
implementation and test bytes for the binding in the verified worktree.

```sh
shasum -a 256 src/alveo/registry/lifecycle.py src/alveo/orchestration/runs.py \
  tests/integration/test_request_registry_binding.py | shasum -a 256
# 9e02e85bde69b22d3c71d7e125c8876fa8c86bfc45710f4118815758500fb42b
```
