# Resolving a stale integration with owner edits

## Private merge and retest

Local verification on 2026-12-18 for [T047](../tasks.md#us2--successive-coordination)
and [FR-005-036](../spec.md#us2--coordinating-successive-waves) under
[ADR-052](../../../docs/project/adr.md#adr-052--milestone-coordination-and-owner-checkpoints).

Use the task ID of any member of a stale integration. For repeated task
numbers, add `--feature specs/NNN-name` to both commands. For a Markdown
request, pass its relative path as the task.

```sh
alveo team resolve --root ROOT --store STORE --task T001
alveo team resolve --root ROOT --store STORE --task T001 --approve-plan DIGEST
```

The first call displays the exact selected files, combined changes, tasks,
worktree and test profile locally. It includes the private project check
or Astro inventory when applicable. Only the digest of that fresh preview
can reserve a single retest. Check every task together. One ambiguous edit
stops the entire operation for manual review.

The second call journals a claim before creating a fresh private Git worktree
with the current files as its base. It rechecks the approved inputs,
registration, cancellation, test identity, private artifacts and journal before
running the same offline profile on the combined bytes. It verifies the
worktree again before recording the result. The owner checkout, checklist,
original integration and approval requirements remain unchanged.

Run the first command again to inspect the receipt without repeating tests.
`team resume` keeps the delivery stale and shows a summary in
`delivery[].conflict.decision`.

| Decision | Required action |
|---|---|
| `needs-retest` | Review the private merge preview and decide whether to authorize one isolated run. |
| `manual-review` | Inspect an ambiguous edit or a failed combined test. No new patch is returned. |
| `reconcile` | A claim has no confirmed result. Inspect the worktree and journal. Never repeat the reservation. |
| `needs-independent-review` | Inspect the private patch and obtain a fresh independent review through a new assignment before separate acceptance. |
| `unavailable` | Recheck the selected inputs and evidence. The comparison or result could not be verified. |

### Independent review follow-up

A claim without a verified terminal record holds the original task and
intersecting code scopes. This also blocks acceptance if the owner
restores the original bytes. An unrelated chat observation invalidates
an unused approval. For a completed retest, the first later chat event
links back to the original reservation cursor. Reading the receipt
uses that cursor and revalidates the current evidence and worktree.

The review exposed reassignment and acceptance during an uncertain
merge and loss of completed receipts after independent chat activity.
Five failing cases reproduced both findings. One more failing test
showed that a malformed result could release the hold. A seventh case
checks that a valid completed retest permits a new review assignment.
All seven passed in 8.55 seconds with the same local setup below.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_chat_resolution.py tests/integration/test_chat_conflicts.py \
  tests/integration/test_chat_accept.py tests/integration/test_chat_delivery.py
```

The four suites passed all 85 checks in 84.78 seconds. Ruff lint and
formatting passed for the four files below and mypy passed on the three
product modules. The SHA-256 values identify the files at the start of
the post-review regression during parallel development.

```text
6628ee4a848e906672db0fb458d3065141db4c0738ad1e808edc4939ec2e41ec  src/alveo/orchestration/chat_conflicts.py
f69714b33d99acc0ef2f3dc2248cac05b32561c6a277e9b277cc1a72a7487247  src/alveo/orchestration/chat_delivery.py
7a78d7cef11e6f2443f0477304ef057da51b9dc5ae12fe35171109c0bf533ddb  src/alveo/orchestration/chat_accept.py
7369be21538e4e05745f460542acda3383411316c390330cd772e7f0b35231e1  tests/integration/test_chat_resolution.py
```

### Verification on disposable projects

The installed wheel and local CLI initially rejected the missing command.
Two further tests detected omitted command and inventory details in the
private preview. After implementation all 31 focused tests passed in
32.03 seconds. They exercised local Git, a private SQLite journal, synthetic
chat observations and simulated test runners. The wheel test verified the
read-only preview. Retests used the in-process CLI.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_chat_resolution.py tests/integration/test_chat_conflicts.py
```

The broader runner regression before the last two preview cases covered
the above suites plus chat acceptance, delivery, coordinator, Balanced,
Astro, project, web and frontend delivery. It reported 165 passes and
four skips in 100.06 seconds. The skips require local Docker or prepared
web and browser tools. No live container, account, chat or project operation
is claimed. Ruff lint and formatting passed for the five files below.
Mypy passed on the three product modules.

macOS ARM64, Python 3.13.8, pytest 9.2.0, Apple Git 2.50.1, Ruff 0.17.7
and mypy 2.4.1. Working tree over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
SHA-256 digests at verification time follow.

```text
7af7e47faa0446a08f47ca18a08f57f3e5a7c344217a4de79ab1d33cb092e39c  src/alveo/orchestration/chat_conflicts.py
24117dccd5d24a56115c0f1358a079db1bfae9951fd013dd8fa78d4391f33954  src/alveo/orchestration/chat_delivery.py
4e7d257c1ec4b69d9fb38cb6fb86fc36b4f039c851aac87711f54aa68d6108d3  src/alveo/cli/chat_conflicts.py
512e4311593f3a0f01db16daf11d71ab42eb85a587915261cdd5f0f645dfa9fd  tests/integration/test_chat_resolution.py
009373862d0d95bd4b0e0ae81524a681511def551461bce756375415b0310777  tests/integration/test_chat_conflicts.py
2ce8ccf111c1cd1bf3154e339f40ef8316d4d07f53baa84bf4340ad8eff273e7  specs/005-orchestration/spec.md
afdc50869dfe015622de0a9db36fdc7d11106cb3ffa5efb715b0cb3e7cd8f77a  specs/005-orchestration/plan.md
```

## Historical read-only comparison

Focused local evidence for the read-only part of [FR-005-036](../spec.md#us2--coordinating-successive-waves)
on 2026-12-15. At that time T047 remained open and ADR-052 was proposed.
A candidate required a newly authorized revision, isolated
tests, independent review and a separate acceptance decision.

When a pending integration fails its ordinary acceptance preview, `team resume`
keeps the delivery stale and shows a conflict check. In JSON, the optional
`delivery[].conflict` object gives a decision and the number of overlapping
files for the entire integration. Multiple rows for that integration share
the same count.

| Decision | Meaning |
|---|---|
| `needs-retest` | Owner and proposal edits are separated by unchanged lines. Check the combined behavior in a fresh assignment. |
| `manual-review` | The edits touch, line placement is ambiguous, conflict markers remain or the candidate exceeds the comparison or patch limits. Review the changes manually. |
| `unavailable` | The comparison could not establish the necessary evidence. Check the original task, files and private artifacts. A zero count here means unknown. |

The comparison reads the original selected bytes from the integration's private
base. It checks each source digest, task and role binding, individual test and
review evidence, the integrated snapshot, test profile, patch bytes and
worktree. Only files actually changed by the proposal may have drifted.
The same scope is read again before reporting a candidate. Python's
`difflib.SequenceMatcher` compares at most 1,024 lines per input file, within
the existing code snapshot limits. Changed occurrences of repeated lines or
moves are left to manual review. Candidate bytes stay in memory. The check
does not run proposal code, start Git, write a patch or record a decision.

## Verification

Disposable projects used local Git, synthetic chat observations and a simulated
test runner on macOS ARM64 with Python 3.13.8. The working tree includes edits
over `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/python -m pytest -p no:cacheprovider -q --tb=short \
  tests/integration/test_chat_conflicts.py tests/integration/test_chat_accept.py \
  tests/integration/test_chat_delivery.py tests/integration/test_coordinator.py
```

All 85 tests passed in 58.83 seconds. The 15 conflict cases cover unchanged
approval requirements, exact CRLF and missing final newline preservation,
group-wide escalation, conflicting edits, ambiguous deletions, concurrent
edits, changed context, evidence tampering and mismatched test identity.
The initial tests exposed a missing report, ambiguous deletion alignment,
an unchecked second read and a foreign test reference. Ruff lint and
formatting passed for the three modules below and their new test. Mypy
passed on those modules. These checks cover no live host or new authority.

SHA-256 digests for the focused comparison and its inputs follow.

```text
b2c7ba025f0edd07e49f755d3f62b122912078bacad1a9c9565691365d519b8b  src/alveo/orchestration/chat_conflicts.py
be7877303b1ad6ba39f26beda4812a98c4e1ae766a24e65f06e4ae0644026328  src/alveo/orchestration/chat_accept.py
e822e7b807f6ebe6ee3efa400ec643d8b142f66487cad3f9ad3cafcd412c4858  src/alveo/orchestration/chat_delivery.py
009373862d0d95bd4b0e0ae81524a681511def551461bce756375415b0310777  tests/integration/test_chat_conflicts.py
8183e0cf5440be2c6ae150ee056c11102da8ebbc61d09fa2a17755546ee88e62  specs/005-orchestration/spec.md
f5c17ac6c707c7c58982a7d22400b6180b7dce7ec673dff742ed3b6ed9b01aeb  specs/005-orchestration/plan.md
bc01c035b6bf5ab6984ef18b049193bd706383086d103564206b6114d78039ed  src/alveo/orchestration/coordinator.py
43e94a6111f86197b8cf636ceb5f8de8d4897a71a3c9d384495fbe401597a703  src/alveo/cli/coordinator.py
```
