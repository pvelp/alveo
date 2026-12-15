# Comparing a stale integration with owner edits

Focused local evidence for the read-only part of [FR-005-036](../spec.md#us2--coordinating-successive-waves)
on 2026-12-15. T047 remains open. [ADR-052](../../../docs/project/adr.md#adr-052--milestone-coordination-and-owner-checkpoints)
is proposed. A candidate still requires a newly authorized revision, isolated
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
over the private development baseline.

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
