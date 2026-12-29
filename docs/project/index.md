# ALVEO project index

ALVEO coordinates a personal project, a team or a company with several
departments in one local workspace. The operator can start from chat,
review work in Office and keep existing project conventions. Software
delivery uses AI-DLC by default. A company can measure reported outcomes
separately from completed assignments. Shared procedures require review.

The [Core support matrix](../releases/core-1.md) defines which journeys
ship together. Core installs with uv. Clients, services and live operations
retain their own qualification and permission checks.

[Positioning](positioning.md) · [Constitution](../../.specify/memory/constitution.md) · [Architecture](../../specs/001-platform/plan.md) ·
[Decisions](adr.md) · [Integration audit](integrations.md) · [AI-DLC upstream audit](aidlc-upstream.md) · [Threat model](threatmodel.md) ·
[Independent architecture review](architecture-review.md) · [Competitive battlecard](battlecard.md) ·
[Default agent training proposal](../../specs/016-team-delivery/agent-plan.md)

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
| 012 | Autonomous Teams · 0.2 | 1 | 001–009, 011 | [Spec](../../specs/012-autonomous-teams/spec.md) · [Plan](../../specs/012-autonomous-teams/plan.md) · [Tasks](../../specs/012-autonomous-teams/tasks.md) |
| 013 | Portable workforce | 1 | 004–006, 012 | [Spec](../../specs/013-portable-workforce/spec.md) · [Plan](../../specs/013-portable-workforce/plan.md) · [Tasks](../../specs/013-portable-workforce/tasks.md) |
| 014 | Universal integration and time to value | 1 | 007, 011–013 | [Spec](../../specs/014-universal-integration/spec.md) · [Plan](../../specs/014-universal-integration/plan.md) · [Tasks](../../specs/014-universal-integration/tasks.md) |
| 015 | Autonomous Workforce · 0.3 | 1 | 005, 008, 009, 012–014 | [Spec](../../specs/015-autonomous-workforce/spec.md) · [Plan](../../specs/015-autonomous-workforce/plan.md) · [Tasks](../../specs/015-autonomous-workforce/tasks.md) |
| 016 | Team delivery from chat | 1 | 009, 014, 015 | [Spec](../../specs/016-team-delivery/spec.md) · [Plan](../../specs/016-team-delivery/plan.md) · [Tasks](../../specs/016-team-delivery/tasks.md) |
| 017 | Stable Core readiness | 1 | 011, 014–016 | [Spec](../../specs/017-core-readiness/spec.md) · [Plan](../../specs/017-core-readiness/plan.md) · [Tasks](../../specs/017-core-readiness/tasks.md) |
| 018 | Adaptive Balanced delivery | 1 | 014, 016, 017 | [Spec](../../specs/018-adaptive-balanced/spec.md) · [Plan](../../specs/018-adaptive-balanced/plan.md) · [Tasks](../../specs/018-adaptive-balanced/tasks.md) |
| 019 | Balanced delivery performance | 1 | 014, 017, 018 | [Spec](../../specs/019-delivery-performance/spec.md) · [Plan](../../specs/019-delivery-performance/plan.md) · [Tasks](../../specs/019-delivery-performance/tasks.md) |
| 020 | Adaptive execution | 1 | 018, 019 | [Spec](../../specs/020-adaptive-execution/spec.md) · [Plan](../../specs/020-adaptive-execution/plan.md) · [Tasks](../../specs/020-adaptive-execution/tasks.md) |
| 021 | Fewer model turns | 1 | 020 | [Spec](../../specs/021-fewer-model-turns/spec.md) · [Plan](../../specs/021-fewer-model-turns/plan.md) · [Tasks](../../specs/021-fewer-model-turns/tasks.md) |
| 022 | Efficient teams | 1 | 021 | [Spec](../../specs/022-efficient-teams/spec.md) · [Plan](../../specs/022-efficient-teams/plan.md) · [Tasks](../../specs/022-efficient-teams/tasks.md) |
| 023 | Review continuity | 1 | 022 | [Spec](../../specs/023-review-continuity/spec.md) · [Plan](../../specs/023-review-continuity/plan.md) · [Tasks](../../specs/023-review-continuity/tasks.md) |
| 024 | Decision context and minimum participation | 1 | 023 | [Spec](../../specs/024-decision-context/spec.md) · [Plan](../../specs/024-decision-context/plan.md) · [Tasks](../../specs/024-decision-context/tasks.md) |
| 025 | Behavioral evidence | 1 | 024 | [Spec](../../specs/025-behavioral-evidence/spec.md) · [Plan](../../specs/025-behavioral-evidence/plan.md) · [Tasks](../../specs/025-behavioral-evidence/tasks.md) |
| 026 | Overlapping delivery | 1 | 025 | [Spec](../../specs/026-overlapped-delivery/spec.md) · [Plan](../../specs/026-overlapped-delivery/plan.md) · [Tasks](../../specs/026-overlapped-delivery/tasks.md) |
| 027 | Actionable review | 1 | 026 | [Spec](../../specs/027-actionable-review/spec.md) · [Plan](../../specs/027-actionable-review/plan.md) · [Tasks](../../specs/027-actionable-review/tasks.md) |
| 028 | Verified repair and delivery | 1 | 027 | [Spec](../../specs/028-repair-delivery/spec.md) · [Plan](../../specs/028-repair-delivery/plan.md) · [Tasks](../../specs/028-repair-delivery/tasks.md) |
| 029 | Team efficiency and operator effort | 1 | 028 | [Spec](../../specs/029-team-efficiency/spec.md) · [Plan](../../specs/029-team-efficiency/plan.md) · [Tasks](../../specs/029-team-efficiency/tasks.md) |
| 030 | Autonomous quality and operator effort | 1 | 029 | [Spec](../../specs/030-autonomous-quality/spec.md) · [Plan](../../specs/030-autonomous-quality/plan.md) · [Tasks](../../specs/030-autonomous-quality/tasks.md) |
| 031 | Portable local team across clients (post-beta) | 1 | 030 | [Spec](../../specs/031-portable-team/spec.md) · [Plan](../../specs/031-portable-team/plan.md) · [Tasks](../../specs/031-portable-team/tasks.md) |
| 032 | Universal projects and shared teams | 1 | 004, 005, 008, 009, 015, 031 | [Spec](../../specs/032-universal-projects/spec.md) · [Plan](../../specs/032-universal-projects/plan.md) · [Tasks](../../specs/032-universal-projects/tasks.md) |
| 033 | Project operations in Office | 1 | 032 | [Spec](../../specs/033-team-operations/spec.md) · [Plan](../../specs/033-team-operations/plan.md) · [Tasks](../../specs/033-team-operations/tasks.md) |
| 034 | Coordinated work in Office | 1 | 033 | [Spec](../../specs/034-coordinated-work/spec.md) · [Plan](../../specs/034-coordinated-work/plan.md) · [Tasks](../../specs/034-coordinated-work/tasks.md) |
| 035 | Company operations | 1 | 008, 009, 034 | [Spec](../../specs/035-company-operations/spec.md) · [Plan](../../specs/035-company-operations/plan.md) · [Tasks](../../specs/035-company-operations/tasks.md) |
| 036 | Company intelligence | 1 | 034, 035 | [Spec](../../specs/036-company-intelligence/spec.md) · [Plan](../../specs/036-company-intelligence/plan.md) · [Tasks](../../specs/036-company-intelligence/tasks.md) |
| 037 | Multi-team business and dashboard | 1 | 032–036 | [Spec](../../specs/037-business-portfolio/spec.md) · [Plan](../../specs/037-business-portfolio/plan.md) · [Tasks](../../specs/037-business-portfolio/tasks.md) |

[Core 1.0 release path](../../specs/017-core-readiness/tasks.md#core-10-release-path)

## Release evidence

The owner ratified the constitution and approved the architecture on 2026-12-11.

[ALVEO Core v0.1.0-beta.1](https://github.com/pvelp/alveo/releases/tag/v0.1.0-beta.1)
shipped on GitHub on 2026-12-23. See the [public download checks](../../specs/011-release/evidence/core-beta-1.md).
The [Core 1.0 local rehearsal](../../specs/017-core-readiness/evidence/core-company-imports.md)
covers the proposed upgrade and rollback. Its artifacts are private.

[ALVEO Core v0.1.0-alpha.4](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.4)
shipped on GitHub on 2026-12-18. See the [release verification](../../specs/011-release/evidence/core-alpha-4.md).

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
