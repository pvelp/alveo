# Implementation and verification

[Spec](spec.md) · [Tasks](tasks.md)

Start from feature 019 and ADR-078. Owner approval gates new capabilities.
Run test-first work in parallel on routing in project_chats, grant and
replay checks in balanced, and deterministic isolated Python probes in
providers/runtimes. Coordinate additive chat fields centrally. Preserve
the old serialized defaults and compare public interfaces under ADR-075.
Treat messages as data. Block stale, ambiguous and out-of-scope effects.
Use existing isolation, no host execution of submitted code. Exercise
negative paths, independent review, CLI and journal replay before freezing.

After T001–T003, compare installed wheels on the same host and pinned
runtime with no competing measurements. Reuse 019 inputs, order, checkers
and rubric, expose changes to policy, and grade anonymous submissions.
Keep raw outputs private and record aggregate proof in this feature.
