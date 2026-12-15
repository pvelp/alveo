# Resume and team planning verification

2026-12-15 · FR-005-023–025, FR-005-027–029 · T032–034, T036–038.
See the [coordinator guide](../../../docs/coordinator.md) and
[GitHub handoff checks](../../003-canon/evidence/github.md).

On macOS ARM64, Python 3.13.8 and pytest 9.2.0 the following local
selection passed all 87 cases without skips. Ruff 0.17.7 and mypy
2.4.1 also passed for the new command and provider modules.

```bash
.venv/bin/python -m pytest -q \
  tests/integration/{test_coordinator,test_github_link,test_team_chat,test_chat_team,test_chat_planning}.py \
  tests/contract/test_assignment_defaults.py
.venv/bin/ruff check src/alveo/cli/{coordinator,github}.py \
  src/alveo/orchestration/coordinator*.py src/alveo/providers/backlog/github.py \
  tests/integration/{test_coordinator,test_github_link}.py
.venv/bin/mypy src/alveo/cli/{coordinator,github}.py \
  src/alveo/orchestration/coordinator*.py src/alveo/providers/backlog/github.py
```

- T032 and T033 replayed a reservation, running turn, review, changed
  Markdown input and Guided and Balanced code proposals in disposable
  projects. Synthetic patch claims and receipts distinguished interruption
  from application. Regressions covered later ready work and a completed
  feature after a patch or text review. No patch was applied in these tests.
- T034 classified named files without opening them. Symlinks, mixed
  profiles, unsafe names and a misleading directory spelling produced
  no scope proposal. Automatic planning remains limited to new work.
- T036 checked the local CLI surface and packaged routing instructions.
  The output of `alveo start --guide` matched the packaged Skill byte for
  byte. The host interprets natural language. The fixtures exercised its
  underlying protocol without a live chat or model.
- T037 observed changed reports once, released the project lock while
  waiting, stopped on Ctrl-C and rejected a substituted store.
- T038 compared the suggested addition preview with the normal roster
  preview. It preserved the journal and denied outstanding calls, wrong
  coordinator identity, repeated roles and roles outside the legacy grant.

A later combined run passed all 23 coordinator checks, including six
additional cases for language-independent names in Rust, Go and Astro,
unsafe paths, credentials and tasks without source references. The extra
names never grant a file read or make an unsupported profile executable.
The installed documentation and project Skill checks also passed.

## Tested SHA-256 values

```text
37a5eb04c32d7299b6d3ed7e1416d53c5d4e5a2e7c3ed10eb0058a3639bc3f9a  specs/005-orchestration/spec.md
de5de291b31486cea5b318c869ef3869c56f5bd140ed6615cafc81cc69a5b1fd  src/alveo/catalog/skills/alveo/SKILL.md
11b9dc3d3ea7a39147e0e8e48c2e2481a670df2892885eb9236fc00f2e8bae76  src/alveo/cli/coordinator.py
b46c8fb3bac105de9ca0917c403fcc93ed8c86767c85b0c8e1267db36f9bf32a  src/alveo/orchestration/coordinator.py
ba9ecd7f1e7ab70167b10409a5e3abec91c6660bf6216ea9b62872d9d51fb467  src/alveo/orchestration/coordinator_planning.py
e2f34aa8823bbd3bc8771492920120dd7d689a74d5833eb60ca54121e06d1dee  tests/integration/test_coordinator.py
```

## Cross-feature regression on 2026-12-15

The full development run started before parallel edits finished. With the
existing Docker chat and browser stores, 3,247 tests passed, 15 skipped
and one failed in 1,069.77 seconds. The failure in
`test_optional_components_and_licenses_match_release_inputs` compared
the earlier wheel's Skill with an edited source Skill. That run does
not represent a clean full-suite pass on a single revision. Live surfaces,
Compose and provisioned environment checks remained outside this run.

A fresh build passed the release input check in the 177-case local
selection. After the final feedback rule change, an 86-case selection
including a new wheel passed without skips. The latter used the local
Astro qualification cache, Docker browser store and installed desktop
Chromium with opt-in settings from the linked evidence. The two
selections overlap. A final repeat of all nine release artifact checks,
three daily learning cases and two office unit tests passed 14/14.
Ruff lint, formatting, strict mypy and Git whitespace checks passed.

```bash
.venv/bin/python -m pytest -q -rs --tb=short \
  tests/contract/runtimes/test_{astro,visual_checks}.py \
  tests/acceptance/test_{release_artifacts,office_browser,astro_installed,visual_checks_installed}.py \
  tests/integration/test_{daily_learning,team_office,coordinator}.py tests/unit/test_office.py
```

See the [office](../../008-knowledge/evidence/office.md),
[visual checks](../../006-runtimes/evidence/visual-checks.md),
[Astro](../../006-runtimes/evidence/astro.md),
[application](accept.md) and
[Evolution](../../009-learning/evidence/daily-learning.md) results.
No live task dispatch, real project patch application or publication was exercised.
