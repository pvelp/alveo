# Chat delegation verification

2026-12-14 · macOS ARM64 · CPython 3.13.8 · Spec Kit 1.5.0 ·
[ADR-036](../../../docs/project/adr.md#adr-036--coordinator-assignments-and-task-scoped-codex-subagents).

## Reproducible checks

Use the locked environment with prepopulated uv dependencies, temporary
loopback listeners and isolated installation directories.

```sh
python -m pytest -q tests/contract/test_assignment_defaults.py \
  tests/contract/test_ai_bootstrap.py tests/integration/test_openbot_batch.py \
  tests/integration/test_connect.py tests/integration/test_setup_parity.py \
  tests/contracts/test_power_catalog.py tests/acceptance/test_documentation.py \
  tests/integration/test_chat_delegation.py tests/orchestration/test_batch_selection.py \
  tests/orchestration/test_batch_journal.py tests/contract/runtimes/test_desktop.py
```

The initial full regression passed 2,682 tests with 14 optional integration
and live checks skipped. After the review fixes and new regression tests,
all 192 focused checks passed. Ruff check and formatting passed. Strict mypy
passed on 212 source files. SHA-256 prefixes for the reviewed working tree
are `6637403032b82742` (specification), `7b5bc3aec96ae90b` (delegation),
`3ff7532671c7331f` (run CLI) and `651bf907eec8807b` (project Skill).

- **T021** — Default onboarding and batch help omit spending questions.
  The legacy bootstrap Skill and its Architecture Power now use patch
  revision 1.0.1. Explicit unsupported price and token limits still prevent
  Desktop sends. The regression includes the full [batch evidence](openbot-batches.md)
  test selection for T017–T020. It uses disposable OpenBot clients.
- **T022** — Tests cover both Markdown and Spec Kit parents, ready tasks,
  role membership, scope aliases and overlap, attempts to add tools or
  dependencies, malformed input, project capacity and hard limits.
- **T023** — Two concurrent claims produce just one reservation. Duplicate
  use, cancelled parents, stale input and missing history are blocked.
  Restart inspection uses the original journal. A partial or unknown result
  cannot close the group. Failure blocks the group. Complete replies go
  to review. Acceptance and task status remain independent.
- **T024** — The installed wheel passed the documented preview, claim,
  restart inspection and reported completion sequence. The Skill covers
  coordinator routing, the existing owner-confirmed OpenBot command and
  Codex host delegation. Review identified cancellation, project-kind,
  history loss and host restrictions. Follow-up review confirmed the fixes.
  Rolling back a valid database requires manual host reconciliation.

## Live host exercise

The owner separately approved one synthetic two-part group for a disposable
Markdown project. The coordinator used the preview and claim in this chat.
The native host received the exact menu and motion prompts in fresh
subagent contexts before either result was collected. Menu suggested
visible focus and bidirectional keyboard traversal. Motion suggested an
immediate jump under reduced motion and keyboard verification. Neither
worker invoked tools or modified project files. Both returned text.
The original parent digest was unchanged after collection.
The coordinator reported both outcomes to the private journal, which
returned `review` and `accepted: false`.

- Group SHA-256 `3aa1fd12eedc7cfbff4eb1fee7bb3240eeb62b7cd6f52548426ecc20534619e4`
- Parent SHA-256 `a70c9ddf13bcde73f8d2cc16d1265ceac5debe38c8b2be7990eb697b8b43fea2`

This exercise preceded the final guard changes. It demonstrates the host
handoff and response path. It does not establish a tool sandbox, enforce
recursive delegation restrictions, verify automatic Skill discovery in a
new UI session, or qualify a live provider. The final Skill requires a host
with verified restrictions and capacity. If unavailable, retain the work
with the employee. The CLI itself never starts UI agents.
