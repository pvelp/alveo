# Owner-local recovery and inventory

2026-12-12 · FR-001-008 / SC-001-008 and FR-001-011 / SC-001-011.
The baseline is `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` with the
uncommitted source hashes below. All data and uv tool stores in these
checks were temporary. No personal inventory or migration was attempted.

## T008

[Registration recovery](registration-backup.md) covers project configuration,
portable integrity, restore and conflicts. The new `bootstrap package` operation
handles dedicated owner-private uv installations with physical absolute paths,
`tools/alveo-cli` and `bin/alveo` under each base. The owner provisions both
installations and runs recovery from a separate CLI. The operation reads the uv
receipt and fingerprints the installed trees, including bytecode, without
executing either tool. Prepare immutable installations with `uv tool install
--compile-bytecode` and keep other writers out during package maintenance.

For `upgrade --installation OLD --replacement NEW`, the preview pins both
installations and original launcher. After `--approve-plan DIGEST`, the old
launcher and virtual environment move into no-replace recovery slots, and the
launcher selects the reviewed replacement in its original location. Keep NEW
available. For `uninstall --installation OLD`, the retirement stops before
activation. Repeat after interruption or append `--rollback DIGEST` and review
the separate rollback digest before approving. Recovery retains the installation
bytes on the same filesystem. This operation supports one retired generation
per dedicated base. It does not manage general-purpose uv stores.

The first CLI test failed because `bootstrap package` was absent. The passing
tests install two synthetic, dependency-free wheels through real offline uv,
invoke their launchers and interrupt immediately after an actual no-replace
rename in each direction. Retries converge on the intended version or absent
command. Edited installation bytes and unowned launcher files are preserved.
Independent review prompted component-by-component no-follow inspection,
bounded receipt and tool reads, descriptor identity checks and pinning the
activated launcher's identity during rollback.

## T012

`workspace inventory` requires a specific Workspace, project, logical root
and owner store under the local policy. It lists assigned employees, root
owners, metadata, exclusions, nested Git markers, current branch and origin
host where observed, instructions, plugins and attachments. File reads for
hashing and link hints require individual `--read` paths. Shared roots report
a conflict and permit no document reads. Organization policy is unsupported.
The scan caps at 4096 entries, 32 repositories, 128 plugins, 64 explicit
text files and 256 KiB per document. `--previous` compares item metadata and
hashes to the same binding's prior JSON report. Rechecking selected files
avoids trusting cached contents. A missing item can indicate incomplete
coverage. Keep the report private.

Exact duplicate groups use SHA-256. Possible matches use 80% word-set overlap
over the first 8192 characters. Simple Markdown and wiki links, classification
markers and frontmatter are advisory observations. These heuristics cannot
establish semantic equivalence, policy permission or a complete link graph.
Nothing is merged. Synthetic tests first failed on the missing CLI route.
Review reproduced an unintended Git configuration include. Disabling include
expansion eliminates that external read. Additional tests cover credential
markers, linked entries, scoped selection, changed roots, absent documents,
shared ownership, an untrusted prior key and near-duplicate wording.

## T013

`workspace migrate` adds a single existing Markdown locator to the reviewed
business source map. The original source stays in place. The private binding
is the only mutable target. First review and approve `--backup`, then repeat
without it to preview the attachment. Review `--rollback` independently.
Each operation takes its own `--approve-plan DIGEST`. The digest covers
the source, artifact, Workspace, project, root, exact owner binding bytes
including the private store identity, Git observations, link check, required
space, reverse operation and backup dependency. A backup is read back,
decoded and canonically reconstructed before attachment. The rollback test
restores the exact original bytes through the real store writer.

The first CLI tests failed on the missing command. Further tests caught
misclassification of an allowed private document, omission of nested Git
markers past the inventory limit and hashing the archive payload without
its envelope. The corrected checks compare actual file bytes and inspect
each selected path ancestor inside the root. Tests also cover insufficient
space, unresolved links, dirty Git HEAD drift, source edits before apply and
rollback, tampered backup, shared ownership and an injected interruption
immediately after the rollback replacement. Retry preserved both the source
and unrelated dirty bytes. Git observations are limited to the approved
root. Select a repository root for checkout evidence. No parent directory
discovery, physical document relocation, synchronization or personal migration
is authorized by this fixture evidence.

## Reproduction

macOS 26.6.2 ARM64, Python 3.13.8, uv 0.11.7, Dulwich 1.2.21,
Pydantic 2.14.4, Typer 0.29.3, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1.
The scoped suite passed 112 tests. Lint and formatting passed for nine files,
and strict typing passed for the seven product modules. These are local
source and synthetic integration checks. Distribution and platform release
evidence remains separate.

```sh
.venv/bin/pytest -q tests/integration/test_{workspace_inventory,package_recovery,project_lifecycle,alveo_migration,workspace_binding,workspace_cli,workspace_sources,workspace_list,attach_ownership}.py
modules=(src/alveo/{bootstrap/{lifecycle,migration,inventory},storage/backup,cli/{workspace,bootstrap,workspace_recovery}}.py)
tests=(tests/integration/test_{workspace_inventory,package_recovery}.py)
.venv/bin/ruff check "${modules[@]}" "${tests[@]}"
.venv/bin/ruff format --check "${modules[@]}" "${tests[@]}"
.venv/bin/mypy "${modules[@]}"
```

### SHA-256

```text
80f0d5075bd4cb395d7a60cfb90d099d62e9aafce9a35dffd671bc8ff85e631f  specs/001-platform/spec.md
4da9a02d4915af4b358039f7419bd6919f896cf7412603c8d257f24c3e4bc109  specs/001-platform/plan.md
47716b5fc58e75a3167253068cd6390156f2606fc87c2479db62bd69da1510fc  src/alveo/bootstrap/lifecycle.py
d3486683e69238d8c37d8ee6374cac62fb0f15959c6b0dc903a493527942f5a7  src/alveo/bootstrap/migration.py
030671815b1018bf157addb96d37a993f279e6d479854a34578f81ba4f496f81  src/alveo/bootstrap/inventory.py
002270fcc0e8e1b2044b1a7b01aae9c51644acaf6f47a4c711bad696b6a5a05f  src/alveo/storage/backup.py
eb8e9cec4a9876f0daa9c9644f3c5e441c15a7ea93220ab1457715011b9f5d18  src/alveo/cli/workspace.py
585f80ed3309b2f2331d960e33095dbb6f5dad71fbbcef14390f111cd3966c89  src/alveo/cli/bootstrap.py
34c6ac6942dca9bcfd5a388485ef38a7ef2a47b4fd0f299f2000e9d43a6b5fe5  src/alveo/cli/workspace_recovery.py
df9a9e6142ae10b490f656624cfcdddd1a82d66e8c422c9ab91d2629f63f6ecb  tests/integration/test_workspace_inventory.py
cf0c115e49536d21e8f038f6c2d97290f1baf58957d9a5b84c6e8db639adf332  tests/integration/test_package_recovery.py
```

## Installation check with two ALVEO builds

The additional macOS ARM64 check used the previous ALVEO wheel
`0a53db0ed8056f28539b71cf43c6fbd6db47e8ea2569b5bc30ff564bc8386c93`
and the new wheel
`96821d0904bb049e88108e6448bc3b33c1276625b6d4cec3105bd17a86e01e65`.
Both are development builds labelled 0.1.0.dev0. Their contents differ.
The commands in [package maintenance](../../../docs/cli-guide.md#reversible-package-maintenance)
installed both with offline uv 0.11.7, precompiled bytecode, copy mode and
their corresponding locked constraints in separate physical private folders.
A third CLI previewed and approved the replacement. The old launcher resolved
to the new executable. That launcher bound a synthetic vault, inspected the
selected note and applied separately approved backup, attach and rollback
steps. The Workspace binding returned to its original bytes. The note was
unchanged. The recovery command then restored the previous installation
with its own approval. The launcher resolved back to the original executable
and returned the expected version.

The distribution check also installed and removed the source archive
`0d1184b7ef077a010e20efa4830f111e9879c2d1a4f1199a6717978f440fb996`.
All 175 Python files in both artifacts matched the source checkout byte for
byte. The CycloneDX SBOM had SHA-256
`9acc49234266cd5f9d85732f9dedb09db438298afc3f9e5e0587eacf65f45c73`.
No machine-wide tool or personal Workspace was changed.

## Integrated regression

On 2026-12-12, `sh scripts/check_distribution.sh OUTPUT` ran offline in
a separate locked environment with the Sidecar, MCP and registry extras
and the pinned Spec Kit 1.5.0 tool environment. The initial collection
passed 1,916 tests. The final rerun with the additional workflow regressions,
`python -m pytest -q -rs --tb=short`, passed **1,919** tests with zero skips.
Ruff lint and formatting, mypy, the OpenAPI comparison and `git diff --check`
passed. Both CI definitions parsed locally. Hosted CI and external provider
sessions were not run.

Related checks cover [worker and disclosure policy](../../002-security/evidence/access-boundaries.md),
[Spec Kit dispatch](../../003-canon/evidence/local-provider-dispatch.md),
[the operator terminal](../../007-sidecar/evidence/operator-terminal.md) and
[Operation completion](../../009-learning/evidence/operation-listener.md).
