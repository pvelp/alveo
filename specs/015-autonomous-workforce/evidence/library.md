# Evolution comparisons and the local team library

## T012 · FR-015-012 and SC-015-012

The [private comparison](../../../docs/daily-learning.md#read-paired-results)
starts with a verified scheduler delivery and current source rights.
The test exercised a proposed 1.2.3 to 1.2.4 change, traced its review
reference and checked the journal head before and after the CLI preview.
Two held-out synthetic projects supplied four paired runs. One recovered
permission check was visible even with reversed assertion order. A
regression blocked recommendation despite a higher score. Mixing plan
digests suppressed the comparison. A separate disposable CLI run
recorded the exact candidate, used independent test keys for assessment,
grading, operator review and release, and verified a signed rollback of
the same digest. The preview never activates the candidate.

## T020 · FR-015-020 and SC-015-020

The [library](../../../docs/team-library.md) searches the installed
package without a project. All six pinned configurations completed preview,
approval, repeat installation and separately approved rollback in temporary
projects. Tests checked member and workflow provenance, the packaged
bootstrap Skill, empty grants and preservation of local instructions.
Changed roles, new Skill dependencies, a substituted setup roster,
a missing adoption pin, an incompatible registration, stale approval
and edits before rollback were rejected. The original managed bytes
were archived on successful rollback.

## Local verification

macOS 26.6.2 arm64, CPython 3.13.8, SQLite 3.54.1, pytest 9.2.0,
Ruff 0.17.7 and mypy 2.4.1. The initial focused runs failed on the
missing version comparison, library commands and preset checks.
The final regression run passed 113 tests in 29.43 seconds. One
installed-wheel check was deselected to keep this run within the
existing virtual environment. Ruff passed on eight files and mypy on
five production modules. No network, external account, model request
or deployment was used. This evidence covers local CLI behavior only.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/015-autonomous-workforce SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{team_library,competency_comparison,learning_delivery,learning_discovery,daily_learning,operator_review,learning_promotion,evolution_power_reuse,registry_commands,portable_team_catalog}.py tests/contract/test_learning_evals.py tests/contracts/test_power_catalog.py -k 'not test_installed_preview_matches_private_candidate_intake'
.venv/bin/ruff check src/alveo/{registry/catalog,cli/{registry,team_library},learning/{evaluate,improve}}.py tests/integration/test_{competency_comparison,learning_promotion,team_library}.py
.venv/bin/ruff format --check src/alveo/{registry/catalog,cli/{registry,team_library},learning/{evaluate,improve}}.py tests/integration/test_{competency_comparison,learning_promotion,team_library}.py
.venv/bin/mypy src/alveo/{registry/catalog,cli/{registry,team_library},learning/{evaluate,improve}}.py
```

### Reviewed working files (SHA-256)

```text
0b7ad980f173319dc91a10a0e53e169fde2fc4f0845f1441beda7e6fc4df284e  src/alveo/registry/catalog.py
b0cb964fee2dd1527242e6b701ea9c90e9a0fe562f497fef190d9f32b129296a  src/alveo/cli/registry.py
d2a0b796efae9f21fc476456fcf295d6e41c3266ae90645e746ad15a5bc7b301  src/alveo/cli/team_library.py
9b47f51948efa2a9134fbd329c84f492a73cc3638ffa82baea73014b2c0e6d54  src/alveo/learning/evaluate.py
ef03e19a2bf7d9d20d7b4afa19661b8218ab59ed25d4fe1444a554c33b7b5036  src/alveo/learning/improve.py
22eec199d3910532dfdafff89fef1af33803e02246513b7107d0c8551b531993  tests/integration/test_competency_comparison.py
3522a02008f4251f047358fdce6e96728f0be5a7726e1bb11ba71d9ee0ccf36c  tests/integration/test_learning_promotion.py
334fdf11189122d73f8fa53a187e81b2795135404349533ed3916f58e9e8ba83  tests/integration/test_team_library.py
dbdea5e5e3ae498d84fc7d5918c5cbf67b6bd85bd85e0fa31105de4663dc5473  specs/015-autonomous-workforce/spec.md
523de2a01af5adfed2660a32bb1717b658858a90ac1859a687833f93c6d4a883  specs/015-autonomous-workforce/plan.md
3e10275ba33949d32d23e53e5db204c572aad4899b05c649f88ab31cab8dcdd1  src/alveo/catalog/skills/alveo-bootstrap/SKILL.md
```
