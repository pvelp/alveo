# Trusted registry sources and lock transactions

On 2026-12-12, a disposable registered project installed a signed Skill from a real
Dulwich checkout through the CLI. The catalog declared the exact revision and archive
SHA-256. The install used a separately supplied trust policy and public key. An
incorrect tree, a changed catalog, or altered tracked archive prevented installation.
The approved generation produced both lock documents. Revoking the archive removed
the active Skill and denied fresh installation and rollback to the old generation.

A separate catalog exercise verified project visibility, name search, exact version
selection, duplicate records, path containment, source kind and archive identity. The
ordinary local-bundle workflow exercised approval-bound updates, stable lock bytes,
missing members, signature failure, interrupted staging, stale plans, historical replay
and removal. A preview compares the proposed generation with its exact predecessor.
Before/after pins include the archive, resolved dependencies and trust policy digests.

The checkout transport reads ordinary SHA-1 Git indexes v2/v3 with bounded Dulwich
parsing and verifies each selected regular file against the reconstructed tree. It does
not fetch a branch or run Git hooks. Catalog SHA-256 and bundle signature checks apply
alongside the Git tree check. Active-run admission and promotion from an independent
learning project have their own acceptance tasks, 004/T016 and 009/T005–T007. Installing
a generation grants no execution privileges.

## Reproduce

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_locked_skill_lifecycle.py tests/contracts/test_registry_resolution.py \
  tests/integration/test_request_registry_binding.py tests/integration/test_power_authoring.py \
  tests/integration/test_portable_registry_bundle.py
```

All 47 tests passed on macOS ARM64, Python 3.13.8, SQLite 3.54.1, Dulwich 1.2.21
and cryptography 51.0.1. Independent review covered preview preimages, signature and
source binding, file bounds and approval revalidation.

The compatibility check used the unmodified source and fixture from commit
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` to install a local Skill into a new private
registry. The current implementation reopened that registry, verified the retained
content and both projected locks, and replayed the exact same receipt.

```sh
shasum -a 256 src/alveo/registry/lifecycle.py src/alveo/registry/resolution.py \
  src/alveo/cli/registry_locks.py tests/integration/test_locked_skill_lifecycle.py | shasum -a 256
# 48a0a3bc8671c184e37471aa3498ad089f1670f051dd68fbcafbdb5dfd319077
```
