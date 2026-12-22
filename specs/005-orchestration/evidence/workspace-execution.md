# Scoped workspaces and implementation handoff

On 2026-12-12 the local coordinator checks for [005/T007](../tasks.md) and
[003/T011](../../003-canon/tasks.md) passed on macOS ARM64, Python 3.13.8,
SQLite 3.54.1 and uv 0.11.7. The working tree was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. The table below identifies
the reviewed changes independently of that base revision.

## Acceptance

- Two real Git repositories in a registered project supplied a dirty file,
  a shared input and a missing target. Each lease produced fresh private
  repositories. Only explicitly selected content was copied. The original
  dirty CRLF file remained byte-identical. New empty files and deletion
  remained distinct. Staging refused a modified read-only input, unexpected
  file, symbolic link, secret marker, oversized file, stale inputs, invalid
  owner directory and expired or cancelled lease. A changed integration
  preimage could not accept the staged bytes.
- Two scheduler instances on one local journal granted independent work
  and serialized read/write, overlapping write, differently named or
  differently cased path, logical resource and whole-feature conflicts.
  An unsealed legacy package cannot bypass the workspace exclusion.
  Private parents inside the source tree were refused, including a case
  alias on the test filesystem.
- The task, numbered phase and whole feature routes used the same parser
  as Spec Kit task inspection. Open members must match in order. Closed
  rows, fenced examples, crossing a commented phase heading and binding a
  revised phase to the previous run were refused. The authenticated lease
  delivered only selected IDs, the feature and the task source digest.
- The `project-gap-check` fallback distinguished an open task, a completed
  task lacking review, current independent review and a stale implementation.
  A different revision or an unlinked task left gaps. The report retained
  canonical digests and the review event ID without writing the backlog.
  See [the CLI guide](../../../docs/cli-guide.md#choose-a-task-phase-or-feature).

The local assignment uses the scoped executor because native enforcement is
unverified. The temporary repositories are independent change sets without
source history. They supply no process containment or permission. Neither
the preview nor staging performs a merge, push or runtime launch. Integration
and remote authorization remain separate from this evidence.

## Reproduction

The following selection ran 152 tests without skips. It includes the
[receiver](effect-recovery.md), [restore](restore-admission.md) and
[Superpowers](../../004-registry/evidence/superpowers.md) checks.

```sh
.venv/bin/pytest -q -rs \
  tests/orchestration/test_multi_repo_scopes.py \
  tests/orchestration/test_package_staleness.py \
  tests/orchestration/test_leases_and_cancel.py \
  tests/orchestration/test_effect_crash_windows.py \
  tests/orchestration/test_restore_and_ownership.py \
  tests/integration/test_scoped_sdd_execution.py \
  tests/integration/test_canonical_drift.py \
  tests/integration/test_superpowers_speckit.py \
  tests/contracts/test_superpowers_profile.py
sh scripts/check_distribution.sh "$(mktemp -d)"
```

With a prepopulated offline uv cache, the full run passed all 1,656 tests,
Ruff lint and formatting, strict mypy and the Sidecar schema comparison.
Both distributions installed, passed the CLI and portability checks and
uninstalled in separate tool directories. The two archives contained the
same 27 pinned upstream files including the MIT notice. The installed
`registry superpowers --profile codex-interactive` command returned nine
practice mappings in each separate offline environment. These are local
artifact checks without authenticated host execution or publication.

| Local artifact | SHA-256 |
| --- | --- |
| `alveo_cli-0.1.0.dev0-py3-none-any.whl` | `e477b8c196662342666dc74351dc3f4ad74a9fc892860aa0b45411bc4ac4f9f6` |
| `alveo_cli-0.1.0.dev0.tar.gz` | `05c6c1ae98cd8facdd62988c723df9df74583d0f1f73c1dab0f5cd890648acb9` |
| `sbom.cdx.json` | `8de5ce5568337b6cbf8d7b5663fd4ff3481d25b46dea65302c696935ec1f72d6` |

| Reviewed input | SHA-256 |
| --- | --- |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
| `specs/003-canon/spec.md` | `50203ca318b5d10347824ba345413a54f4a71d83608569091f5bfbefdde41020` |
| `src/alveo/orchestration/workspace_scope.py` | `6b7bdd150038c55adcb096300eff6c24f9c5b5a156cf87b266b86f1a654b6a46` |
| `src/alveo/orchestration/workspaces.py` | `c47001795e8d2924e904cd80d4a8d92b7d7bc4fcf6a95083df2181e50a6834a7` |
| `src/alveo/orchestration/scoped_sdd.py` | `debdb72199a343e702a2e50b175f4bbeb45ff841783438c2bfa6a96829438d18` |
| `src/alveo/orchestration/packages.py` | `4be33c95ece52e56d03f610f1397bc1506a1713ca357fb694ca9d3c60b91448f` |
| `src/alveo/orchestration/runs.py` | `aab39e128f089ca0661236dec3c4456063e9a60234948ee27a8599c4287d0fff` |
| `src/alveo/orchestration/scheduler.py` | `5bb098fa5fe412c7aded64cb4c4d577a95f7521501dd944ef4dbbfaab956751c` |
| `src/alveo/providers/specs/speckit.py` | `e114ce3a56bb26585101710ffb112d5ae7266822226bbee3fa9a8427d4ed5746` |
| `src/alveo/cli/runs.py` | `d5ab1dafd77fdb040665deb54aa4f78b452120c5c1c5c2204aaf57fd34bddb68` |
| `tests/orchestration/test_multi_repo_scopes.py` | `1f357e33523949e87ce167fb7d83c01181a00e9ede01fb10b3c49e866777fa64` |
| `tests/integration/test_scoped_sdd_execution.py` | `5624ca86d290f76f5c64d52960c749143f8276506007afd67a40406edca7ccb1` |
| `scripts/verify_distribution.py` | `0a035df5d1bd7e910416e0e305e86dba33a760f18a981ae87cfe5b0d87d7a9e8` |
