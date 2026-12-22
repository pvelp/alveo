# Vendor evidence verification on 2026-12-15

Partial offline evidence for [T002 and T004](../tasks.md) under
[ADR-025](../../../docs/project/adr.md#adr-025--conditional-publication-and-qualification-evidence)
and [ADR-027](../../../docs/project/adr.md#adr-027--independently-qualified-core-releases).

## Verification behavior

Eight new cases reproduced invalid acceptance using synthetic inputs before
the fixes. All eight passed after the changes.

- [Campaign verification](../../../src/alveo/quality/live.py) rejects one
  scope-denial output reused for both a worker and its Skill host, including
  identical bytes at a different path. Check outputs cannot point at the
  campaign file or a profile envelope. Each case used fresh test keys.
- [Scenario verification](../../../src/alveo/quality/profiles.py) rejects a
  Claude pass in either Core scope. A receipt on a row marked `not-run` also
  fails. Outside the selected profile, the runner may still report locally
  detected installations with `not-run` status.

The [tests](../../../tests/live/test_runtime_acceptance.py) exercise file
custody and report validation. Independent reviewers must still verify the
identities, scope and observed behavior under the
[qualification procedure](../../../docs/releases/qualification.md#independent-observations).

## Local checks

On macOS ARM64, Python 3.13.8, SQLite 3.54.1, pytest 9.2.0, cryptography
51.0.1 and uv 0.11.7, 56 checks passed and 11 skipped in 1.33 seconds.
Ruff 0.17.7 passed lint and format checks on all three changed Python
files. Mypy 2.4.1 passed on both validator modules.

The checkout included local edits on Git base
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. The focused candidate digest
was `5ca0f3bc9ec981a7c4a9d21ea080c71a9c545d5b88a6255efd3287a872b4a47c`
before and after the run. Earlier runs with concurrent source changes
were discarded. A broader run that included the installed wheel,
Spec Kit dispatch and release gates reported 143 passes and 11 skips.
Its candidate changed during execution, so it cannot qualify a revision.

Use a populated offline uv cache, the pinned Spec Kit 1.5.0 environment
and the project virtual environment. Leave all vendor opt-ins unset.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/011-release SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.venv/bin/python -m pytest -q -rs --tb=short tests/live \
  tests/contract/sidecar/test_registration_observations.py \
  tests/contract/runtimes/test_claude.py tests/contract/runtimes/test_evidence_matrix.py \
  tests/contract/runtimes/test_desktop.py::test_offline_probe_excludes_wrong_client_version_or_script
```

## Remaining proof

No authorized campaign was selected. Eight signed observations were skipped.
The native Codex worker, the disposable Codex Skill probe and the licensed
CopilotKit deployment readback were also skipped. No model or vendor service ran.

- [003 T012](../../003-canon/tasks.md) and 011 T002 need managed Codex
  and Claude Spec Kit stages with real approvals, outputs and dispositions.
- [004 T015](../../004-registry/tasks.md) needs actual scoped Skill use,
  host negotiation, denial and withdrawal for both providers.
- [006 T008](../../006-runtimes/tasks.md) needs an entitled Claude Code
  2.1.345 worker with independently observed invocation, artifacts,
  separate shell and non-shell denials and recovery. T018 separately needs
  an approved Codex and Nightly Labs OpenBot Desktop product cycle.
- [007 T008](../../007-sidecar/tasks.md) needs licensed CopilotKit OpenBot
  1.2.16 deployment evidence for registration, authentication, both approval
  outcomes, policy enforcement and recovery.
- 011 T004 needs the complete pinned campaign on the selected candidate,
  including the independent Work/Codex observation. Earlier manual and native
  runs retain their original scope.

## ADR-049 follow-up on 2026-12-15

The [readiness build](readiness.md) repeated the focused command above
with only `ALVEO_TEST_CODEX_SKILL_BINARY` enabled, using the checked
Darwin ARM64 0.175.0 binary. There were 61 passes and 10 skips in
6.58 seconds. The offline discovery probe ran from the installed wheel.
The eight unsigned or absent profiles correspond exactly to the Full
checklist. The two remaining skips were the opt-in dedicated native
worker and licensed deployment. No client task was sent.

`alveo runtime clients` recognized that explicit Codex executable and
the local OpenBot Desktop 0.89.0 installation. This only checks client
compatibility. It establishes neither an authenticated agent session
nor the separately licensed Intelligence service.
