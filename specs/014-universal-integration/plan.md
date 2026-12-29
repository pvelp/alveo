# Implementation and acceptance

Use the [constitution](../../.specify/memory/constitution.md), [ADR-068 and ADR-069](../../docs/project/adr.md#adr-069--optional-local-clients-for-a-simple-project-start) and existing project, grant, review and journal contracts. No parallel task list, new daemon or change to the default authorization profile.

- T001 extends `server/mcp.py` via explicit activation. T002 packages the Skill with local client settings, T003 exercises the shared entry point. T004 requires T001–T003 and a separately authorized live run.
- T005 reuses the office and its private preview flow. T006 tests real journal transitions on synthetic workspaces. T007 is independent and uses the existing context fixtures. T008 follows T001. Qualify external adapters independently from the base installation.
- Test first with offline SDK, CLI and temporary directories. Separate host discovery, transport, fixture and live evidence. Verify changed inputs, stale grants and unknown outcomes. Check proof before completion.

For T008, accept only the two unambiguous counts returned by the reader.
Reject repeated or escaped aliases of field names before rendering. Check
the exact size boundary and keep decoder errors silent. Exercise the
installed MCP protocol separately from the isolated formatter. This
does not qualify an optional host or authorize installation.

For T007 use the [measurement protocol](measurements.md). A mandatory new command or an additional technical question is a usability regression even when execution gets faster.
Offer an offline Markdown comparison for the same anonymous inputs. Keep missing
observations distinct from zero, include unsuccessful effort, and show first-pass
acceptance only when revision counts were recorded. No new project setup step.
Include the shipped plugin, optional examples and protocol in the release
candidate fingerprint. Bind the offline checks to Core journeys 1, 5, 9 and 13.
Keep operator-specific configuration out of the candidate.

## Optional Google support

T009 precedes T010 and T011, which can run in parallel. T012 joins those paths.
T013 reuses T007 measurements after T012. Assess [Antigravity Skills](https://antigravity.google/docs/skills/),
[MCP](https://antigravity.google/docs/mcp/), [Gemini CLI](https://github.com/google-gemini/gemini-cli)
and [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling).
Check current migration guidance before maintaining a separate CLI adapter.
Prefer existing project Skills, CLI, grant checks and the official Google SDK.
Keep host selection separate from role-level model selection. Require independent
proof for persistent chat control, local execution and remote execution. No
implicit access to local credentials or automatic execution of model tool calls.
This backlog grants no new authority. Review new execution and data transfer
boundaries in an ADR before implementation.

## Bundled client discovery

[ADR-106](../../docs/project/adr.md#adr-106--test-discovery-on-the-bundled-codex-client-separately)
reuses T002 and 017/T002. For T014 inspect the local client and compare
its version with the shell path. Verify a known native executable before
accepting the exact version for the plugin. Run the existing seven discovery
steps in a transient empty profile without network, model calls or access
to personal folders. Verify unexpected versions stop before profile access.
Authenticated use still belongs to T004. No change to runtime or release pins.

For this host provide the explicit installer selector `--chatgpt`. Test
mutual exclusion with `--codex`, failure before execution for an absent,
linked or substituted binary and the real offline discovery sequence.

## Direct startup

T015 follows T003 and the local measurements in T007. Under
[ADR-108](../../docs/project/adr.md#adr-108--build-only-the-requested-startup-command-on-direct-invocations),
demonstrate the unwanted registration in a fresh process. Exercise the
same reviewed command in the direct launcher and the full CLI. Check help,
empty input, invalid options and JSON, existing files, preview digests,
stale approval, chat and module startup. Protect completion and repeated
invocations in one interpreter. Check public surfaces and the complete
Core suite. Do not make wall-clock time a CI assertion.

Rebuild a local wheel and repeat the same alternating beta.1 comparison
on this Mac with 12 pairs per folder type. Compare the earlier and new
medians relative to each run's beta.1 reference, and check the same
revision before and after the change directly. Keep live T007 open.
