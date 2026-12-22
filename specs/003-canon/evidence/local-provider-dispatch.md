# Local provider verification

On 2026-12-12, 47 focused tests passed with no skips on macOS 26.6.2 ARM64,
CPython 3.13.8 and SQLite 3.54.1. The source checkout was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This receipt covers provider
dispatch, local protocols and workspace validation. Authenticated Codex and
Claude execution remains separate under T012.

## T008 workflow dispatch

FR-003-004, FR-003-009 and FR-003-016 are covered by 13 tests in
[test_speckit_workflow_dispatch.py](../../../tests/integration/test_speckit_workflow_dispatch.py).
The [dispatcher](../../../src/alveo/providers/specs/speckit_workflow.py) checks a
reviewed, enqueued run against the current registration, journal, feature, revision,
risk and installed instructions. The trusted runtime must authorize each exact
request and enforce isolation, content pins, policy and gate decisions. The
provider has no general subprocess launcher.

- **Native CLI**. In a disposable checkout, the pinned Spec Kit 1.5.0 executable
  ran a local YAML review gate. The first call paused. Reopening the journal
  returned the same run ID. A pending approval blocked resume. The approved
  request checked the persisted definition and status and resumed once. A
  repeated call returned the completed dispatch without another invocation.
  A second graph exercised two separate gates and rejected altered prior-step
  status. Lost results retained an unresolved claim and blocked automatic retry.
- **Direct host contract**. The fixture received the discovered Codex checklist
  and analyze invocations in order and ran the real upstream prerequisite script
  against the explicit feature. The fixture supplied stage responses. No model
  stage ran. An absent stage, a switch to native ownership, stale canonical
  input, a cancelled run and an edit during dispatch blocked advancement. Two
  simultaneous dispatchers produced one invocation.
- **Boundaries**. Native support covers a linear 1.5.0 graph with declared
  commands and manual gates. Tests checked negotiation of mixed command and gate
  graphs under denied permission. Only gate-only graphs ran in the CLI.
  Unsupported steps, forced defaults, ambiguous gate names and template expressions
  are refused. Scoped implementation remains under T011. A dispatch receipt
  cannot approve generated artifacts or task completion.

Independent review identified an input mismatch that could preserve an old plan
digest. A regression test changes the requested risk and confirms the current
plan comparison blocks it.

## T015 extensions and MCP

FR-003-013 and FR-003-016 are covered by eight tests in
[test_canonical_cli.py](../../../tests/contracts/test_canonical_cli.py) and
[test_speckit_extension_boundary.py](../../../tests/contracts/test_speckit_extension_boundary.py).
The CLI exports the same paths and hashes as the selected feature context without
copying authored bodies. The local adapter recognizes one optional
`speckit.alveo.references` declaration at `after_analyze`. An explicit human
approver with a current exact preview and policy permission obtained reference
metadata. A worker, an absent approval, denied permission, changed configuration,
changed skill or changed requirement could not obtain the export. Tests compare
every project file before and after the allowed read. Project shell text, arbitrary
commands, disabled and conditional declarations receive no execution authority.

The MCP 2.3.0 client launched the pinned `specify mcp` server over stdio in a
temporary checkout. It discovered and called `specify_artifact_list`,
`specify_artifact_info` and `specify_workflow_list`. It confirmed
`specify_workflow_run` was absent and excluded the advertised generic
`specify_run_command` tool. No other MCP tool was invoked.

## T016 native workspace parity

FR-003-017 is covered by 26 tests in
[test_aidlc_spec_kit_authority.py](../../../tests/integration/test_aidlc_spec_kit_authority.py).
The source and license for the native AI-DLC 2.12.0 version 8 state fixtures
are recorded in the [original fixture evidence](tooling-and-aidlc-binding.md#t016--ai-dlc-binding-and-native-state-preview).
The positive workspace case substitutes one explicit unit name in a temporary
copy of the upstream completed state and creates distinct synthetic check and
approval files. No live approvals were issued. The coordinator supplies a
trusted, project-scoped reviewer identity and independently verified mapping.
The reader compares the on-disk status, action, phase, unit, ordered stages,
canonical pins and bounded receipt files against that mapping.

A running owner, stale approval, missing review, dropped skip, unsupported status,
unmapped stage, changed action and mismatched unit all prevent parity. Independent
review found receipt reuse across stages and ambiguous row suffixes. Both cases
failed before correction and passed on rerun. Multi-unit and placeholder mappings
require reconciliation. Even a clean comparison leaves
`authorizes_handoff=false`. The workspace and custom CRLF task source retain
their exact original bytes. T014 owns any actual migration.

## Reproduction and content pins

Run from the repository root with the [pinned tooling](../../../.specify/tooling/README.md)
and project MCP extra available. The tooling version was 1.5.0 at
`5e688358d1b016b4ea9ff0c06d463e0a526bdecf`. The run used pytest 9.2.0,
Ruff 0.17.7 and mypy 2.4.1. Lint, formatting and strict type checks passed.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/003-canon SPECIFY_FEATURE_NO_PERSIST=1
.specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks
.specify/tooling/.venv/bin/specify --version
sources=(src/alveo/providers/specs/{speckit_workflow,speckit_tooling,aidlc_bridge}.py)
tests=(tests/contracts/test_{canonical_cli,speckit_extension_boundary}.py
       tests/integration/test_{speckit_workflow_dispatch,aidlc_spec_kit_authority}.py)
.venv/bin/pytest -q "${tests[@]}" --tb=short
.venv/bin/ruff check "${sources[@]}" "${tests[@]}"
.venv/bin/ruff format --check "${sources[@]}" "${tests[@]}"
.venv/bin/mypy "${sources[@]}"
shasum -a 256 "${sources[@]}" "${tests[@]}" | shasum -a 256
# 16aa0c841b076b67bc5a3db959bbb059c5a2813d41f800841260ed056522babf
```

| Reviewed input | SHA-256 |
|---|---|
| Feature specification | `50203ca318b5d10347824ba345413a54f4a71d83608569091f5bfbefdde41020` |
| Spec Kit tooling lock | `b5b50c744a853ccc21519f422b7373f863c2137455408f0dcb8b11bce0aadc3a` |
| Workflow dispatch | `9d9809bb4477202e26946b1f4d8890e5b02dc543e96920d1740066d8df9f77b4` |
| Extension boundary | `7651dc03a327fbd749db6a2c37a0b1e5635257ed87668d21810da951a929ace2` |
| AI-DLC bridge | `d70ee33a1679f0b50451415307eafb32a4759c65f2f2227f5c7fc8bdd3ad4893` |
