# Vault discovery and protected-root verification

On 2026-12-12, a clean offline uv tool installation on macOS ARM64 found two
synthetic Vaults with Unicode and spaces in their paths. It reported each relative
to the explicit root. Wheel SHA-256
`7f80b3a20df86b2c56ee83da63a3300ceb7c640fc06a104ddeae809320483195`.

The CLI suite first failed on the missing option. The fixtures exercise multiple roots,
deterministic ordering, a nested Vault boundary, exclusions, fake and linked markers,
explicit root requirements, depth truncation and preserved user data. An instrumented
synthetic root verifies the scan stops before enumerating notes or opening settings.
Independent review of the shared discovery path identified a pre-existing exclusion
that compared only path spellings. Two negative fixtures failed before correction.
The shared directory check now verifies the opened directory identity before enumeration.
Ordinary and marker-only discovery both exercise the protected-root cases.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_vault_discovery.py tests/integration/test_discovery.py \
  tests/integration/test_canonical_adoption.py
```

All 23 focused checks passed. The pre-change full-suite run in the restricted environment
passed 1,079 tests and skipped four loopback HTTP tests. The final full suite with loopback available passed **1,091 tests** in 47.83 seconds with zero skips. The product-scoped Ruff checks,
strict typing across 129 modules and Sidecar schema comparison also passed. Running Ruff
format against the entire checkout additionally flagged the unchanged upstream Spec Kit
helper `.specify/scripts/bash/markdown_sections.py`. The shipped product format check
covers `src`, `tests` and `scripts`.

The installed test used the checkout's CPython 3.13.8 interpreter because the offline
cache contained its dependency wheels. The first unqualified interpreter selection lacked
cached compatible wheels. Use a disposable tool directory, build with `uv build --offline
--wheel` and install the wheel with `uv tool install --python .venv/bin/python --offline`.
Run the example in the [CLI guide](../../../docs/cli-guide.md#find-an-existing-obsidian-vault)
from the new tool directory.

The implementation and test bytes at base commit
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc` can be checked with:

```sh
shasum -a 256 src/alveo/bootstrap/discovery.py src/alveo/cli/__init__.py \
  tests/integration/test_vault_discovery.py | shasum -a 256
# da0313f04aebcdccac95f68331cf9d6a471e80150cc0235db357e2cb8b2ce29f
```
