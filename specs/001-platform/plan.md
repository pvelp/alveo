# Implementation Plan: Platform and bootstrap

> Use Superpowers test-driven development, independent review and verification within the
> canonical [tasks](tasks.md). Keep requirements in the [specification](spec.md).

## Summary

Build ALVEO as a Python modular monolith. Compose the CLI and optional service from
the same application use cases. Keep typed and schema-versioned data at adapter boundaries.
Build state and policy primitives first. Implement independent integrations after their
ports, write scopes and proof requirements are established.

## Technical Context

Python 3.12+, Pydantic, Typer, SQLite and safe YAML, with uv and PEP 621 packaging.
The optional sidecar uses an ASGI application. CI and local verification run pytest, Ruff,
strict typing and clean wheel installation. Target macOS ARM64, Linux x86_64/ARM64 and WSL2.
The optional service and runner isolation are described in [ADR-004](../../docs/project/adr.md#adr-004--worker-isolation-and-brokered-capability-grants).
Keep Git and all runtime integrations optional for standalone and use one local filesystem.
Runtime and path limits must have explicit policies and measurable checks.

## Constitution Check

- Bind work and evidence to canonical IDs and digests before mutating tasks or public claims.
- Require explicit approvals for major architecture, scope changes and effects where policy requires.
- Separate project-owned from product-owned data. Preserve existing dirty Git trees on adoption.
- Apply policy on every untrusted runtime path and fail closed for profiles lacking enforcement.
- Keep baseline operations usable offline. Verify authenticated and offline checks separately.

## Structure and control flow

```mermaid
flowchart TD
    Owner[Owner / CLI] --> App[Application coordinator]
    Sidecar[Optional ASGI / AG-UI / MCP] --> App
    App --> Canon[Canonical provider + project index]
    App --> State[(Local execution state)]
    App --> Policy[Policy and approval broker]
    App --> Knowledge[Scoped context and knowledge]
    Policy --> Worker[Isolated runtime worker]
    Worker --> Policy
    Worker --> Evidence[Scoped output staging]
    Evidence --> Review[Independent verification]
    Review --> App
    Policy --> Tools[Approved tool / remote effect]
```

| Module | Responsibility |
|---|---|
| `src/alveo/domain/` | Versioned IDs, scopes, refs, invariants and ports |
| `src/alveo/config/` | Strict manifests, validation, compilation, schema generation and migrations |
| `src/alveo/storage/` | Local transactions, backup and durable state storage |
| `src/alveo/bootstrap/` | Discovery, ownership, change plan and apply |
| `src/alveo/cli/` | Typed command input, wizard, JSON mode and local use cases |
| `src/alveo/security/` | Authority, actor identity, broker, rooted effects, redaction and audit |
| `src/alveo/providers/` | SDD, runtime and tracker contracts and adapters |
| `src/alveo/orchestration/` | Routing, work packages, workflow graph, leases and recovery |
| `src/alveo/registry/`, `learning/`, `knowledge/` | Versioned skills, reviewed learning and project retrieval |
| `src/alveo/server/` | Scoped HTTP, AG-UI and MCP interfaces |
| `src/alveo/finance/` | Isolated deterministic standalone ledger |

## Design contracts

See the [data model](data-model.md) for cross-subsystem ownership, scope and record envelopes.

- `compile_manifest(manifest, discovery) -> BootstrapPlan` is deterministic and produces a sorted,
  target-root-bound sequence of operations with expected preimage hashes, ownership and permission delta.
- `apply_plan(plan, approval) -> ApplyReceipt` rechecks assumptions before applying and records
  recovery intent for each mutation. An unowned divergent item becomes a conflict. An advisory
  lock coordinates ALVEO writers. For files subject to editors outside that lock, use a
  provider's enforceable conditional write or stage a conflict-preserving handoff.
- `ArtifactRef` binds project, provider, kind, stable ID, path or URI, revision and digest.
  Workers receive immutable context and cannot grant themselves authority.
- Domain state models carry version, UTC timestamp and project scope. Canonical requirement text and
  task status remain in provider artifacts. SQLite stores only durable execution state and indexes.
- Package resources include bundled catalog, schemas and AI bootstrap guidance, addressed via Python
  package resources. Clean wheel smoke tests verify their presence.

Use the bootstrap schema and validator by default. An explicit Workspace selection
generates a schema and typed example from the portable declaration and reuses the
binding loader for offline checks. Local source identity and registry pin checks occur
during binding.

For T003, exercise the current and earliest supported v1 inputs for each manifest
family through the shared safe decoder and typed validation. Generate examples
and field references from the schema models. Preserve prior digests by omitting
absent additions. Limit extensions to namespaced source records with an explicit
revision, content digest and UTC timestamp. Check secret-bearing values and
unrecognized versions before emitting diagnostics or portable output. Keep
registration migration on the existing reviewed import path.

## Review focus

Migration replay and retrieval of older state, touched worktree files, case-insensitive path
collisions, interrupted detach, filename normalization, and predictable noninteractive error
codes. Dedicated tasks cover contract checks and the managed lifecycle.

Expose the everyday setup, project and run commands first in help. Offer the existing
defaults as a single resumable setup answer after provider selection. Offer the packaged
software team in the same setup flow with exact role references, review policy and limits.
Resolve an unambiguous existing provider or continue without one in a project with no
provider artifacts. Retain the same owner approval and deny-by-default runtime policy.

Add automation preferences and per-attempt dispatch ceilings to the project wizard
through an optional advanced form. Persist the form in the same private checkpoint
and use the same validated manifest for agent drafts and CI. During package planning
and revalidation, verify the registered manifest digest, then compare the attempt's
declared bounds with the owner's ceilings using the scheduler's budget checks.
The scheduler still reserves cumulative capacity independently. Execution requires
a qualified runtime and separate grants.
[CLI design decision](../../docs/project/adr.md#adr-014--primary-cli-workflow-and-setup-defaults)

## Pre-publication identity migration

Adopt ALVEO for the public product, `alveo` for the CLI and Python module, and `alveo-cli`
for the distribution. Apply the name to the bundled catalog, runtime projections, Sidecar
schema and command surfaces in the same revision. Keep immutable intake and historical
verification records intact.

Verify the rename from clean `uv` installs. Exercise an old registration fixture before
implementation and after migration. Use the existing approval-bound setup compiler to create
the new registration from portable settings. Recheck the source under the project lock and
preserve the old registration, journal files and canonical documents. Retain the old finance
CSV reader through its unchanged row format. Establish fresh registration-bound authority for
the newly created instance.

## Parallel work

Implement packaging and the pure config compiler in disjoint scopes after the domain identifiers
stabilize. Derive dependency readiness from the [project index](../../docs/project/index.md).
Security controls and effect recovery block execution of adapters and plugins. Reviews cover this
design and eventual runtime proof independently.

## Verification evidence

[Local uv installation and bootstrap checks](evidence/local-bootstrap.md) record the initial verified environment and package scope.

For T007, [scoped adoption and managed instruction checks](evidence/adoption.md)
cover the shared plan, registration and owner handoff. Bind the report to the selected
root and recheck it under the project lock. Preserve the initial manifest, canonical
and packaged team digests through detach and restore. Keep existing v1 registrations
readable without adding fields on reapply. Use the conflict-preserving handoff above
for user-owned instruction files. Stage only an independently approved block edit
with the exact byte offset and input and output digests.

For T008, reuse the private registration reader, existing generation pin, no-replace
publication and restore compiler for a backup that keeps the project active.
Distinguish a local backup containing registration bytes from a portable configuration
export. Keep package replacement and project registration recovery independently
verifiable. [Registration backup and uv evidence](evidence/registration-backup.md).

## Workspace adoption

Start with an opt-in marker-only mode of the existing `inspect` command. Use the existing
explicit-root validation, descriptor-relative traversal and discovery limits. Stop at a Vault
boundary, keep candidate paths relative to their selected root and require the operator to choose
the next scope. An observed marker grants no authority to open notes or enable plugins.

Under approved ADR-017, extend project registration with private machine bindings
and portable logical IDs. Validate the workspace, source owner, assignment and audience before
any read, index, export or mutation. Keep the existing provider authoritative for engineering
work and the agreed business source authoritative for business work. Migration attaches existing
paths first. Document a change in place only after a verified local restore and operator review.
[Decision and alternatives](../../docs/project/adr.md#adr-017--workspace-identity-and-source-ownership)

For T011, the portable input declares logical roots, project membership, project kinds
and a policy revision identifier. An explicit local binding maps every declared root to
a directory. The preview pins the selected store, root identities, manifest and prior
binding. Applying the reviewed digest publishes the record in owner-private storage.
A fresh CLI process can inspect it, and portable export returns only the logical manifest.
Treat declared membership as metadata at this layer. Assignment and policy enforcement
are prerequisites for any future content access. Existing project registrations retain
their own workflow and approval scope.

For the business source catalog, keep one explicit Markdown locator per artifact kind
within each project's declared roots. Optional organization and department IDs describe
membership. Preserve the serialized v1 binding when these fields are absent. An owner
can inspect a selected project's locator through the existing Workspace CLI, checking
the reviewed root and document metadata without reading document text. Engineering
requirements, plans and tasks continue through the registered specification provider.

### Workspace setup and cold discovery

Use the existing setup command with an explicit Workspace ID. Collect source and
repository paths interactively or map a portable declaration to machine-local
roots with CLI or environment input. Compile the same preview for the same
declaration and paths. Use the registered project ID in the wizard and starter.
Preserve the Workspace ID default in the original plain short form.

Keep project registration separate from this private store write. Never infer a
Workspace from the current directory or override a reviewed binding through a
starter shortcut. An optional packaged software team can populate a new
single-project declaration using the same reviewed role pins. Rebuild the owner
list from private bindings on every invocation and verify each against current
directories. A missing root requires review, without authorizing discovery elsewhere.

### Local recovery and inventory checks

For T008, support two explicitly selected, isolated uv tool installations. Keep
the previous installation restorable on the same filesystem. Review a digest
of the owner-controlled launcher, installation and optional replacement.
Retire using no-replace renames and recheck each durable step on replay.
Do not invoke package code or download dependencies. Keep a separate CLI
available for recovery after uninstall.

For T012, bind the owner inspection to one logical root, project, policy and
verified private store. Separate metadata inspection from explicit file reads.
Bound the scan and link checks, report omissions, protect credentials and keep
duplicate findings advisory. Compare against a prior scoped report locally.

For T013, begin with a reversible adoption that preserves original documents
in place. Use an owner-private, verified backup and a specific reviewed
operation with a separate rollback approval. Reject ambiguous ownership,
insufficient space, uncertain Git state and changes to either side. Use
synthetic roots only for implementation verification.

See [local recovery checks](evidence/local-recovery.md) for the approved
operation boundaries, test environment, uncommitted source hashes and
interruption cases.

## Installed command checks

For T001, exercise the checkout, a temporary local Git origin whose tip has
changed, a wheel and an sdist in separate uv stores. Run the installed command
outside the project with a clean environment and remove each launcher afterward.
Retain WSL2 as a separate platform gate. [Installation evidence](evidence/clean-install.md).

## Chat setup (FR-001-012)

Follow [ADR-035](../../docs/project/adr.md#adr-035--chat-assisted-project-connection).
Reuse installed client probes and environment diagnostics in the CLI, returning
only a recipient count from local discovery. Resolve a structured focus from
the conversation. Use the existing wizard defaults and setup compiler for
project registration. Keep Skill selection advisory with integrity checked
Superpowers pins. Keep the optional Codex Skill installation separate,
bound to the project root, target state and exact packaged bytes. Use
directory descriptors and no-replace publication. Verify via CLI contract
tests, isolated wheel installation and a cold chat walkthrough. Check the
integration against the existing CLI and provider suites.

## Conversational startup

Follow [ADR-041](../../docs/project/adr.md#adr-041--chat-first-startup-and-bounded-balanced-delivery).
Use the current conversation for drafting and role selection. No extra inference service.
Combine existing project_connection, skill_connection, verified practice resources
and offline tooling into a digest-bound preview. Keep the approved directory identity
and never replace user files. Plan the private journal outside the project. Verify
a roster template before reserving native calls with the actual registration and
journal identity. Keep assignment decisions separate. Test interrupted setup and
repeated startup with an installed CLI. Run Superpowers checks in these artifacts.

## One-sentence setup under ADR-050

Extend the structured request under ADR-041 with an optional single-line
`idea` plus bounded `answers`. Keep the structured `draft` alternative.
Validate supplied strings before intent selection. Apply local focus rules for
website, API, repair and review requests or use the general starter. A selected
focus always wins. Derive a draft with the existing brief renderer, then pass
it to the normal guarded documents path. Bind the reviewed answers and
onboarding guidance to the existing digest. Derive lifecycle and provider
from the compiled registration. Expose a next action without opening,
submitting or completing work. Preserve registered workspaces, host identity
checks and the project Skill conflict rule. No new storage or service.

Consistency check against ADR-033, ADR-035, ADR-037, ADR-041 and ADR-050:
the coordinator sends structured data locally, draft generation starts no
model, provider records retain their authority and assignment stays separate.
Check T026 before T027 and verify the installed path last.

Under ADR-059, adapt the terminal and first chat guide to the existing
StartRequest. Consume the same read-only stack advice as the coordinator.
Verify the private protocol separately from the interactive path. Retain
one exact startup approval and the independent assignment boundary.
