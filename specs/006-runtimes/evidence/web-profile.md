# Web projects in persistent chats

2026-12-14 · [ADR-039](../../../docs/project/adr.md#adr-039--offline-web-checks-for-persistent-chats)
· [Requirements and acceptance criteria](../spec.md#us4--web-projects-in-persistent-chats-p0)
· [Tool versions, sources and notices](../../../docs/project/integrations.md#offline-web-checks)

## Test environment

Local macOS ARM64 with Python 3.13.8, pytest 9.2.0, uv 0.11.7, Apple Git
2.50.1, Docker CLI and Linux ARM64 engine 28.5.1. The installed CLI came
from the working tree's wheel. The project files, roles, thread turns,
proposals and review responses were synthetic. CLI processes, Git
worktrees, local package cache, container execution and patch artifacts
were real. No live chat or authenticated account was exercised.

The Node 24.24.0 image digest was
`sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8`.
The web command SHA-256, including the runner, bootstrap, pins and
container flags, was
`3dc3cfea170ccb0c32a836e01aacc1b876c164191032f2e080a097be330cc709`.
The Python unittest command retained SHA-256
`108ccc93ac30fefeb9dd32d342bbd7c00ed7f3fa11e5154033fcc774f953f204`.

## Reproduction

Use the repository's locked development environment. First follow
[web preparation](../../../docs/cli-guide.md#prepare-once-per-team) in a
disposable project. Keep the same owner-private directory in `STATE`.
The full run also needs the [pinned Python image](../../../docs/client-delivery.md#review-a-python-change)
and a populated offline uv cache. The test switches select local Docker
only. No test downloads the web toolchain.

```sh
umask 077
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export ALVEO_WEB_STORE="$STATE"
python -m pytest -q -rs --tb=short tests/acceptance/test_documentation.py \
  tests/contract/runtimes/test_web_tools.py tests/contract/runtimes/test_web_scope.py \
  tests/contract/runtimes/test_web_runner.py tests/integration/test_web_delivery.py \
  tests/acceptance/test_web_installed.py
ALVEO_TEST_CHAT_DOCKER=1 python -m pytest -q -rs --tb=short
ruff check src tests
ruff format --check src tests
mypy src
git diff --check
```

The focused run passed 86 checks with no skips in 71.98 seconds. These
include 24 runner cases in Docker. The installed test initially combined
two mutually exclusive connect options. Separate Skill and project
previews fixed the test. The installed cycle then passed. Ruff 0.17.7
checked lint and formatting for 461 files. Mypy 2.4.1 checked 221 source
files. The Git whitespace check passed.

The full run passed 2,900 tests in 291.01 seconds with 14 skips.
Three require separate native AI-DLC, Sensor or Compose setup and eleven
require live campaigns or separately approved hosts. No web test skipped.
That run started before the two-task conflict case and final documentation
updates. The focused run above covered the conflict. After adding four
HTML boundary cases, the following selection passed all ten checks in
10.68 seconds. Counts overlap and must not be added.

```sh
python -m pytest -q -rs --tb=short \
  tests/contract/runtimes/test_web_runner.py::test_html_reference_boundaries \
  tests/integration/test_web_delivery.py
```

With both Docker switches unset, the documentation, installed web,
runner and web delivery files reported 14 passes and 27 explicit skips
before the last four HTML cases were added. This separately verified the
opt-in behavior.

## Acceptance observations

- **T029 · FR-006-017 · SC-006-009.** Scope tests covered the eight
  extensions, mixed profiles, secrets, file aliases, links, new files,
  read-only context and patch integrity. The legacy client grant and
  default chat scope still restrict files to Python.
- **T030 · FR-006-018 · SC-006-010.** Verified all six npm archives
  against their SHA-512 pins and checked package versions, dependencies
  and license files. Repeating the CLI check against the prepared image
  and cache returned `ready`, six packages, no pull and no downloads.
  Acquisition fixtures rejected plan drift, store replacement, link
  substitution, public permissions and changed bytes.
- **T031 · FR-006-018 · SC-006-010.** The offline runner built HTML,
  inline and external scripts and CSS with local imports, type-checked
  TypeScript and counted two Node tests. Negative cases included missing
  and remote resources, duplicate HTML attributes, build warnings, type
  errors, empty suites, skipped tests, early exit and misleading console
  output. A suite could not rewrite another suite. The final HTML cases
  accepted a missing doctype and rejected `base`, `srcset` and `srcdoc`.
- **T032 · FR-006-017/018 · SC-006-009.** Protocol tests rejected an
  omitted new suite, a changed runner, mixed assignments and a substituted
  test profile. In Docker, two separate Spec Kit tasks passed in isolation
  and together. The combined result contained both changes and counted
  both tests. A second pair passed individually but failed a third test
  for uniqueness when combined. It yielded `combined-failure` without
  a patch or artifact. Both runs preserved the checkout and task list.
- **T033 · FR-006-017/018 · SC-006-010.** The installed CLI returned the
  updated Skill and previewed the selected tools and worktree. The
  synthetic blog had a broken title formatter. One test failed, the
  coordinator prepared a repair for the same author, and the revision
  producing “Notes | Lilac” passed. After a separate synthetic reviewer
  approved it, integration retested the snapshot and returned a source
  patch with a matching SHA-256. All original files were unchanged and
  the result remained unaccepted.

## Independent review and boundaries

Read-only review identified inconsistent directory casing, a TypeScript
`@ts-nocheck` bypass, omission of a newly declared suite and a silent
return when Docker was unavailable. Regression checks cover the first
three. The installed check explicitly skips if `ALVEO_WEB_STORE` is unset.
A broken configured toolchain fails the check.
Follow-up review found no remaining implementation blockers for T029–T032.
A separate T033 review checked the packaging test, user guidance, notices
and conflict case. It prompted the explicit HTML cases and clarified the
skip condition.
The [Skill](../../../src/alveo/catalog/skills/alveo/SKILL.md) and
[guide](../../../docs/cli-guide.md#develop-a-web-project-from-chat)
describe the approval sequence and limitations.

The test result is advisory. Browser rendering, dynamic resources,
framework builds, project dependencies, production websites and live
Codex or OpenBot delivery remain outside this check. T018 and release
qualification remain separate.

## Final working tree inputs

SHA-256 of the scoped files over base the private development baseline.

| File | SHA-256 |
| --- | --- |
| `specs/006-runtimes/spec.md` | `d85da4e0ad83dd0a091fd631aa06a15aa81c214e5ff7abe1620271bb07fcce50` |
| `specs/006-runtimes/plan.md` | `c583bf1812029606688f96b253caf35a49982a9a0d7246ca1644fc9532a88fa4` |
| `docs/project/adr.md` | `83c846dd99c5dd314d289572636944ad92e5d7fcd9d98489f83f5016819b5ae8` |
| `docs/project/integrations.md` | `ff81dd99e0e5a4fe6e3930e5d5629755987ff201f50441c1af16ff98d9453a5c` |
| `docs/cli-guide.md` | `95be4f0edf74a2e4f052eda2a58594669989da2c7698f5c3456d708395aace5a` |
| `README.md` | `3f1387eda0880a76a9ccafee6dd96f0e67ca553f9d7a961ae4036f03409c709f` |
| `README.ru.md` | `28b843ecc4ae39d014a3297548998959688729ce768d3a411d4b5aa978ee1bf6` |
| `src/alveo/catalog/skills/alveo/SKILL.md` | `d0ff26e30c85ff2ee7cecf7e69e5377d582ed2f521fbc55f7256db2b2bd972c4` |
| `src/alveo/cli/__init__.py` | `46e136dc733af18cb9adf53dc2443fa50eac9e9e355cc8bdf5e5f8716a3550c5` |
| `src/alveo/cli/project_chats.py` | `8abdf37efdb69b346eba349ee680aa6693ae5f8b307a20bbc40c5a4a36913cd3` |
| `src/alveo/providers/runtimes/code_contract.py` | `7b658d533ff60eb8fe7e52d2e6a129bbe8bfaec51bae31d992e1c1d1dd68e828` |
| `src/alveo/providers/runtimes/chat_code.py` | `c32193a609f9465e817e66a34bc50d6ef14169ecb4df3b906083e27d918321ba` |
| `src/alveo/providers/runtimes/chat_worktree.py` | `11afe666351529d8f1fa3a306e6f13fe68ee48e7d94e6a2323e95b570d4ebd35` |
| `src/alveo/providers/runtimes/web_tools.py` | `740532667ac154ea44105b322bc9a82994f8ca2592111d422274b3287997f452` |
| `src/alveo/providers/runtimes/testbox.py` | `bade0ad67406aac72a355b1b39cde1a7c1623f1e83fc34f7aef47b15132154cb` |
| `src/alveo/providers/runtimes/web_bootstrap.cjs` | `49ae4129594be2a47b912740ad7d13dfda3d22d76298ba77a9d00a12758b7389` |
| `src/alveo/providers/runtimes/web_runner.cjs` | `a1bb1a81d64eaa90a56d3977fee6eee0e4264dcc35b486b571c214f7fd9df0e4` |
| `src/alveo/orchestration/project_chats.py` | `91308e6d19071eb19b50f8151d52b192eeeab5f461fab4df12e64b253e642f8c` |
| `src/alveo/orchestration/chat_delivery.py` | `9027f38e8b1382d3cccb02aa2a93106e438bf561e651512dc6378b42a3a63998` |
| `src/alveo/orchestration/chat_protocol.py` | `bca450636b9dcfe2b53ee3502fa2c8c23e9cfa447673e3b83dde521307a4ddfa` |
| `tests/contract/runtimes/test_web_tools.py` | `8b3486d4a4915dc17d82d517eb36aa4cf3af9ce2f41f87403cd523ec8a29bee7` |
| `tests/contract/runtimes/test_web_scope.py` | `aa62d63757d7bc27ce5be80819215748786dc293847468deb64645bf63063785` |
| `tests/contract/runtimes/test_web_runner.py` | `e4dfcaa377f8faf1862c9554a539dcc9f3f77f326efbf605d6f6ed97e2790095` |
| `tests/integration/test_web_delivery.py` | `56d2004cd74897df7e49ffea8847591644852dfe7bc71e30308f711087045a89` |
| `tests/acceptance/test_web_installed.py` | `b14fa53913892ec6fc1ef6712bd99f89bbc28882fca6913d5f983ae5f46d1a36` |

## T030 · Registry preview and transport checks

On 2026-12-15 the CLI contract checked the exact HTTPS tarball list,
each nested package URL and the full digest-pinned Node image. The old
substring assertion could pass on unrelated plan text. The transport
test uses an instrumented HTTPS connection to require the fixed npm
host, scoped package path and a single request. A 302 must fail without
reading the body or following the redirect. All nine web tools cases
passed locally. No network request was made by the transport test.

Updated `tests/contract/runtimes/test_web_tools.py` SHA-256
`b502196b204e1230ac7850bf5bcb227447d5acda76ca081ea6339d65787cf423`.
