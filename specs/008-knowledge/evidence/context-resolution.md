# Local task context and retrieval

Verified on 2026-12-12 with Python 3.13.8, SQLite 3.54.1, pytest 9.2.0,
Ruff 0.17.7 and mypy 2.4.1. The working tree was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. File hashes below identify
the tested changes.

The first focused run failed to import the missing resolver. Further red tests
exposed missing session and fact support, an empty UTF-8 document with a byte
order mark that passed the initial check, and unrelated excerpts selected by
common words in English and Russian. The final focused run passed 26 tests.
The combined checks below passed all 81 tests, lint, formatting and type checks.

```sh
.venv/bin/pytest -q --tb=short tests/integration/test_workspace_context.py \
  tests/integration/test_workspace_employees.py tests/integration/test_workspace_sources.py \
  tests/integration/test_knowledge_acl.py tests/integration/test_release_claims.py \
  tests/integration/test_context_usage.py
.venv/bin/ruff check src/alveo/context/resolver.py tests/integration/test_workspace_context.py
.venv/bin/ruff format --check src/alveo/context/resolver.py tests/integration/test_workspace_context.py
.venv/bin/mypy src/alveo/context/resolver.py
```

## T006

Real private bindings for two synthetic workspaces with identical project IDs
exercised unique resolution, ambiguity and cross-workspace separation. The
resolver checked root membership, live permission, screened bytes and exact
digests. Tests covered denial before reads, changed sources, symlinks, invalid
locators, conflicts between declared obligations, missing and oversized
mandatory inputs and budget omissions. The assigned role was present once,
including when another source contained an exact copy. On-demand reads
required current authority. Excerpts matched the original lines.

Tests exercised all six task presets. Labels default to unknown. A trusted host
may attest planned, implemented or verified status against a current approved
source. A released label also requires an exact fact ID and statement from the
existing public release reader with live matching proof for this project and
workspace. Replacing the proof removed the label. This internal context does
not authorize publication. The owner CLI has no independent status authority.

## T007

Cold and warm runs had identical selection digests. Updating one of two optional
documents reused one entry. Access, budget, workspace and policy changes
prevented stale reuse. Duplicate content preserved both origins and distinct
obligations. Different requirements survived selection. Simulated FTS5
unavailability exercised the bounded text fallback with equal selections,
omissions and digest. Quoted terms remained searchable. Unsupported model
summary fields were rejected.

The resolver screens and reads current bytes on every request. It keeps derived
terms and offsets in process memory and builds an ephemeral FTS5 projection.
It accepts up to 128 inputs, 256 KiB per screened document and 4 MiB of unique
content including the role. Optional excerpts use at most three of the first
256 sections per document, each bounded to 4096 bytes. Longer individual
lines are skipped for optional retrieval. An authorized host can still request
the original file. The estimate rounds UTF-8 bytes divided by four up per
passage and excludes metadata. No provider measured tokens or cost here.

A local verifier exercised exact session continuity and an additive delta.
Cold starts, missing confirmation, wrong adapter, assignment or base revision,
and a revoked source produced a full current core. The test did not contact a
live provider. A host must authenticate session ownership, the active grant
and receipt of the approved base before confirming a delta.

| Path | SHA-256 |
| --- | --- |
| `src/alveo/context/resolver.py` | `0c52e84f7105709e8d4984af8e1f19ab2f9a238f081117b55d1dad45551a20c9` |
| `tests/integration/test_workspace_context.py` | `48683fc0702439176a14a8aec260482e147225797c9321677e8ee2ba0d6b7ae2` |
| `specs/008-knowledge/spec.md` | `33d02a78f12f6391f943801c8c52da7871c19462a53535468d06f00141133d08` |
