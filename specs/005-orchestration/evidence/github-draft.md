# Reviewed draft pull requests and CI follow-up

Local implementation evidence for [T050](../tasks.md#us2--successive-coordination)
and [FR-005-036](../spec.md#us2--coordinating-successive-waves) on 2026-12-18
under [ADR-053](../../../docs/project/adr.md#adr-053--explicit-host-navigation-and-reviewed-ci-follow-up)
and [ADR-054](../../../docs/project/adr.md#adr-054--fewer-coordinator-round-trips-under-existing-grants).

The [GitHub command](../../../docs/github.md#create-one-reviewed-draft-and-follow-its-ci)
previews an open canonical task with a title, body, marker and digest.
The offline preview grants no action. The connected plan adds the exact
operation, client executable identity and private journal sequence. It
binds the registered task inputs, account, repository name and node ID,
visibility, both branch names and commit SHAs, required apps and checks.

An approved creation verifies the remote preimage and records a durable
reservation before the mutation. One project can reserve a given repository
ID and head branch once. Reconciliation and CI inspection each consume a
fresh, read-only approval. The check report is advisory. Neither success
nor failure authorizes a repair, merge or task acceptance.

## Verification

The working tree was based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
Tests ran on macOS ARM64 with Python 3.13.8 and pytest 9.2.0.

```sh
.venv/bin/python -m pytest -q tests/integration/test_github_{ci,link,draft,transport}.py --tb=short
```

All 48 tests passed in 10.77 seconds. The offline preview and synthetic CI
snapshot also ran from a temporary wheel installation without provider
commands on its PATH. Ruff 0.17.7 passed lint and formatting on the nine
Python files below. Mypy 2.4.1 passed on the five source modules.

The connected tests substitute a synthetic executable lookup and subprocess
response. They exercise the CLI, local task and private event store with
the fixed gh argument vector and GraphQL variables. Cases include a changed
binary or input, mismatched account, repository, visibility and head,
approval replay, a timeout after creation, interrupted receipt storage and
repeated reconciliation. A test exposed substitution of another draft
after mismatched readback. The journal now records the returned ID and URL
before readback and requires both again during recovery. Missing, truncated,
ambiguous and mismatched check contexts fail closed. Logs stay outside the
journal and result. Only the exact head, state and ordered outcomes enter
the CI result event.

Independent review found two gaps. A missing canonical plan still allowed
preview, and restoring an older database could make an already consumed
approval valid again. Both failures were reproduced before the fix. Draft
planning now requires a complete canonical feature. The private journal
keeps an independent, atomically updated checkpoint of its latest GitHub
event. Missing, older or inconsistent database state blocks new calls.
The tests also cover loss of the checkpoint, a failed checkpoint write
before dispatch and replay of a CI read after database rollback.

## Limits

No live gh process, authentication, API request or remote write ran.
The actual GraphQL schema and client behavior require separate live
qualification. A remote branch can move between preflight and creation.
Use this path only when the owner can keep both refs and account stable
through readback. An uncertain result leaves the reservation blocked.
The caller must protect the trusted executable, account configuration
and original private journal. Simultaneous rollback of both the checkpoint
and its database cannot be detected locally. Reconcile remote outcomes
before reusing restored state. The digest identifies a decision and cannot
authenticate an operator. Approval belongs to the owner.

## SHA-256 of tested files

```text
46f9270cd465480552aec6a90b2497d1edcb25dcf0e88f26e9b644b51d7b211f  src/alveo/cli/github.py
9d1e50c035541f510743a03a0dcff615d131f15dcf465de3299b2ac92c3b185b  src/alveo/providers/backlog/github.py
7c073126093a008a02e050af610866c77404e9da47ac5cd79ec7eb4d86c3796f  src/alveo/providers/backlog/github_ci.py
b6a7c1706e3484c9df8b505d03994c6ccd0fce9b4ad3bc8e189cf9b0911c4428  src/alveo/providers/backlog/github_draft.py
355603a9512fa55a8698a00340528161c3f7a9bc63267ecf1bd97d021bd6fc79  src/alveo/providers/backlog/github_transport.py
22004415515b0c57ac838de2f126509df6b5f2288188ea9891bbd3e64a2a03fa  tests/integration/test_github_ci.py
07f7610ab69ba64a0bda3c3ad5efe1af0e0ed22de1ddd809fda987753157808d  tests/integration/test_github_link.py
168616a160bd2cb6ee8105197799ce207ad38a893de2a05afb038042d3a25412  tests/integration/test_github_draft.py
a17f2e99c904d74984a7b0e8fb664d7513c03f3dfb2e20719f4bb2cf0860360f  tests/integration/test_github_transport.py
358bd9e926f95cea986e5ae56bcef39b923c2bd3fe18c93207dcb35240c94ba5  docs/github.md
2ce8ccf111c1cd1bf3154e339f40ef8316d4d07f53baa84bf4340ad8eff273e7  specs/005-orchestration/spec.md
```
