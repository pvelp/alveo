# Dashboard, usage and paired retrieval evidence

Checked on 2026-12-12 with macOS ARM64, Python 3.13.8, SQLite 3.54.1,
uv 0.11.7, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1. Working tree based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. File digests below identify the
local changes. The focused run passed 35 tests including the 26
[resolver checks](context-resolution.md).

```sh
.venv/bin/pytest -q --tb=short tests/integration/test_workspace_context.py \
  tests/integration/test_workspace_dashboard.py tests/integration/test_context_usage.py \
  tests/acceptance/test_context_benchmark.py
.venv/bin/python tests/acceptance/benchmark_context.py
```

## T008

Four integration checks used a registered disposable Git project and a plain
vault. YAML frontmatter parsed, every Markdown link resolved and the selected
Spec Kit task count advanced from 1/2 to 2/2 on a new, approved generation.
Without task evidence progress was unknown. Preview made no generation.
The original dashboard, a manual edit, vault settings and a competing
destination survived. Tests rejected stale approvals, generated and sensitive
links, links through symlinks, traversal and private inputs for shared pages.
Shared pages include only navigation and unknown values. No Obsidian plugins
or live application were needed. A failed stage may leave a private directory
for owner inspection. [Usage](../../../docs/cli-guide.md#publish-a-workspace-dashboard)

## T009

Two tests exercised a current owner context, duplicate references, exact
source fetch and optional text. Verified cold and warm estimates and digests,
a real cache hit, revoked access, policy change and assignment scoping.
A synthetic owner-supplied report preserved zero token and credit fields and
unknown cost separately. Wrong digest, adapter, negative and boolean values
failed. The command starts a new process-local resolver on each invocation.
[Usage](../../../docs/cli-guide.md#inspect-a-workspace-task-context)

## T010

The owner selected **all authorized documents in full, once each, with the
same limit**. Both arms used the same registered assignment, synthetic
[documents](../../../tests/fixtures/context_benchmark.json), reader, access
predicate and 4,000-token ceiling. Every baseline fitted in full. Each complete
document or selected passage counts as ceil(UTF-8 bytes / 4) using
`utf8-bytes-div-four-ceil-v1`. The heuristic counts initial text only.
No transport framing or metadata is charged to either side.

Each arm had to include the full policy, role, brief and task, plus one specified
current fact from every preset document. A fact counts only when the cited
original lines exactly match the text and include the expected fact from that
source. Completeness is covered constraints divided by expected constraints.
Accuracy is valid citations divided by all citations. Negative checks detected
an altered quotation and a missing rule. The measurements evaluate retrieval
on documents with authored summaries. They cannot establish generated answer
quality or savings on arbitrary repositories.

| Task | Full | Selected | Reduction | Constraints met in each arm |
|---|---:|---:|---:|---:|
| Marketing research | 498 | 273 | 45.18% | 7/7 |
| Copywriting | 562 | 277 | 50.71% | 8/8 |
| PM status | 522 | 269 | 48.47% | 8/8 |
| Feature development | 609 | 283 | 53.53% | 9/9 |
| Security review | 476 | 265 | 44.33% | 7/7 |
| Technical writing | 461 | 261 | 43.38% | 7/7 |

The [initial run](context-benchmark-initial.json) yielded 33.53%, below the
40% goal. Articles and prepositions alone retrieved historical paragraphs.
After filtering common unquoted words and tightening summary selection, the
[repeat](context-benchmark.json) yielded **46.82%** with unchanged inputs.
For each case use 1 − selected / full. Sort all six ratios and average the
two middle values before rounding. Both arms satisfied 46/46 constraints with
100% citation accuracy and zero missed constraints. Both had zero repeated
document reads and zero model calls. The packaged role is in memory.
Provider tokens, credits and cost are unknown.

The JSON files retain source digests, inclusive line ranges, document reads,
timings in nanoseconds, quality and usage per pair. Timings are descriptive
single observations. The baseline separately revalidates the assignment
on each fetch. No speed comparison is inferred. Three acceptance tests
check the rubric, budget, target and reproduction of every non-timing
field in the final report.

## Verified inputs

| File | SHA-256 |
|---|---|
| `src/alveo/knowledge/usage.py` | `45df13df7cf7196e3bee90d754eefd8b0cefd5fdf3c64330a58cfac55c82622d` |
| `src/alveo/knowledge/dashboard.py` | `ba97d69a5b00f708a21a325b4579a024cda122aea0756268a7bdd0324f3012c2` |
| `src/alveo/cli/knowledge.py` | `d4c9decf0abe50102122d0b3cbe8b2f05bf7f539837925dbd0c81fd00c846df4` |
| `tests/acceptance/benchmark_context.py` | `8be28ac7ea2e34a785f0faf61888f4274e3c64a4e610c3c26502ab1fac6818f4` |
| `tests/acceptance/test_context_benchmark.py` | `6ea9c22682ea85b2d89ceb080d041ddc1fc48dac3ff1c3543fc899ff6baab3a3` |
| `tests/integration/test_workspace_dashboard.py` | `3e9d7f58590ba4b7d485749cf5f001f550368eb10c9bbc3912b2dc623ca3b512` |
| `tests/integration/test_context_usage.py` | `be9bb928391cf5ced745c92bfa1371006b62d2dfceff20ab3d63e052e18f7a69` |
| `tests/fixtures/context_benchmark.json` | `ebe5c905a94cbbfd80ce51f73295f767e5998473687aefca86be0475c4037be1` |
| `src/alveo/context/resolver.py` | `0c52e84f7105709e8d4984af8e1f19ab2f9a238f081117b55d1dad45551a20c9` |
| `specs/008-knowledge/spec.md` | `33d02a78f12f6391f943801c8c52da7871c19462a53535468d06f00141133d08` |

## Integrated verification

The offline distribution check below used an isolated environment, temporary
journals and loopback. Ruff, formatting, mypy and OpenAPI regeneration passed.
All 1,801 tests passed without skips, including the
[local transport](../../007-sidecar/evidence/local-reviews.md) and
[manual exchange](../../006-runtimes/evidence/file-exchange.md) suites.
The wheel contained the same 166 Python source files byte for byte.
Both artifacts installed via uv, passed the CLI and SQLite WAL smoke checks
and uninstalled. This is local macOS evidence only.

```sh
verify_dir=$(mktemp -d)
export UV_OFFLINE=1 UV_PROJECT_ENVIRONMENT="$verify_dir/env"
export UV_PYTHON="$PWD/.venv/bin/python"
sh scripts/check_distribution.sh "$verify_dir/artifacts"
```

| Artifact | SHA-256 |
|---|---|
| `alveo_cli-0.1.0.dev0-py3-none-any.whl` | `0a53db0ed8056f28539b71cf43c6fbd6db47e8ea2569b5bc30ff564bc8386c93` |
| `alveo_cli-0.1.0.dev0.tar.gz` | `925a0093f757a03912086e471da4504a943d4abc46b82c6501ecf0494ef0734a` |
| `sbom.cdx.json` | `b97151f1700aecab3523e4fa203c30f2f8d54f8cfc9e5c69392ab521fa7ce0b3` |
