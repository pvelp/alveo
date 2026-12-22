# Implementation and acceptance

Use the [constitution](../../.specify/memory/constitution.md), [ADR-068 and ADR-069](../../docs/project/adr.md#adr-069--optional-local-clients-for-a-simple-project-start) and existing project, grant, review and journal contracts. No parallel task list, new daemon or change to the default authorization profile.

- T001 extends `server/mcp.py` via explicit activation. T002 packages the Skill with local client settings, T003 exercises the shared entry point. T004 requires T001–T003 and a separately authorized live run.
- T005 reuses the office and its private preview flow. T006 tests real journal transitions on synthetic workspaces. T007 is independent and uses the existing context fixtures. T008 follows T001. Qualify external adapters independently from the base installation.
- Test first with offline SDK, CLI and temporary directories. Separate host discovery, transport, fixture and live evidence. Verify changed inputs, stale grants and unknown outcomes. Check proof before completion.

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
