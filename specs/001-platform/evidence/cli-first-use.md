# First-use CLI verification

## Command discovery

Root help shows the common setup, project and run commands before the specialized
command groups. Run help separates work package tools from run planning and journal
operations. The subprocess tests exercise the help from outside the repository and
confirm that the existing command names remain discoverable.

An isolated macOS ARM64 `uv tool install` from the ALVEO wheel displayed the grouped
help and completed the short setup preview in a disposable software project. The
preview selected the starter team without creating an ALVEO registration or a Spec Kit
directory. The wheel SHA-256 was
`ee0d74c7452ef99bb980a9e9b3be3f5925b47469ac24b73cdb7773c30f56294f`.
The full supported-platform matrix still belongs to the portable installation task.

## Setup defaults

The `defaults` shortcut writes the remaining unanswered options as one ordinary
checkpoint after provider selection. Tests compare its plan with the question-by-question
path, resume it non-interactively and reject a stale concurrent update. A saved nondefault
answer survives the shortcut after revisiting earlier prompts.

The `starter` shortcut selects the packaged software engineering team. It reuses the
registered specification provider, uses a single detected provider on first setup or
continues with no provider. It asks for a choice when discovery is incomplete or ambiguous.
Tests compare its plan against the same manifest from CI. The preview includes exact role
versions and digests, and distinguishes template policy and limits from the settings in
the manifest. A catalog change after preview blocks apply and leaves the project
unregistered. The preview reports declared Skill references and grants no permissions.

This evidence covers first-use selection and registration. The [advanced form](#advanced-setup)
adds budget and automation input coverage. Resolving and activating approved Skills for actual
work remains with the [registry and context tasks](../../004-registry/tasks.md).

## Reproduce the checks

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_setup_parity.py tests/integration/test_setup_manifest.py \
  tests/integration/test_uv_install.py tests/integration/test_discovery.py \
  tests/integration/test_canonical_adoption.py
```

On 2026-12-12, 52 focused tests passed on macOS ARM64, CPython 3.13.8, SQLite 3.54.1
and uv 0.11.7. The full suite with local loopback available passed 1,068 tests without
skips. Ruff lint and format, strict mypy and the Sidecar schema check passed.

The base revision was `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This digest covers the
changed first-use implementation and tests in the verified worktree.

```sh
shasum -a 256 src/alveo/bootstrap/discovery.py \
  src/alveo/bootstrap/project.py src/alveo/bootstrap/team.py src/alveo/bootstrap/wizard.py \
  src/alveo/cli/__init__.py src/alveo/cli/runs.py src/alveo/cli/wizard.py \
  tests/integration/test_setup_parity.py tests/integration/test_uv_install.py | shasum -a 256
# b78fbc5005ecdf36e475a9d18afa6493d32dbcbdc9978407e0233056be3ba1cb
```

## Advanced setup

On 2026-12-12, 136 focused tests passed on macOS ARM64, Python 3.13.8, SQLite 3.54.1
and uv 0.11.7. The initial failing cases demonstrated the missing wizard option and
manifest field. A subsequent test showed package planning accepted a bound above
the new project ceiling. Role and team previews initially rejected CI preview flags.
All five regressions now pass. Ruff, formatting, strict typing and Sidecar schema
verification passed. Independent review covered wizard state, registration, budget
checks and the package enforcement path.

```sh
uv run --locked --extra sidecar --extra mcp --extra registry --offline pytest -q \
  tests/integration/test_setup_parity.py tests/integration/test_setup_manifest.py \
  tests/contract/test_schema.py tests/contract/test_ai_bootstrap.py \
  tests/integration/test_project_lifecycle.py tests/orchestration/test_budget_accounting.py \
  tests/orchestration/test_package_staleness.py tests/orchestration/test_schedule_budget.py
```

A fresh `uv tool install` of the local wheel in an isolated offline store exercised
`setup --advanced --session`, `attach --resume`, `init --approve-plan` and `export`
outside the checkout. The resumed preview matched the first preview. The registration
retained the packaged starter, Codex headless preference, 3 steps, 5,000 tokens, zero
cost micros and 60,000 milliseconds per attempt. The wheel SHA-256 was
`b815e88f53a26d0275285e0f179ca879d97695ebcc58da2ea590a10b5ef3463c`.

The tests cover private checkpoint interruption, suppression of rejected credentials,
revision and stale approval, resume across wizard entry points and agreement with
the agent draft and CI compiler. With an explicit runtime the advanced form asks
for an automation preference. A runtime change clears the prior mode. Without a
runtime the wizard skips this question. No selection grants runtime access.
Configured budget metrics require a known package bound within the approved ceiling.
The project ceiling applies to each attempt. The existing scheduler accounts for
cumulative reservations and usage separately.

The tested checkout was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
Reproduce the reviewed source and specification digest with

```sh
shasum -a 256 specs/001-platform/spec.md src/alveo/bootstrap/assets/BOOTSTRAP.md \
  src/alveo/bootstrap/agent.py src/alveo/bootstrap/wizard.py src/alveo/cli/__init__.py \
  src/alveo/cli/wizard.py src/alveo/config/models.py src/alveo/orchestration/budget.py \
  src/alveo/orchestration/packages.py tests/integration/test_setup_parity.py | shasum -a 256
# 49cf100ab8989ebc12387ea8101e511f4fe5bbba2fe0a309c561e6a7205bcf40
```
