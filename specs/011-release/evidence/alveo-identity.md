# ALVEO identity and migration evidence

## Verified identity

ALVEO expands to Agent Lifecycle, Verification, Evolution, and Orchestration. The distribution
is `alveo-cli`, the executable and Python package are `alveo`, and the default registration is
`.alveo/project.json`. The bundled namespace, Sidecar and MCP surfaces, completion and bootstrap
material use the new identity. The pinned development Spec Kit CLI remains at 1.5.0.

## Integrated verification

On 2026-12-11, **1,037 tests** passed without skips on macOS ARM64 with CPython 3.13.8,
SQLite 3.54.1 and uv 0.11.7. Ruff lint and format, strict mypy, the generated Sidecar
OpenAPI schema and both locked dependency declarations passed verification.

The wheel and source distribution each passed isolated `uv tool install`, `alveo --version`,
scoped command and authoring checks, project references, standalone ledger verification and
uninstall. The wheel contains exactly one console entry point and 167 source-matching package
files. Both READMEs and the license match their source bytes in the sdist.

| Local artifact | SHA-256 |
|---|---|
| `alveo_cli-0.1.0.dev0-py3-none-any.whl` | `a73c2cc7e0e1a1695dd62f9e62a9971a87a12dfa9c884c6ebfcfc926dba0d4d4` |
| `alveo_cli-0.1.0.dev0.tar.gz` | `c4750965077bbbded97b9a8f72ca166933306ab58a5ea8de7e3eda822e730055` |
| `sbom.cdx.json` | `da46d5125c7cedbe00042313baf127d77813d76661208d2876ca5d19686372b8` |

## Migration verification

`tests/integration/test_alveo_migration.py` verifies approval-bound migration, stale source and
changed native manifest refusal, idempotent retry, preservation of conflicting files and
legacy CSV input. A lone legacy native manifest stays canonical at its original path.

Independent review installed the [previously verified wheel](source-publication-preflight.md)
in a temporary uv tool environment. The original CLI registered a standalone project and
recorded a transaction. The new CLI migrated that registration, read the same SQLite finance
store and exported identical CSV records with the new header. Migration copies portable
settings. Registration-bound run state and approvals require separate reconciliation.

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the integrated
checks. [Identity decision](../../../docs/project/adr.md#adr-013--rename-the-pre-release-project-to-alveo)
