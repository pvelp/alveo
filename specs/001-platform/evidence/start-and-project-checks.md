# Local startup and project-owned checks

Targeted development verification on 2026-12-16 on macOS ARM64, Python
3.13.8, uv 0.11.7 and pytest 9.2.0. The checkout included local changes
over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This record covers
[ADR-059](../../../docs/project/adr.md#adr-059--first-use-conversation-and-stack-advice)
and [ADR-060](../../../docs/project/adr.md#adr-060--owner-selected-offline-project-checks).
No external model calls, real projects or releases were involved.

## Startup and return

001 T029–T030 and 005 T054 cover interactive startup, existing scripted
hosts, cancellation, draft refinement, membership, custom and default
journals and Spec Kit preservation. An installed CLI ran in a pseudo-terminal.
A second pasted line did not confirm the unseen plan. An installed Go project
preview and local registration produced matching advice on resume. The
private status command worked without retyping the default journal.
Repository discovery and prompt rendering changed no files on cancellation.

006 T045 covers stack hints and uncertainty. Red tests reproduced missing
Go and web recommendations, unsupported auto selection, and a required
journal path on resume. Independent review identified automatic Python
setup from insufficient evidence, mixed API and UI hints, late marker drift
and an incomplete cached tool inventory. Additional failing cases exercised
Poetry, Pipfile, setup.cfg, tool-only metadata, mixed frameworks, cached
packages and late drift. The fixes require stronger evidence and repeat
the check before reserving chats. Suggested commands are advisory.

## Project checks

006 T046–T047 and 005 T055 cover the owner-selected adapter and the
Balanced journey. Contract tests failed before the new profile and private
adapter existed. Negative tests cover invalid permissions, substituted
journals and inputs, mismatched extensions, test edits, changed commands,
volumes, secret-shaped arguments, invalid reports and missing checks.
Go was verified through a Spec Kit preview and Java through a Git worktree.
Neither language was executed.

The installed wheel ran an offline Node 24 assignment from selected files.
The initial proposal failed. One repair passed two tests. The synthetic
independent reviewer approved the proposed change. Both tests passed on
the integrated snapshot. The test verified the patch digest, untouched
checkout and separate acceptance. The other installed journey exercised
the existing Python profile. All employee replies were synthetic.

Independent review also flagged that mode 0400 alone cannot prevent
in-container edits by the same user. The runner now checks the manifest
before and after execution. Direct offline Docker observations on the local
pinned images covered Node success, failure and skip, rejected modifications,
symlink substitution and removal, and a separate standard Python unittest
suite with passing and failing JUnit results through the same adapter.
The owner must verify test selection. A self-report or endpoint hash cannot
rule out misleading output or a transient edit restored before the check.

## Reproduction

Use an offline development environment with the pinned test dependencies,
preloaded images and a fresh temporary pytest directory for each run.
The two tests excluded from the offline groups run separately under Docker.
The complete repository release suite and live chat integrations were
outside this verification.

```sh
python -m pytest -q tests/contract/test_stack_advice.py tests/integration/test_start*.py tests/acceptance/test_start_interactive_installed.py tests/acceptance/test_documentation.py tests/acceptance/test_start_installed.py -k "not test_installed_balanced_delivery"
python -m pytest -q tests/contract/runtimes/test_{project_adapter,project_checks,project_scope,chat_code,code_contract,astro_scope,frontend_scope,web_scope,chat_worktree}.py tests/integration/test_{astro_balanced,project_balanced,coordinator}.py tests/contract/test_core_scenarios.py -k "not test_installed_project_balanced"
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q tests/integration/test_project_balanced.py::test_installed_project_balanced tests/acceptance/test_start_installed.py::test_installed_balanced_delivery
python -B tests/contract/runtimes/test_project_checks.py
ruff check src tests scripts
ruff format --check src tests scripts
mypy src/alveo
git diff --check
```

The three pytest selections passed 106, 453 and 2 tests respectively
(561 distinct cases). The initial installed help comparison caught an
outdated CLI excerpt. Both README excerpts were refreshed before the
final successful run. Ruff checked formatting on 568 files and mypy
checked 263 source files. The two clean builds produced identical wheels.
All 344 entries under `alveo/` matched the working tree byte for byte.

## SHA-256

```text
d534db76bb2030027ee7ece7b5de7c2027fbc0987df24e06cedc0bc8848a77e9  alveo_cli-0.1.0a1-py3-none-any.whl
4785edc1898edbf0bb2c40c01fb6080c5af18b08479dcc531cc9f550fac86ac8  src/alveo/bootstrap/stack.py
0b4437e54387b173c806affffa93df466185c8c888400216cafd1328294c9f93  src/alveo/bootstrap/start.py
1870b0f77d41033ea716d8b3987908321eb11508c4de62bf65bc22cb4c8b3d59  src/alveo/catalog/skills/alveo/SKILL.md
12fa169f9fc5bcc025b2feedf44e75f7dbe1855cc0e2828cb040cd3d828ac728  src/alveo/cli/coordinator.py
8f04810b4e5ae13cd26b9e462f4484492e2f0204f5ea2f8fb2b0d3e3a7d9106b  src/alveo/cli/project_chats.py
434f93a22d620b526668fea7f0d5edbe098756ac3d78310e6ac4150f4dc26a90  src/alveo/cli/start.py
d4a12adbd747744603fa4e22fd3232a25c2e9ebd334b5c605cffd81f6b983b71  src/alveo/cli/start_interactive.py
3b65199e9a257f31eb49da2ee0fe7b305762edf9be15f8c51a33f646725fce5a  src/alveo/orchestration/chat_astro.py
d24e2b5c9ed4a40cfffaa5259749be2623e11f60427e3d830fa1cac4685ca6a9  src/alveo/orchestration/chat_delivery.py
ca2ceb5d63aa1e33b6d1329b369e42249b5a15353b7aef799433b33e14ed4095  src/alveo/orchestration/chat_project.py
fd1c52fb9ef357ac2a9fca57774d822b34cc683cdcfe3a31fb0f0f47ff24b3ab  src/alveo/orchestration/chat_protocol.py
52c446258f3fd9b86289e6d63d91eea85bd9a3f85970c192b501ce81ace8afb2  src/alveo/orchestration/chat_settings.py
924d8c03a2a9f49acc75d59cb7831cd894b7412e590b93c2417b450dfc5c07b4  src/alveo/orchestration/project_chats.py
81a97a12538b7c263ec1fae845442e531a8f45b3839f78b16bcaae2582851f38  src/alveo/providers/runtimes/chat_code.py
3e5a39ca7a164baa6be9dac6f1bb6d8ab2a239f294b5016bd575d074f19220a0  src/alveo/providers/runtimes/code_contract.py
ffaefd22e6483b3000d653f8446942a9e908a22d244b9ba38b51ffc5be619b83  src/alveo/providers/runtimes/project_checks.py
e73efcca743effb3d5bacfe222c44a4969e97ddfc020907930b496d97fb5ca52  src/alveo/quality/profiles.py
8ba25893a12e2744ee6d22377621ff2ddad729ce2058b1c64f84bb35db383047  src/alveo/quality/scenarios.py
bfeed52ea25dc4dc5d93a65ad9b5f741c8cb39571f09f8ec8c25fe2226e58904  tests/acceptance/test_start_interactive_installed.py
4ef9dd7d9fe6242fea9ea7b0182c0dcdaaade598a00a43fe7b0f225f3ad6bd13  tests/contract/runtimes/test_project_adapter.py
807e4c59f7de950d8fa27897c5230c32b7ed2f1f7fefe06945426458edf94607  tests/contract/runtimes/test_project_checks.py
989b8ccf66ae1557b41d8eb1a5b49b50c200aa438a65b12bc9d2a7b6e7fa9d58  tests/contract/runtimes/test_project_scope.py
7ec2ce6d7e8aacf2d09fdb447e6ec7ef06aa9ad126b51d4eda9d2a95c1daedaf  tests/contract/test_stack_advice.py
06307d272e392ed31a50c13dc86a8ff749a49a6d8b4a92f439c6af7808825291  tests/integration/test_project_balanced.py
4f69d5cb6f89eb659c8fdbb4887ab7cb5ab5a693ab8a9f4d0c00cf9f1d83908d  tests/integration/test_start_interactive.py
20867488cf7c8fb590e3cff627c6b47fb6e67f4972d126439c6e5a4df2260296  tests/integration/test_start_stack.py
```
