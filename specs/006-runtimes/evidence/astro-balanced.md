# Balanced verification of an Astro collection

2026-12-15 · FR-006-023 · SC-006-024 · T044 · [ADR-058](../../../docs/project/adr.md#adr-058--reviewed-astro-checks-for-a-balanced-assignment)

## What was exercised

The [operator workflow](../../../docs/astro.md#work-on-an-astro-task-in-balanced)
uses a private settings file, two selected fictional posts, one page and one
collection loader. The coordinator displays the package inventory and checks
in the assignment preview. It records a digest of those inputs with the
source and toolchain pins. The separate [standalone verification](astro-collections.md)
describes the exact approved Linux arm64 image, cache and parser versions.

In the installed rehearsal a synthetic author proposed a listing that
included the draft. The populated build failed. An authorized repair went
to the original synthetic employee. The corrected version passed both
builds. A distinct simulated reviewer approved that version and the
coordinator reran the populated and empty variants on the integrated
bytes. The test compares the private patch hash with the journal and
checks the project against its pre-assignment snapshot. Five Docker builds
exercise this route. No site, model, authenticated turn, publication or
application of the patch was involved. T018 remains open.

The local tests also use a canonical Spec Kit task with two new files.
The same task cannot be selected automatically. Scope tests cover Markdown
immutability, one assignment, complete new targets, path policy and
separation from other execution profiles. Simulated transport tests cover
stale inventories and checks, interrupted execution, malformed results,
preflight retry, blocked replays and a failed empty build.

## Review and regressions

The initial CLI rejected the unknown Astro profile. Independent review
later found that a fixture could change during inventory verification,
that an embedded local path could enter an outbound prompt, and that
a static build could be proposed for an unsupported Astro command.
Tests reproduced each condition. The fixes check selected bytes after
the inventory scan, screen outgoing prompts for known host paths and
reject explicit unsupported commands. A second static review identified
no remaining blockers. Path screening cannot certify arbitrary source
text as safe to share. Review every proposed disclosure.

## Reproduction

The working tree was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
macOS 26.6.2 arm64, Python 3.13.8, uv 0.11.7, pytest 9.2.0,
Ruff 0.17.7, mypy 2.4.1 and Node 24.10.0. Use a private temporary directory,
an offline uv cache and the approved Astro 7.5.1 inventory of 266 packages.
Set `ALVEO_ASTRO_QUALIFICATION` and `ALVEO_WEB_STORE` as in the
[collection run](astro-collections.md#installed-run).

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_ASTRO_DOCKER=1 .venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/contract/runtimes/test_astro.py tests/acceptance/test_astro_installed.py \
  tests/acceptance/test_astro_balanced_installed.py
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_astro_balanced.py tests/contract/runtimes/test_astro_{scope,snapshot}.py \
  tests/contract/test_core_scenarios.py tests/acceptance/test_documentation.py
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_{astro_balanced,group_advance,balanced,team_chat,chat_accept,chat_conflicts,chat_delivery,chat_team}.py \
  tests/integration/test_{coordinator,coordinator_waves,coordinator_decisions,chat_delegation,same_chat,chat_planning,start,milestone,repair_context}.py \
  tests/contract/{test_assignment_defaults,test_core_scenarios}.py \
  tests/contract/runtimes/test_{chat_code,chat_worktree,code_contract,frontend_scope,web_scope,astro_scope,astro_snapshot}.py \
  tests/acceptance/test_documentation.py
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
.venv/bin/mypy src/alveo
node --check src/alveo/providers/runtimes/astro_build.cjs
git diff --check
```

## Results

The first selection passed 51 tests in 182.68 seconds, including the actual
installed Astro and Balanced Docker runs. The second passed 117 in 52.85
seconds. The broader regression selection passed 665 in 206.99 seconds.
It started before three follow-up tests for message privacy and preflight
retry were added to the focused selection. The overlapping counts must
not be added. Lint, formatting (555 files), mypy (258 source files),
Node syntax and whitespace checks passed. Both documented JSON examples
validated against the settings and scope models. Only the exact installed
Docker case is excluded from Core for this addition. No release is qualified.

## Reviewed inputs

SHA-256 of the reviewed local sources and feature inputs follows.

```text
b3580c629433a7126cd73b99604970d26c797a611082a03fd18fedbd7c4f855d  specs/006-runtimes/spec.md
9e10c9834a7ac62509043fbcb0b81a447fcafaa305c30c7c049fabb3d2077611  specs/006-runtimes/plan.md
d07b5200f68b1957a5badbd3d1ebcc136ed4b5f7384a23a4147a71fc35c78462  specs/005-orchestration/spec.md
0b3175ceccac65ac690e553652c802851ec892c140d6f8172f3f8ae702777075  specs/005-orchestration/plan.md
acd6c0548325de52de58ada4cc589e575510ce18dbd52e833779f31d23560ff7  specs/011-release/spec.md
df0999486fe9a0111f239d4674c3d65d1aa354bb707a84253d606b9548969f0c  specs/011-release/plan.md
94ade194f98bd82c2dece4d6b8e2fbae42de8f0bec185d5e28c0130f1297dad7  docs/project/adr.md
da10040a5431ea186ef528c750735705fe919d4034a5ba75690bc4c602a1c407  docs/astro.md
cac104f97cbc66154d899c1d1ba97932353a13ec80dd8c509b7d99894f3e8ce3  docs/cli-guide.md
0a48082764296def6292c00dbed1f64731a1dde135b6c12b3cdbd102bb4391f7  docs/coordinator.md
9480e42238d21caf61bcb207605acfff1487167c497db04ad15636d0b4305048  src/alveo/catalog/skills/alveo/SKILL.md
7d61fcfe5647c34a01842b1347a3362bf92e41619da2b3b4815ee5f1dede1f5e  src/alveo/orchestration/chat_astro.py
772af1c7fca5261303ba309932e85633a206577fb6b4e5af104057ee65263d09  src/alveo/orchestration/chat_protocol.py
b8eb596a4c4a14e607b9365dd4cab13bf4045c1f7e59302bab9c010154c64de1  src/alveo/orchestration/chat_delivery.py
59eb81ad58145342c108b679aeca717aeef556abb82102b7e227f22f1b23a11c  src/alveo/orchestration/chat_planning.py
a4930428ad920f1f38f076df4c82b870b85be25d7193b8d97971c5ce7d566f96  src/alveo/orchestration/project_chats.py
fca742373e6374a6f4403a8f6bdf093c55e608d23651b2cb406b5695469460c2  src/alveo/orchestration/balanced.py
b0538ee89cb05f27ac9c428dfd73bf000ea492887edd08a6b450ac7c8cc76321  src/alveo/providers/runtimes/astro.py
df1d972748afe9407a9aad59fa47316bec021915e648ee3d610e9481e7baa5f1  src/alveo/providers/runtimes/astro_collections.py
7113f8d0e50314ec28702581ec1dc0dc17d736d9229d7f7b93e12cfc3d89b408  src/alveo/providers/runtimes/astro_lock.py
0e455cdc6854a345a9677da12a244602a0de7c883a51a732bec39058470e0463  src/alveo/providers/runtimes/astro_build.cjs
5eefdd8b17eeffbb238806fe99b5f6ed4ef23948d529f19a0833d8b5bae3b405  src/alveo/providers/runtimes/chat_code.py
e33eb3bb68e170a8a562555a77fb75b835d0bbd31a70401793bbf12191a0b27b  src/alveo/providers/runtimes/code_contract.py
8b34ca9c7c7483ce9ede6b294a7d9317ac5252b08434f8e5518f2a97539f25de  src/alveo/quality/profiles.py
20a8af3f5874b3f314677fcb713d0d85ef85288617da60672628802881dbfb05  src/alveo/quality/scenarios.py
debdec3f3fa989edc7ebd0290ac82256c6bbfffc3bb98a670f9a5693fcdb01c8  tests/contract/test_core_scenarios.py
150bb689c4e3145763c861050b4a6b7068ced3b4f5adfbb199d40c07eb13d96a  tests/contract/runtimes/test_astro.py
ffb0e1b02606ded9c55cda25ba9e7b98df00d4635a3c9a2d04a99050c7de718b  tests/contract/runtimes/test_astro_scope.py
eedd378a10029c1a26ebabe3f43681523c6089caa98821c4ee4c1cd13235ea32  tests/contract/runtimes/test_astro_snapshot.py
351f75ee6e6d8da80bc25365f7ba172a83c2987d9ab2d86818cd334d8912d51e  tests/integration/test_astro_balanced.py
bbe6fae9cef4f613744b6d7104ebde56b49109c2c571d0358d531d2576160b37  tests/acceptance/test_astro_installed.py
4bee6936f8d9dada3538d91730f57b96ab8a186701226954fdf002070850b9de  tests/acceptance/test_astro_balanced_installed.py
```
