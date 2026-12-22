# Context selection and temporary workers

Local fixture verification, 2026-12-19, macOS arm64, Python 3.13.8, pytest 9.2.0,
Ruff 0.17.7 and mypy 2.4.1.

FR-013-002 / SC-013-002. The coordinator keeps employee identities fixed on
resume, distinguishes uncertain delivery from a checked author correction,
and recommends in-place restoration on degraded input. A zero-repair grant
initially produced an incorrect continuation. The regression test now verifies
that the coordinator checks the group state before recommending a correction.

FR-013-003 / SC-013-003. The delegation preview binds host observations to
one accountable employee and an explicit group approval. Synthetic changes
to capacity, parent inputs, actor, scopes, briefs and terminal outcomes
exercise rejection, sequential fallback, reconciliation and duplicate checks.
Only the parent returns to review. Acceptance remains separate.

The first nine new cases failed before implementation. The focused run below
passed all 43 cases. Ruff lint and format checks passed on both source files
and the new test. Strict mypy passed on both source files.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_{portable_context,same_chat,chat_delegation}.py
.venv/bin/ruff check --no-cache src/alveo/orchestration/{delegation,chat_context}.py tests/integration/test_portable_context.py
.venv/bin/ruff format --no-cache --check src/alveo/orchestration/{delegation,chat_context}.py tests/integration/test_portable_context.py
.venv/bin/mypy --cache-dir=/dev/null src/alveo/orchestration/{delegation,chat_context}.py
```

SHA-256 of verified inputs

```text
6fa84faa37c0d5d479067d505385bd9fee0ea10ea70c9351835fc2bb7c809444  src/alveo/orchestration/delegation.py
e7d588201df18e6ea3c12f70d621a42bb93c0c4d6fd5ee66fb1dae5d6de8e092  src/alveo/orchestration/chat_context.py
911927f53ed06ba04dad17aa85aada1a6269980fdc177b3c804d1d52f986b7ac  tests/integration/test_portable_context.py
9946db20b2d5b0f70317de09fdd48b625f794d8f91c97d774b5c2bf33e286d5f  specs/013-portable-workforce/spec.md
8d6fcaef548d874e9d20db75360c35dcc7d470b25a68df22edc31a6bb21c04c2  specs/013-portable-workforce/plan.md
```

The CLI never dispatches. Host identity, isolation, absence of worker tools
and nested spawning, and actual capacity still require host enforcement.
Legacy array reservations lack a fresh-context decision. Older journal
entries lacking a source locator need the original manual parent recheck.
No live host or release qualification was attempted.
