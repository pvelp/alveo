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

## Review focus

Migration replay and retrieval of older state, touched worktree files, case-insensitive path
collisions, interrupted detach, filename normalization, and predictable noninteractive error
codes. Dedicated tasks cover contract checks and the managed lifecycle.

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
