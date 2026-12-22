# Implementation and experiment plan

[Spec](spec.md) · [Tasks](tasks.md) · [Decision](../../docs/project/adr.md#adr-077--reusing-the-coordinator-process)

Keep Python 3.12+, uv, the local journal, Skill and existing runtime profiles.
Use TDD and independent review. No new dependencies, grant types, daemon,
persistent timing store or mandatory user configuration. Protect against
malformed frames, stale inputs, cross-project reuse, replay, incomplete
reviews and concurrency races. Preserve the existing one-shot contract.

Parallel scopes are coordinator and Skill (T001 → T002 → T008 → T009),
installation (T003), validation and independent checks (T004 → T007),
review and small-change routing (T005 → T006). Integrate and verify the
installed wheel and compatibility before T010. Do not retain mutable
workspace state between calls. No additional unchecked execution.

T010 uses the [measurement protocol](../014-universal-integration/measurements.md)
with the prior adaptive wheel eea37cc7, the candidate and direct Codex.
Use identical uv/Python, compiled caches, pinned Codex and model settings,
fresh synthetic projects, offline Docker grading, same task inputs and
test access. Separate setup, wait and delivery. Serialize measured runs
and rotate order. Reuse the ten-task, parallel trio and seeded review
fixtures. Keep raw records local and aggregate evidence here. No
production project, publication, real user acceptance or release claims.
