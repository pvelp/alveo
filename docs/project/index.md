# ALVEO project index

ALVEO is a portable AI-DLC and agent workforce framework for local personal agents and engineering teams.
It lets an operator install agent and team definitions, attach existing project conventions,
run work with verification and explicit permissions, and share reviewed procedural skills.
The core targets local use via uv. Selected runtimes and services remain independently provisioned.

[Constitution](../../.specify/memory/constitution.md) · [Architecture](../../specs/001-platform/plan.md) ·
[Decisions](adr.md) · [Integration audit](integrations.md) · [AI-DLC upstream audit](aidlc-upstream.md) · [Threat model](threatmodel.md) ·
[Independent architecture review](architecture-review.md)

[ADR-017 · Workspace identity and source ownership](adr.md#adr-017--workspace-identity-and-source-ownership)

[ADR-027](adr.md#adr-027--independently-qualified-core-releases) defines the release scopes for [feature 011](../../specs/011-release/spec.md).

## Intake provenance

The original master brief is retained locally as `PROJECT_IMPLEMENTATION_PROMPT.md`
(SHA-256 `d51fce34406d34f9b8760f571c673cce2239e721090335bc18eb7ee79fbf89f5`).
The canonical feature files below contain the product requirements derived from it.
Each feature owns its requirements, plan, acceptance scenarios and task checkboxes.
The index owns features, ordering and publication evidence references.
Project-wide documents use `docs/project/` so discovery can restrict itself to numbered
feature directories under `specs/`.

The [Workspace change request 2.1 assessment](change-request-v2.1.md) records the
pre-change baseline, clause mapping, outstanding decisions and incremental delivery order.
Follow the feature links below for current task status.

## Backlog and dependency graph

Priority controls scheduling among ready features. Dependencies are feature IDs. A feature can
begin work on its pure contracts ahead of its listed prerequisites when the preceding plan
defines stable interfaces and no shared write scopes.

| ID | Subsystem | Priority | Depends on | Canonical artifacts |
|---|---|---|---|---|
| 001 | Platform and bootstrap | 1 | — | [Spec](../../specs/001-platform/spec.md) · [Plan](../../specs/001-platform/plan.md) · [Tasks](../../specs/001-platform/tasks.md) |
| 002 | Security, approvals and audit | 1 | 001 | [Spec](../../specs/002-security/spec.md) · [Plan](../../specs/002-security/plan.md) · [Tasks](../../specs/002-security/tasks.md) |
| 003 | Canonical SDD and backlog | 1 | 001, 002 | [Spec](../../specs/003-canon/spec.md) · [Plan](../../specs/003-canon/plan.md) · [Tasks](../../specs/003-canon/tasks.md) |
| 004 | Roles, teams, Skills and Powers | 1 | 001, 002 | [Spec](../../specs/004-registry/spec.md) · [Plan](../../specs/004-registry/plan.md) · [Tasks](../../specs/004-registry/tasks.md) |
| 005 | Workflow engine and elastic execution | 1 | 002, 003, 004 | [Spec](../../specs/005-orchestration/spec.md) · [Plan](../../specs/005-orchestration/plan.md) · [Tasks](../../specs/005-orchestration/tasks.md) |
| 006 | Runtime adapters and isolation | 1 | 002, 004, 005 | [Spec](../../specs/006-runtimes/spec.md) · [Plan](../../specs/006-runtimes/plan.md) · [Tasks](../../specs/006-runtimes/tasks.md) |
| 007 | Sidecar services and OpenBot | 2 | 002, 005, 006 | [Spec](../../specs/007-sidecar/spec.md) · [Plan](../../specs/007-sidecar/plan.md) · [Tasks](../../specs/007-sidecar/tasks.md) |
| 008 | Project knowledge and documentation | 2 | 002, 003, 004 | [Spec](../../specs/008-knowledge/spec.md) · [Plan](../../specs/008-knowledge/plan.md) · [Tasks](../../specs/008-knowledge/tasks.md) |
| 009 | Evolution and competence evaluation | 2 | 002, 004, 005 | [Spec](../../specs/009-learning/spec.md) · [Plan](../../specs/009-learning/plan.md) · [Tasks](../../specs/009-learning/tasks.md) |
| 010 | Standalone and finance | 2 | 001, 002, 004, 005 | [Spec](../../specs/010-solo/spec.md) · [Plan](../../specs/010-solo/plan.md) · [Tasks](../../specs/010-solo/tasks.md) |
| 011 | Verification, packaging and releases | 3 | 001–010 | [Spec](../../specs/011-release/spec.md) · [Plan](../../specs/011-release/plan.md) · [Tasks](../../specs/011-release/tasks.md) |

## Release evidence

The owner ratified the constitution and approved the architecture on 2026-12-11.

[ALVEO Core v0.1.0-alpha.3](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.3)
is available on GitHub. See the [release verification](../../specs/011-release/evidence/core-alpha-3.md).

[ALVEO Core v0.1.0-alpha.2](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.2)
is available on GitHub. See the [published CLI verification](../../specs/011-release/evidence/core-alpha-2.md).

[ALVEO Core v0.1.0-alpha.1](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.1)
shipped on GitHub on 2026-12-13. Feature 011 records the
[verified revision, supported platforms and published files](../../specs/011-release/evidence/core-alpha.md#github-prerelease).
Live runtime qualification, WSL2 and Sidecar are outside this Core release.
See [initial local installation evidence](../../specs/001-platform/evidence/local-bootstrap.md)
and [profile and context evidence](../../specs/005-orchestration/evidence/profile-inspection.md)
for verified implementation scope.
See the [acceptance cross-reference](../../specs/011-release/plan.md#release-acceptance-cross-reference)
for the mandatory release journeys.

## Changes and execution

Update each fact in the artifact that owns it. Do not copy requirements or checkboxes into a
secondary backlog. Amend plans and task dependencies when upstream contracts or owner decisions
change. Start execution with security boundaries and authority gates in place before material
actions. Approval status for substantial proposals is recorded in the ADR. Keep each product
task status pending until its evidence is available.
