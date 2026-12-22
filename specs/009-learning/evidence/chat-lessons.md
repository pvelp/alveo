# Applied chat lessons and signed selection

Evidence for [009/T014 and T015](../tasks.md), FR-009-012 and SC-009-012
under [ADR-064](../../../docs/project/adr.md#adr-064--derive-private-lessons-from-applied-codex-integrations).
T013 still requires authorized real adoption and withdrawal.

## Reproduction

On 2026-12-18, macOS ARM64, Python 3.13.8, SQLite 3.54.1, cryptography
51.0.1 and pytest 9.2.0 over base c701f804eca59e4d58c5ab3df12c2571ac9d81fc.
The product files, focused tests and feature inputs below fingerprint as
`be0f018e32e80b45401b8c0c26500ab754994834aedf073497943ccaa0e11002`.
Use the sorted path and hash format in [transfer readiness](transfer-readiness.md).

- `src/alveo/learning/{chat_lessons,candidate,sanitize}.py`
- `src/alveo/orchestration/{chat_accept,chat_events}.py`
- `src/alveo/cli/learning.py`
- `tests/integration/test_{chat_learning,learning_promotion}.py`
- `specs/009-learning/{spec,plan}.md`

The initial tests failed on the missing CLI and automatic result. Next the
scheduler-only candidate intake refused the new source. Setup initially
failed on the unknown option. Distribution fixtures required permission
to read the existing uv cache. The following locked-environment selections
then ran offline, without installing into the user's tool store.

```bash
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short tests/contract/test_learning_evals.py tests/acceptance/test_aidlc_evolution.py tests/integration/test_{chat_learning,chat_accept,experience}.py tests/integration/test_{learning_transfer,learning_promotion,daily_learning,adopt_procedure,evolution_power_reuse,learning_delivery,learning_discovery,learning_sanitization,evolution_capture,locked_skill_lifecycle}.py
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short tests/acceptance/test_documentation.py tests/acceptance/test_context_benchmark.py tests/acceptance/test_workspace_installed.py tests/acceptance/test_workflows_and_knowledge.py tests/integration/test_{workspace_*,feature_context_isolation,installed_workspace,employee_profiles,alveo_migration,spec_provider_migration}.py tests/integration/test_uv_install.py tests/integration/test_registry_distribution.py tests/acceptance/test_platform_and_canon.py tests/acceptance/test_release_artifacts.py
```

- Evolution, applied chat, scheduling and registry selection tests passed
  231 cases. One separate live AI-DLC Sensor case was skipped because
  the approved native executable and distribution were unavailable.
- Packaging, documented commands, workspace migration, isolation, context
  comparisons and release artifacts passed 247 cases on macOS. This is
  partial local evidence for 011/T009, not a platform matrix, signed host
  acceptance or publication. The working tree candidate digest observed
  during this latter check before updating task status was
  `5ded5f7a1921ca7b003fd14f62b9557c70891c8a8e5ac8627d3d41a3fedb55c4`.
- Ruff lint and format passed for the eight Python files. Mypy passed for
  all 273 source files.

## Evidence boundaries

**T014.** Temporary software projects used the actual registration,
chat journal, CLI, patch application and approval flow with synthetic
host replies and controlled test outcomes. One integration yields one
suggestion even with two jobs. Disabled consent, pending application,
interrupted evidence, cancellation, self-review, missing approval, failed
tests, replacements and changed history cannot authorize a draft. An
advisory failure leaves application intact. Replaying a page does not
advance the journal or invent scheduler events.

**T015.** A separate temporary destination resolved only the inert Skill
after signed review, evaluation, approval, promotion and adoption. Tests
used transient distinct Ed25519 keys and synthetic grade observations.
The receiving project lost resolution on cancellation and after signed
revocation. Changed steps, versions, source digests, mixed references
and unverified licenses could not yield an eligible procedure. The setup
preview creates no files, leaves policy decisions denied and omits signer
material. This is protocol evidence, not an independent production review
or a measurement of model performance.

**T013 partial local discovery.** With consent, repeated read-only replay
of a real source yielded three stable suggestion references covering four
tasks. An incomplete private setup preview was checked locally. No private
references, content or templates are committed here. No host model call,
real candidate approval, profile provisioning, adoption, activation or
withdrawal took place. Real signers and reviewed source rights are pending.

## Candidate and release event replay

On 2026-12-18, the new replay assertions in
`test_chat_receipt_to_signed_release_and_withdrawal` first failed with
`Invalid candidate event identity`. Historical hooks still expected a
scheduler capture. Candidate submission, inspection and lifecycle replay
now share the recorded cause. For a chat candidate the historical event
must also reference an earlier application receipt from the local CLI.
Both proposal and private release are recognized. Removing the application
receipt prevents both observations. No signed transition or policy changed.

Using the same environment and sorted path format as above, the fingerprint
of `src/alveo/learning/candidate.py`, `src/alveo/orchestration/hook_lifecycle.py`
and `tests/integration/test_chat_learning.py` was `d75ce1fa818f0c921f358c7b5610fde60247a191b671f9c8d95f0a309e1faf4b`. Ruff passed
for these files and mypy passed for 273 source files. The following
selection passed 119 cases.

```bash
UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_{chat_learning,learning_promotion,learning_sanitization,learning_transfer,daily_learning,evolution_power_reuse,experience}.py tests/contract/test_learning_evals.py
```
