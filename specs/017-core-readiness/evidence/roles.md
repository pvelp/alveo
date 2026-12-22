# T012 · Offline role evaluation

2026-12-20 · [FR-017-003 and SC-017-003](../spec.md) · 32 of 32 cases passed

The [harness](../../../tests/acceptance/test_role_evaluation.py) loads the shipped
software engineering team. Each row has four cases. A relevant brief must yield
the expected specialist and pinned practice list. An unrelated brief must prepare
only the lead and the other specialist. A mixed brief must retain both advisory
matches and the general guidance for each. The last case removes one capability
from synthetic observations and requires a specific denial from the runtime
preflight. The fixture checks tool requirements and mandatory checks against
fixed expectations. All previews stay inactive and grant no permissions.

| Catalog role | Relevant brief | Other specialist | Capability removed | Passed |
|---|---|---|---|---:|
| analyst | Prioritize draft visibility criteria | architect | approvals | 4/4 |
| architect | Plan recovery for mixed schema versions | backend | approvals | 4/4 |
| frontend | Support keyboard search and empty results | backend | shell | 4/4 |
| backend | Distinguish omitted and negative limits | analyst | shell | 4/4 |
| qa | Reproduce a skipped pagination test | frontend | shell | 4/4 |
| appsec | Assess an excessive write grant | devops | shell | 4/4 |
| devops | Plan a reversible platform rebuild | qa | approvals | 4/4 |
| quality-reviewer | Compare a diff and receipts against criteria | appsec | subagents | 4/4 |

This is a routing and compatibility baseline. Ambiguity is measured at the
advisory matching step. No host was contacted, no real grant was issued or revoked
and no model output was scored. The [role assessment](../../016-team-delivery/agent-plan.md)
requires independent scoring on withheld examples before any promotion.
T013–T020 retain ownership of specialty qualification.

## Reproduction

Darwin 25.6.0 arm64, Python 3.13.8, pytest 9.2.0 and Ruff 0.17.7.
The harness and adjacent regressions passed together (108 tests, 0.87 s).
Both Ruff checks passed.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
trial=tests/acceptance/test_role_evaluation.py
.venv/bin/pytest -p no:cacheprovider -q --tb=short "$trial" \
  tests/unit/test_start_team.py tests/orchestration/test_chat_routing.py \
  tests/contracts/test_superpowers_profile.py
.venv/bin/ruff check --no-cache "$trial"
.venv/bin/ruff format --check --no-cache "$trial"
```

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The following zsh command produced SHA-256
`e29f968877e94a221245da266766bed1ae87b8d49226b9126c284112a52cd5dc`.

```sh
shasum -a 256 tests/acceptance/test_role_evaluation.py \
  src/alveo/catalog/{agents,teams}/core.json \
  src/alveo/bootstrap/{start_team,team}.py \
  src/alveo/orchestration/chat_routing.py \
  src/alveo/providers/runtimes/profiles.py \
  src/alveo/registry/{catalog,superpowers}.py \
  src/alveo/registry/superpowers_assets/pins.json \
  specs/017-core-readiness/{spec,plan}.md \
  specs/016-team-delivery/agent-plan.md | shasum -a 256
```
