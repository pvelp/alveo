# Implementation Plan: Runtime adapters and isolation

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md). The [specification](spec.md) owns requirements. Execution follows the approved
> [architecture decisions](../../docs/project/adr.md) and each profile’s qualification gates.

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

## CR v2.1 file exchange

Build a manual transport over the existing runtime scope, frozen package inputs, scheduler review and evidence gates. Map portable task statuses to coordinator and provider state by reference. Keep package material in private generated storage and import into a review area first. Compare expected preimages under lock before approved writes and record an idempotent receipt. Preserve static native projection into a dedicated local folder. Reuse the same portable file contract for other clients. Keep the OpenBot integration and its existing live qualification separate.

The Work desktop client documents local folders subject to plan and workspace permissions. Work on web and mobile requires accessible uploaded or connected material. Even local task context may be stored in the cloud. The operator must choose an authorized audience and review the exact export. Test with synthetic data first. Local account entitlements, automatic session creation, background delivery, quotas and synchronization by ALVEO require separate evidence. [Work client and administrator guidance](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

Probe a pinned Codex version and local enforcement before invocation. Keep unavailable usage counters unknown. The plan's usage dashboard describes account allowance and reset times. ALVEO can report measured per-task counters only where the provider supplies them. [Codex plan guidance](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) · [Usage limits](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-usage-limits)

The shipped qualification matrix accompanies the existing runtime inventory. Separate format
checks, historical audit observations, host discovery and authenticated execution versions.
Expose manual file, Work desktop and Work cloud outcomes independently. Account availability
and delivery require operator evidence. [User guide](../../docs/runtime-adapters.md)

## T009 extension registration and contract verification

Expose an explicit Python registry for version 1 adapters. Accept trusted objects selected
by the integration author together with an independent, exact profile and capability
selection. Keep repository paths, automatic entry point discovery and package installation
outside registration. Recheck the observed profile before testing. Route worker eligibility
through the existing runtime assessment. Run contract checks only against synthetic
references, validate event order and evidence, and require cleanup. Exercise the public SDK
with a local Markdown outline adapter from the example directory and a clean wheel.

## T002 local preflight

Share installation discovery between doctor and a selected runtime profile. Match only
documented installation layouts and report the provenance of any version hint. Compare
explicitly supplied, bounded plain-text help captures with expected option declarations.
Check the executable identity again after reading the capture. Keep installation metadata
and captured declarations separate from qualified execution evidence. Required capabilities
must fail closed on partial evidence, version drift or missing isolation. Preserve the existing
offline inventory and avoid launching any executable during inspection.

## T012 owner-local preparation

For the owner of an approved provider-free request, derive a private Markdown snapshot
from the current run and Workspace assignment. Use the existing journal directory
only when separate from the Workspace store and sources. Reuse scoped request reads,
packaged role pins, lifecycle gates and the registration lock. Preview source metadata,
limits and a time-bound approval. Bind the exact bytes and issue time to that approval.
Record identifiers and digests before writing or removing a file. Revalidate expiry,
registration, assignment and source bytes for checks. Allow exact cleanup on withdrawal
or cancellation. Keep owner review distinct from agent context access, portable export
and delivery. [Local request decision](../../docs/project/adr.md#adr-015--local-request-run-intake)

## Assigned file exchange

For T012 reuse the assigned local request runner, workspace and project locks,
private owner snapshot, packaged role checks, layered policy evaluator and
content-addressed publisher. Use an owner-pinned exchange policy in the private
journal. Require a separate approval for the recipient and exact packet. Bind
the isolated staging directory, audience, task, employee, reviewed request and
expiry. A portable copy contains the approved objective and role instructions
once, without source paths. An eligible desktop-local packet may also name the
selected relative request. No staging operation connects a client or transfers
data. Keep cancellation, withdrawal and changed file cleanup fail-closed.

For T013 store signed result metadata and independent review as scoped events
in that same coordinator journal. Use current issuer, assignment, declared
output names, source and base hashes, signed predecessor, current artifacts and
policy at every transition. Preserve the canonical request unchanged. Keep
the review outcome separate from scheduler acceptance for Spec Kit and all
publication or other effect permissions.

[Operator contract and verification](evidence/file-exchange.md)

## T002 and T003 execution boundary

Keep read-only inventory unchanged. Join independent executable-bound version, option
and capability evidence with the existing platform and workload admission check.
Require fresh, matching receipts from trusted verifiers. No packaged profile gains
a receipt or an execution grant. Use synthetic evidence only for the admission contract.

The coordinator selects an immutable command, exact input, private working directory
and parser. Require [broker checks](../002-security/plan.md#t006-rooted-operations)
and a journal claim before dispatch. Stream bounded stdin, stdout and stderr together.
Discard diagnostics and persist only the outcome and evidence references. Always stop
the process group and reap the child. Require separate proof of enforcement covering
network, host credentials, escape from a process group, executable immutability and
untrusted code. Exercise cancellation, terminal races, failed streams and recovery using
disposable trusted local programs. Keep vendor execution and remote effects unqualified.

Use the same non-reaping waitid probe for process transport and Codex
delivery. On macOS builds without the Python wrapper, call the Darwin
LP64 equivalent with the same flags. Test repeated observation before
reaping, an active child and failure after reaping.

## T005, T007 and T010 coordinator adapters

Bind one invocation to one approved projection, role, input digest and live coordinator
grant. Use the T003 process boundary for the two pinned CLI profiles. Restrict resume
to an exact provider session authorized for the current scope. Keep credentials at
the qualified worker, refuse interactive approvals and validate the final structured
proposal separately from lifecycle, exit and usage. Test pinned records independently
of T006 and T008 authenticated qualification.

Select the optional local Chat Completions profile for a pre-authorized numeric
loopback endpoint. Intersect measured model features with required capabilities and
the current assignment. Use a fixed read-only tool for the assigned input only.
Validate bounded responses and recheck the grant on every disclosure. Exercise a
disposable loopback contract server without enabling a built-in model or transport.

## Live qualification evidence

Use the [integrated verification plan](../011-release/plan.md#integrated-journeys-for-t002-t003-t004-t008-and-t009)
to bind each operator observation to the exact candidate and independent
reviewer. Check the relevant profile, managed output, approvals and denials
separately. Missing authorization or an unverified environment prevents
qualification. A signed report from a different campaign cannot qualify this one.

## Operator delivery under ADR-028

Extend portable exchange only. Use separate, bounded Codex and Desktop
transports. Bind one execution to the exact checked exchange and runtime,
recipient and client identity. Preview and check the permission again before
the journal claim. Never pass the project tree or ambient secrets to a CLI.
Treat client output as a private proposal. Expose status lookup for a known
Desktop delivery without sending the task again. Test disposable local
contracts, installed clients and authenticated real projects separately.

## Code delivery under ADR-029

Extend the pinned exchange policy and delivery command. Keep text and code
contracts separate. Build a bounded Python snapshot under the project lock.
Bind each stage to file hashes, the previous receipt and the selected client
or pinned test profile. Require a reviewed digest before every effect.
Run tests in a disposable offline container, returning counts and status.
Make a unified diff and read-only findings available for independent review.
Test the two transport directions, changing sources, untrusted returns,
interruption and replay. Retain T018 for the separate real-project campaign.

## Desktop compatibility under ADR-028

Check the installed 0.89.0 Local scripts client against its tagged source,
license and server protocol. Pin both known versions to the checked digest,
retain the actual version in each identity and reject changes before send.
Keep unknown versions unavailable. Separate fixture evidence from file probes.

## P0 — Persistent chat code delivery

[ADR-038](../../docs/project/adr.md#adr-038--scoped-code-work-from-persistent-codex-chats)
extends the approved ADR-037 bridge. Keep one task source and one team
journal. Use the existing team chat command with optional code scopes on
assign, a next operation for one attempt and an integrate operation for
a selected set. Report host results through observe. A normal assignment
never implies file access. Approval pins the full command and preview.

1. In providers/runtimes, reuse code_contract for typed, screened scope,
   prompts, changes, review and patches. Persist artifacts through
   _packet_store. Use a fresh private Git repository per materialization,
   an empty template, no inherited Git or network configuration and a
   linked worktree containing only the reviewed snapshot. Verify exact
   bytes. Only testbox receives bytes for execution, without host mounts.
2. In orchestration, extend chat_protocol, project_chats and the existing
   claim/replay path. Keep attempt metadata, independent reviewer and
   source hashes in the private event stream. Reserve local tests before
   work and reopen the locked journal to check current inputs and record
   the result. Uncertain execution blocks reuse. Never reuse an approval
   for another interpretation. Preserve text history.
3. Derive repair or review from the latest verified attempt. Revalidate
   original task identity even when the recipient changes. Treat the
   selected test files as immutable when named as read-only context.
   Recheck all tested proposals before integration. Disallow duplicate
   parents and cross-job writes into another job's scope. A combined
   failure stops with private evidence. It requires a newly scoped
   assignment to disclose any further files.
4. Use test-first contract and CLI suites, installed Skill walkthrough,
   real local Git and offline Docker with invented files, then independent
   review. Preserve T018 as a separate live qualification. No production
   chats, application to user files or publication in these checks.

## Web profile for P0

Follow [ADR-039](../../docs/project/adr.md#adr-039--offline-web-checks-for-persistent-chats).
Use Superpowers test-first development and independent review. Extend
the existing profile contract without changing the legacy Python default.

1. Propagate scope.profile through the file broker, private Git snapshots,
   repair prompts and review. Reject unselected paths and mixed bundles.
2. Stage the fixed image and six verified archives in a separate owner
   action. Pin locations, origins and hashes. Use private files with no
   overwrite or host extraction. The existing journal remains canonical.
3. Reuse the local Docker boundary. Bootstrap only pinned tools from
   stdin in ephemeral storage. Run the packaged fixed Node runner with
   type checking, HTML parsing, browser bundling and explicit Node tests.
   Treat test failures and unverified infrastructure separately.
4. Bind the profile and toolchain to the coordinator's claims, postimages
   and test receipts. Revalidate on repair and integration. Exercise the
   installed CLI, synthetic protocol, real offline checks and old Python
   behavior. Keep the authenticated T018 campaign separate.

## React and Next.js browser delivery

[ADR-040](../../docs/project/adr.md#adr-040--react-and-nextjs-browser-checks-in-project-chats)
extends the P0 delivery flow. The independent design review identified
the prior single-engine transport, native compiler size and mutable input
risks. Address them with these contracts before claiming qualification.

1. Reuse scoped delivery. Require one or more immutable .pw.json context
   files. Union scenarios by their verified paths at integration. Validate
   a nonempty array of bounded steps beginning with a local goto. Require
   visible, text or url assertions. Permit click, scroll, fill and press.
   No scripts, project config, manifests or scenario changes.
2. Lock Linux architecture-specific native dependencies, both images and
   commands. Verify the private cache and preflight both before a claim.
   Keep the web command unchanged. No downloads on test or assignment.
3. Build from the approved snapshot with esbuild-wasm and React, or
   Next.js production static export. Exclude scenarios. Use separate
   native compiler storage and per-stage memory limits. Validate the
   bounded static output map in memory with no host extraction.
4. Remove the build container before Playwright starts. Route requests to
   the immutable static map. Use fresh desktop and phone contexts with
   both motion preferences. Require four passes per file. Revalidate
   throughout, block on ambiguous effects and preserve independent review.
5. Exercise the installed wheel and existing profiles, run adversarial
   synthetic fixtures, review independently and record exact evidence.

## Daily work and team operations

Implement the new tasks under [ADR-043 and ADR-044](../../docs/project/adr.md#adr-043--daily-coordination-and-the-team-office). Reuse locked inputs and existing adapters. Parallel work must keep separate file ownership. Verify the approved preview, recovery, offline behavior and installed resources before acceptance. Keep live provider operations separate from synthetic tests.

### Real project exercise for T018

Use the owner's selected site and existing scoped chats. Revalidate the
retained reviewed integration, then seek approval for the specific change.
Observe the next dependency wave. Separate Codex chat results from Desktop
evidence. Any Desktop disclosure, new task group, site mutation or release
requires its own approved boundary. Do not copy site contents into ALVEO.

### Static collection verification

Under [ADR-056](../../docs/project/adr.md#adr-056--check-astro-content-collections-in-isolation)
reuse the T041 Astro runner, immutable dependency inputs and offline
container boundary. Use the already pinned parse5 and entities archives
from the local web store. Accept a bounded owner-authored assertion on
stdin with route, published, draft, empty and absent_routes. Bind the
checks, parser pins, selected sources and both runs to one digest. Remove
Markdown inputs only from the second in-memory payload. No project edits,
new downloads, chat profile, network, export or automatic task closure.
Exercise real Astro and negative assertions on disposable data only.

For T044 under [ADR-058](../../docs/project/adr.md#adr-058--reviewed-astro-checks-for-a-balanced-assignment)
use the existing delivery loop for a single explicit Balanced Astro scope.
Read owner-only astro.json from the private store. Bind its checks and
the verified offline inventory to the preview and retain a digest in the
assignment. Retain the normal source and toolchain pins. Validate proposals,
repairs, review and integration against those inputs. Run both builds on
the proposed and final bytes without copying project files to the host
checkout. Test denial and freshness with local fixtures before exercising
the wheel in Docker. Local rehearsal cannot satisfy the live T018 criterion.

Under ADR-059 use a bounded, deterministic inventory of build markers for
advice. Keep command strings out of executable inputs. Cover mixed roots,
unknown stacks and unsafe files. ADR-060 governs any new execution profile.

Under ADR-060, separate the file and adapter contract from execution.
Owner-only project-check.json lives outside the repository. Use a single
fixed executable with literal arguments. Deliver only approved text files
via stdin. Require a bounded JUnit report. Reuse Docker confinement,
cleanup and current-input checks from testbox. Verify malformed reports and
scope denials before the installed Balanced journey in 005 T055.

### Desktop 0.92.0, 0.95.0 and 0.96.5 compatibility

Under ADR-028, compare the tagged CLI, Local scripts protocol, license,
server and installed application before admitting the new version. Bind
each version to its exact digest. Keep starting deliveries pending without
reissuing calls. Verify stale sessions, older clients and invalid metadata.
Qualify real requests separately in T018.

### Second opinion on applied work

Reuse the integration, application and private packet validators. Rebuild
the applied patch from the retained worktree and compare changed files
against the checkout. Bind the Desktop recipient, version, session and
prompt. Fence one dispatch with a private immutable marker and a separate
journal event. Require the exact delivery ID for status polling. Test
interruption, replays, changed data and advisory output before any live
request. Record the separate user decision and observation under T018.
