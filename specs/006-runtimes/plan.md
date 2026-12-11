# Implementation Plan: Runtime adapters and isolation

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md). The [specification](spec.md) owns requirements. Implementation
> awaits the owner decision in the [ADR](../../docs/project/adr.md).

## Summary

Use a typed runtime port beneath the coordinator. Keep profile probing and native projections distinct
from execution. Keep runtime-specific event parsing, auth setup and session behavior inside adapters.
Treat probe output as eligibility input and confirm each execution restriction at the worker boundary.

## Technical Context

Python 3.12+, typed models, explicit subprocess argv and optional SDK extras per the
[platform plan](../001-platform/plan.md). The pinned [integration audit](../../docs/project/integrations.md)
owns upstream versions, contracts and license evidence. The target Codex candidate is
`rust-v0.175.0` and the target Claude Code candidate is `v2.1.345`, with Python Agent SDK
`v0.2.192` a separately tested option. The installation probe observed Codex `0.46.0`
and Claude Code `2.1.296`. The latter observations require independent capability proof before
admission. Probe executable identity and flags without loading credentials or starting authentication.

## Constitution Check

Keep the base CLI free of runtime SDK dependencies. Reject unauthorized networking, tools and
credential access before side effects. Keep platform policy above installed instructions and skills.
Record independent verification and exact version provenance. Preserve optional external/manual use
for metadata and handoff, with its capabilities and limits exposed.

## Structure and ports

| Path | Responsibility |
|---|---|
| `src/alveo/domain/runtime.py` | Typed profile, context, invocation, usage, event and session references and the `RuntimeAdapter` port |
| `src/alveo/providers/runtimes/profiles.py` | Read-only probing, version matching and capability evidence negotiation |
| `src/alveo/providers/runtimes/process.py` | Bounded subprocess lifecycle, controlled streams, process termination and redacted diagnostics |
| `src/alveo/providers/runtimes/native.py` | Deterministic, ownership-aware instructions, roles and skill projection |
| `src/alveo/providers/runtimes/codex.py`, `claude.py` | Versioned invocation, event parsing, auth handoff and session translation |
| `src/alveo/providers/runtimes/generic.py` | Adapter registration, compatibility and optional local model support |
| `examples/runtime-plugin/`, `docs/runtime-adapters.md` | Example plugin, extension authoring, scope and capability documentation |
| `tests/contract/runtimes/`, `tests/integration/runtimes/`, `tests/live/runtimes/` | Contract, process boundary and authenticated evidence |

The port exposes `probe(profile) -> CapabilityReport`, `prepare_context(context, grant) -> PreparedContext`,
`provision_role(role, context) -> RoleRef`, `invoke(invocation) -> InvocationRef`,
`stream(invocation) -> AsyncIterator[RuntimeEvent]`, `cancel(invocation) -> CancelResult`,
`resume(session, invocation) -> InvocationRef`, `collect(invocation) -> RuntimeEvidence`, and
`cleanup(invocation) -> CleanupResult`. Mutating methods require a coordinator-issued scope bound to
the work package and approved context. An unsupported operation returns a typed capability failure
before execution. The caller must handle unknown external outcomes through the orchestration effect journal.

For Codex, use the version's native `codex exec` interface and JSONL as the default headless profile.
Select the documented App Server interface when the profile promises live human responses or explicit
turn interruption and when the pinned version passes the relevant contract tests. Parse lifecycle
and usage separately from model output. Use native sign-in where entitled and configured, and the
documented credential mechanism for automated service accounts.

For Claude, use `claude -p`, `stream-json` and documented schema/settings/permission options, or
an explicitly selected SDK profile with streaming control callbacks. Treat tool availability and
automatic permission as distinct controls. Verify the whole worker boundary where file tools, MCP and
hooks fall outside the shell sandbox. SDK source and any bundled CLI carry distinct obligations.
Record the effective invocation profile and authorization mode without recording credentials.

## Review focus

- Changed executable or API schema after the capability probe invalidates the admitted profile.
- Repository-defined MCP, hooks and ambient credentials cannot escape required confinement.
- Truncated, malformed or oversized stream leaves detectable failure and publishes no unvalidated artifact.
- Concurrent cancellation, final result and restart preserve durable state and prevent unintended replay.
- A session reference from another project, context or scope fails before contacting the runtime.
