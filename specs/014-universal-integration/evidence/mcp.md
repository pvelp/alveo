# T001 · FR-014-001 / SC-014-001

On 2026-12-19 the isolated stdio fixture ran on Darwin arm64 with Python 3.13.8,
MCP SDK 2.3.0, protocol 2026-07-28 and pytest 9.2.0. The first run failed
because the CLI did not recognize the new option. After implementation all
10 tests passed in 5.95 seconds. Ruff 0.17.7 and mypy 2.4.1 passed.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/contract/sidecar/test_mcp.py
.venv/bin/ruff check src/alveo/server/mcp.py src/alveo/cli/sidecar.py tests/contract/sidecar/test_mcp.py
.venv/bin/mypy src/alveo/server/mcp.py src/alveo/cli/sidecar.py
```

Run `alveo sidecar mcp --config FILE --token-file FILE --workforce` with private
files to restrict the catalog. All three tools require tenant and project.
`project_status` and `project_blockers` also require a project-relative feature.
They report checklist counts and advisory forecast reasons at one seat,
including a truncation indicator and missing artifact count. They exclude live
activity and journal data. `team_templates` returns packaged template IDs.

The SDK tests cover default discovery, reader access, denied direct calls,
unchanged protocol requirements, cross-project denial, changed grant and
task inputs, and exact text and structured results. A separate middleware
test advances the clock to expiry before returning a result. No live client
installation or host acceptance is claimed.

## Working tree SHA-256

```
6b2a4a8a26bf391dd938859c1653159eb2c2dc3e3fbd4dd0a3811ea1e9eae86d  src/alveo/server/mcp.py
568fd386f72ea7a5afd66a4311ea3b149f8ec1ba93962e1128e54ae70186d305  src/alveo/cli/sidecar.py
91326c27f0dcf4f7ac36330620c2d3a75b1927f23d42662976d507819d1f83a7  tests/contract/sidecar/test_mcp.py
9be9ea74b1803aac5614159fdbdf6afebbbdab2612a2aea416bdc7b3ca6f31fd  specs/014-universal-integration/spec.md
a1d42df8a3653fc6bbc44fff144dc2b461596efc98c32f084dd84374293697d2  specs/014-universal-integration/plan.md
```
