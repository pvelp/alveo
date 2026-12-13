# Registration backup and portable bundle recovery

FR-001-008 / SC-001-008, partial T008, 2026-12-12.

`alveo bootstrap backup --root ROOT --dry-run` identifies the reviewed registration
generation, private archive and content digest. Approval takes the project lock and rechecks
root, managed directory and source generation. The command publishes the exact bytes with
mode 0600 and a no-replace rename. The project remains active. A repeated approval recognizes
identical private archive bytes. A divergent destination or edited source raises a conflict.
`alveo project restore` accepts this archive or one created by detach and preserves existing
conflicting project files.

Portable export and import require a checkout-relative project root and reject non-local
canonical links. The bundle carries permitted settings and omits local descriptions and
credential references. The integration fixtures also check that restore rejects edited
noncanonical registration bytes even if an operator supplies their recomputed checksum.

## Verification

The public CLI tests initially failed for a missing backup command, host-specific roots accepted
by export and the bundle loader, and edited archives accepted under a new checksum. After the
changes, the lifecycle and legacy migration suites passed 17 tests. Ruff lint and format,
strict mypy for the changed product modules, and whitespace checks passed.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_project_lifecycle.py tests/integration/test_alveo_migration.py
```

On macOS ARM64, isolated `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` directories and the offline
dependency cache exercised real wheel replacement. The earlier wheel created a synthetic
registration. The updated wheel backed it up. After `uv tool uninstall alveo-cli`, the
command was gone and registration bytes were intact. Reinstalling the old wheel could
export that registration. Reinstalling the updated wheel, detaching, and restoring from the
backup returned identical bytes. Both wheels were development builds of `0.1.0.dev0`.
The original wheel had SHA-256 `7807924cd370d0725a14ee6e8bc20ae5716105d94089e093b7f4475b997f4f54`.
The backup-tested wheel had SHA-256 `b0f9c1dc2dd9af7c16ed796abb1b1639142407c43126f5b77596e695119b1f3e`.
The subsequent noncanonical-archive refusal is covered by the source suite.

The project backup covers registration only. Package-level upgrade and uninstall
orchestration with interruption recovery still require implementation and verification
before T008 can close.

The [subsequent T008 checks](local-recovery.md#t008) exercise reversible
offline package activation and uninstall in dedicated uv installations,
including retries after interrupted retirement and rollback.
