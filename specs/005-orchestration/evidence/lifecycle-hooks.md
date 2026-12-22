# Scoped lifecycle hooks

[005/T011](../tasks.md) covers [FR-005-011](../spec.md).
[Event sources and CLI options](../../../docs/journal-hooks.md#choose-the-event-to-observe)
describe the supported producer boundaries. This extends [request replay](local-request-runs.md#request-hook-replay)
and [scheduler replay](../../011-release/evidence/verified-wizards-and-journal.md#verified-foundations).

## Verification

On 2026-12-12, 175 tests passed without skips in the focused suites below and 31
team decision tests passed separately on macOS ARM64, Python 3.13.8, SQLite 3.54.1,
pytest 9.2.0 and uv 0.11.7. Ruff 0.17.7 passed lint and formatting and mypy 2.4.1
passed strict checking on the affected modules. The working tree was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.

- Owner-approved attachment and reattachment create distinct registration-bound
  events. Reapplying a policy produces no duplicate attachment. Local requests,
  scheduler events and receiver outcomes use the durable replay checkpoint.
  Tests include a real SQLite lock, an interruption before a checkpoint, excessive
  causation, policy replacement, authorization failures and bounded retries.
- A team review request records one scoped digest. Both proposal and approval
  request subscriptions observe that event once. No choice or lease is recorded.
  Broker subscriptions distinguish a dispatch claim from receiver confirmation.
- Knowledge reconciliation reports stale output and actual file or specification
  changes. An unavailable source produces no change claim. Leased context
  compaction retains only a digest in its receipt and omits role examples.
- Owner policy can veto private experience captures and structured observations.
  Installing a veto between validation and commit blocks the retried operation.
  Replaying an attempt cannot write experience. The private Skill test separates
  sanitized intake from reviewer, grading, human and release signatures. A Power
  proposal and intermediate decisions do not count as a Skill release.
- Review regressions reject context and memory receipts relabelled with another
  registration. The Skill release projection verifies the four ordered predecessor
  links, independent actors, shared policy and exact candidate and procedure.
  Signature authentication stays with the original promotion path. Historical
  replay requires no new authority file and cannot confer current rights.
- The release verifier remains read-only by default. An explicit recording request
  for a verified private candidate appends one receipt under the checked journal
  head. Changing an input invalidates verification. No publication occurs.

The tests exercise the local trusted coordinator and built-in declarative handlers.
Post-hook labels describe committed transitions, including historical approvals and
uncertain outcomes. Only the synchronous guard can veto a write. No external
subscriber, arbitrary executable hook, host credential or remote delivery was used.

## Reproduce

```sh
.venv/bin/pytest -q --tb=short \
  tests/orchestration/test_hook_replay.py \
  tests/integration/test_context_assembly.py \
  tests/integration/test_experience.py \
  tests/integration/test_release_gates.py \
  tests/integration/test_knowledge_reconcile.py \
  tests/integration/test_learning_promotion.py \
  tests/orchestration/test_effect_crash_windows.py \
  tests/integration/test_local_request_runs.py \
  tests/integration/test_learning_sanitization.py
.venv/bin/pytest -q --tb=short tests/orchestration/test_team_decisions.py
```

| Reviewed input | SHA-256 |
| --- | --- |
| `src/alveo/orchestration/events.py` | `9a549ddc782843b1d4a03c62d988f52801df95681bd17d921cdb1d57bec45f5b` |
| `src/alveo/orchestration/hook_lifecycle.py` | `d3d516e192aa9558cf079ee1391b19cfaa013a9471e86e0cf5777c49d4e3c329` |
| `src/alveo/learning/experience.py` | `1022a82ee7f6b8107e3a66519f057613885aee2e057f64cce654999a15cfb3dc` |
| `src/alveo/cli/audit.py` | `584f809c0d9e010b0c9fa22980fee5a44f8974ec521f6b25b89341bf7ec249e5` |
| `src/alveo/cli/hooks.py` | `f0da52fd57deb70d5ae4b617b9146e2331cf62d8616e0d0558ecdad3d2c8675e` |
| `src/alveo/quality/release.py` | `a2a60e0b747e8647ea1757e1ec9ce81c837d7621cf1f66fdf6c7a18102f9357a` |
| `src/alveo/context/assembly.py` | `2e7e0e45239c1cbe8efcfef7bd72faec3715b17936e1d59cfb976b30516813bd` |
| `src/alveo/knowledge/journal.py` | `bd92409537592fa8cc0f236604c433bed728e9574c7e459beb17ff3c247f02d9` |
| `src/alveo/knowledge/reconcile.py` | `9c33d30597295621e15c4350f1cba20e153e960b36c88d42b7f4dd6465a6e993` |
| `src/alveo/cli/team_decisions.py` | `9e22910671e16718b104537409c24ce263b0bd3d803ccd13fcd02f7d237878b6` |
| `tests/orchestration/test_hook_replay.py` | `0e79cd9b805b26b982ea277a60ea5e672d2d694a87ee411aab2f0b4faa2f54aa` |
| `tests/integration/test_context_assembly.py` | `52ae374dd9137edf495a2b4ce14464a88e0653f7b39056fa6cf334789d5921ac` |
| `tests/integration/test_experience.py` | `c2a737fd56f6ed34b34ac994515615fd67e6e52c210d20983e8c519a77fdf9b3` |
| `tests/integration/test_release_gates.py` | `1a45ed29d5701f0649de546cfffc5d0950f159aead8947fef5e06215f303bfdc` |
| `tests/integration/test_knowledge_reconcile.py` | `9e5369ba43f2b2ad6587a7619cce3681e7337e35a7fed685f5ebb8b3ff1efe87` |
| `tests/integration/test_learning_promotion.py` | `4521fc8156f62f97e7c7ef5e640422779b913e435545953c8f1c705b576bb87e` |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
