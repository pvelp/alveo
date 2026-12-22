# T011 · Power installation and local activation

[FR-004-009, FR-004-012 and FR-004-013](../spec.md) · [Plan](../plan.md)

The local owner preview compares requested permissions before and after an
install or update. The approval digest covers this comparison. Installation
grants no permissions. The synthetic update changes a requested component
read into a write while the granted list remains empty.

The trusted coordinator can bind a single local MCP status reader through
`PowerBroker`. The caller supplies the approved component and digest, server,
credential reference, read adapter, authenticated actor and current grant
resolver independently of package data. The operation checks the current
registration, retained resources, active generation, component declaration,
executor roster, expiry, exact target and all six policy layers. The broker
reports missing permissions. It cannot satisfy approval gates, dispatch
writes, invoke hooks or execute package code. It accepts a bounded JSON
object naming a target and returns only a matching target with an open or
closed status under a rechecked grant. Additional tools and real server
transports require independent qualification.

On 2026-12-12 the focused suite passed **55 tests**. The first run failed on
the missing permission comparison and activation module. Independent review
suggested checking a policy permit with an outstanding gate and withdrawal
while the grant resolver runs. The latter initially allowed one adapter read.
Resolving the grant before opening the current generation prevented that call.
Tests also covered changed resources, malformed inputs and outputs, grant
withdrawal during a call, another credential or server and altered target.
The local adapter fixture used synthetic bytes. No live server was contacted.

## Reproduce

macOS 26.6.2 ARM64, CPython 3.13.8, SQLite 3.54.1, Pydantic 2.14.4,
pytest 9.2.0. Ruff 0.17.7 lint and format and strict mypy 2.4.1 passed on
the affected modules. Working tree on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
.venv/bin/pytest -q tests/integration/test_{locked_skill_lifecycle,power_authoring,power_permission_boundary}.py \
  tests/contracts/test_{power_manifest,registry_resolution}.py --tb=short
shasum -a 256 specs/004-registry/{spec,plan}.md \
  src/alveo/{security/{activation,authority,policy},registry/{lifecycle,resolution,power_authoring,powers},domain/{roles,skills},config/models}.py \
  tests/integration/test_{locked_skill_lifecycle,power_authoring,power_permission_boundary}.py \
  tests/contracts/test_{power_manifest,registry_resolution}.py uv.lock | shasum -a 256
# 66bec3d60c53f88a9d31fb288eefad5a4b01178eabbd531f3aa1cd1f86ac0c80
```
