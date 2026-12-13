# Durable effect recovery

[005/T009](../tasks.md) covers [FR-005-009](../spec.md) and the
[effect protocol](../contracts/state-transitions.md#effect-protocol).
The local coordinator uses the existing scoped approval and event journals.
The reservation stores the intent, grant, admission and lease. A claim commits
before delivery. A pending claim continues to hold resources after a restart.
Only a verified observation can consume the grant or permit a bounded retry
after a late-delivery fence.

## Receiver boundary

The host supplies an independently qualified adapter. The approved preview
binds its qualification digest, account, action, resource including expected
version and audience, and payload digest. The adapter receives the stable
effect key and claim ID. The coordinator requires a callable outcome lookup
before sending, checks the resource lease and rechecks the journal head after
the claim. A missing result leaves the claim unresolved. Recovery calls only
the lookup. Without an adapter, an authorized independent coordinator must
reconcile verified evidence through the manual observation path.

The test starts a separate sender process with an independent receiver
database. The sender exits abruptly after reading the committed receiver
result and before appending the local receipt. A reopened journal rejects a
second dispatch and a changed receiver. Two reconciliation calls leave one
receiver update and one local receipt. A separate regression reproduced and
then blocked delivery when the owner revoked the grant between claim and send.
Independent review also identified permission drift across audiences. The
regression reproduced unauthorized receipt consumption, then verified that a
different audience cannot reach the lookup. A changed resource version under
the approved audience still permits observation. The receiver fixture checks
expected-version forwarding. Actual version enforcement belongs to the adapter.

## File boundary

For an approved absent target the coordinator locks the pinned parent,
stages private bytes in that directory, syncs them, checks the preimage
and publishes with native no-replace semantics. It syncs the directory and
verifies the published identity and postimage. A racing editor kept its file
intact. An interruption after publication left a recoverable claim. A second
coordinator rebuilt the plan from the intent and selected receiver path and
recorded a receipt with independent delivery evidence.

For an existing file an editor can bypass an advisory lock. The coordinator
therefore returns a handoff that checks the exact preimage and proposed
bytes. The claim remains open until reconciliation. The Spec Kit provider
retains its own accepted-task handoff. No editor-controlled file is overwritten.

## Verification

On 2026-12-12, 99 local tests passed without skips on macOS ARM64 with
CPython 3.13.8, SQLite 3.54.1 and pytest 9.2.0. Ruff 0.17.7 passed lint
and formatting checks. mypy 2.4.1 passed strict checking on the implementation.

```sh
.venv/bin/pytest -q tests/orchestration/test_effect_crash_windows.py \
  tests/orchestration/test_leases_and_cancel.py tests/security/test_grant_lifecycle.py \
  tests/integration/test_canonical_task_updates.py
.venv/bin/ruff check src/alveo/orchestration/effects.py tests/orchestration/test_effect_crash_windows.py
.venv/bin/ruff format --check src/alveo/orchestration/effects.py tests/orchestration/test_effect_crash_windows.py
.venv/bin/mypy src/alveo/orchestration/effects.py
```

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/orchestration/effects.py` | `df33d5aa9168d73dc776c4b24bf3179c26ee29cbe2891bad7e5211054969cc50` |
| `tests/orchestration/test_effect_crash_windows.py` | `d008774d6c0b2c0c92311feea5086c7b9b0150ac9a8565bb751fe3723336a0ea` |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |

This is local protocol evidence. The host remains responsible for authenticating
the adapter and verifying receiver capabilities. Live providers, power loss,
other operating systems and restore admission require separate qualification.
