# Office request validation

2026-12-15 · macOS ARM64 · Python 3.13.8 · ADR-048

The initial tests failed without scoped export. Review found that reversing
the selection order produced a preview whose digest no longer matched
the serialized command. Sorting assignments before the preview fixed
the reproducer in both directions. The coordinator Skill now requires
the structured preview, fresh host metadata and an identical digest.
No fallback discards a pin.

The [tests](../../../tests/integration/test_office_assignments.py) cover
different projects and features with identical tasks, changed journal,
edits before and during preview, reversed choices, role override, active
threads, duplicate and overlapping tasks, extra input, blocked dependencies,
the 32-ID bound and matching replay on a clean wheel. Unscoped exports
remain compatible.

A local Chromium session loaded the HTML from a clean uv-installed
wheel with synthetic host observations. Selecting QA for T002 then
backend for T001 generated two request lines. The installed coordinator
prepared one Guided group. Its command reproduced the same preview and
the status before and after the check was identical. No live chat,
reservation or real assignment was made in the browser exercise. The
automated reservation check ran only against a disposable journal.

See also the [browser evidence](../../008-knowledge/evidence/office-queue.md).

## Recheck of the final counts and installed command

The clean, local wheel SHA-256 was
`45cc54525bbefc1c2bea5f7e3293b74b16cb0cca4dbea18575a01eb9086cab6b`.
After the UI count clarification, the same browser-to-CLI sequence
passed again. A request from a different synthetic registration with the
same task IDs was rejected. The status was unchanged across both checks.
