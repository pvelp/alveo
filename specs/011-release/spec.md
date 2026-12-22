# Feature Specification: Quality, packaging and releases

**Feature**: `011-release` | **Created**: 2026-12-11 | **Status**: Draft

**Input**: [ALVEO master brief](../../docs/project/index.md#intake-provenance), §§4, 12–16 and acceptance scenarios 1–11.

## User Scenarios & Testing

### US1 — Verify the full product (Priority: P1)

Reviewers record reproducible acceptance evidence and independently verify the integrated revision.

**Acceptance**

1. **Given** a release candidate with integrated code and approved canonical specs, **when** all applicable offline, protocol, platform and live suites run and converge, **then** each acceptance scenario has attached evidence and every missing mandatory proof blocks release.

### US2 — Ship installable and maintainable artifacts (Priority: P2)

Maintainers can build, verify, install and document the product in clean environments.

**Acceptance**

1. **Given** a clean checkout and documented target OS matrix, **when** maintainers build wheel, sdist and optional sidecar and run clean installs, **then** commands, package contents, release manifest, licenses and documentation match the actual artifacts.

### Edge Cases

Wrong revision or wheel, unresolved ADR, skipped live check, outdated documentation, missing license notice, unavailable platform, and sidecar service disabled.

## Requirements

### Functional Requirements

- **FR-011-001** — Enforce reproducible requirement-to-evidence tracing, deterministic validators, independent review, scoped repair attempts, convergence and drift checks. Evidence MUST bind the integrated identity and distinguish pass, fail, skip and not run. Waivers require an approved policy and owner and cannot override hard gates.
- **FR-011-002** — Verify browser-independent clean installs and wizard/AI parity, lifecycle, capabilities and uninstall. Run brownfield and new-project SDD journeys, two concurrent features, safe canonical updates, context drift and real provider fixtures. Keep existing backlog ownership and user workspace unchanged.
- **FR-011-003** — Verify multi-repo and mono-repo task DAGs, contracts, bounds, re-planning, cancellation and crash recovery. Verify standalone finance, installed skills, reviewed learning transfer and provenance-aware derived artifacts.
- **FR-011-004** — Require version-pinned real Codex and Claude invocations, OpenBot package and live AG-UI event/approval round trip, and runtime-boundary and recovery checks. Separate live tests from offline deterministic/contract tests and record permissions and environments without exposing secrets.
- **FR-011-005** — Build sdist, wheel and optional OCI image, lock dependencies and pinned CI actions, compute checksums, produce SBOM and sign or attest artifacts. CI MUST cover Linux x86_64/ARM64, macOS ARM64 and WSL2 acceptance evidence, GitHub Actions and GitLab templates, static checks and dependency, secret and container scanning. Live checks run only in authorized environments.
- **FR-011-006** — Provide install, uninstall, upgrade, restore and rollback guides, troubleshooting, architecture, API and schema reference, threat model, security disclosure, integration tutorials, hook/plugin and skill authoring, licensed catalog and examples. README MUST show actual wizard and AI prompt usage, current capability matrix and actual product visuals.
- **FR-011-007** — Create a versioned release record with accepted requirement references, evidence, changes, known limits, artifact digests, third-party notices and distribution instructions. Separate ready-for-publication from actual publication and capture owner authority for external actions.
- **FR-011-008** — Verify software delivery against the pinned AI-DLC lifecycle and Evolution in a Spec Kit project, including upstream asset integrity, phase-to-artifact mapping, sole ownership, checked native Sensor evidence and transfer of an independently evaluated Skill or Power. Test a blocked migration with an omitted gate and separate native live capability receipts from source audit results.
- **FR-011-009** — Verify the workspace changes from CR v2.1 against the pre-change product journeys on the same candidate. Cover an existing and a new project, a shared employee in two assignments, isolated workspaces, optional Obsidian, external Git repositories, file-based Work/Codex handoff, current specification and release references, conflict-safe migration and rollback. Use synthetic data in automation. Record client-dependent checks separately, including the actual operating mode and unavailable capabilities.
- **FR-011-010** — Allow independent qualification of the base CLI on macOS ARM64 and Linux ARM64 and x86_64. Bind each named scope to the candidate, distribution, platform results and mandatory checks. Preserve full qualification and require additional signed evidence for managed Codex.
- **FR-011-011** — Use Conventional Commits and Release Please for a reviewed Core version and changelog PR. Map SemVer prereleases to canonical Python versions in both package metadata and the uv lock. Verify one immutable build across the Core hosts, attest its provenance and support separately approved GitHub Releases and PyPI Trusted Publishing without long-lived publishing tokens.

### Key Entities

Evidence, CheckResult, ReleaseRecord, Waiver, PlatformReceipt, SBOM, ArtifactAttestation.

## Success Criteria

### Measurable Outcomes

- **SC-011-001** — The linked test suite proves that stale or absent proof blocks acceptance and signed owner approval only permits policy-authorized waivers.
- **SC-011-002** — The linked test suite proves that acceptance scenarios 1–4 pass with current artifact versions and real SDD invocations where required.
- **SC-011-003** — The linked test suite proves that acceptance scenarios 5–8 pass on an integrated revision with deterministic protection checks and evidence.
- **SC-011-004** — The linked test suite proves that acceptance scenarios 9–10 emit local and live receipts, and missing live preconditions remain visible as not run.
- **SC-011-005** — The linked test suite proves that isolated uv installs and artifact digests validate published intent on each target platform, with offline mandatory checks separate from opt-in vendor checks.
- **SC-011-006** — The linked test suite proves that doc examples invoke real installed command paths and generated schema/API references match the integrated release.
- **SC-011-007** — The linked test suite proves that acceptance scenario 11 proves completeness and a prepared record cannot claim publication or untested capabilities.
- **SC-011-008** — A current Spec Kit delivery fixture reaches Evolution with a scoped receipt, leaves only one canonical spec/plan/backlog, and records the actual upstream component versions and qualification gaps.
- **SC-011-009** — A reviewer can reproduce the baseline compatibility, isolation and handoff journeys in the release plan on the same revision, inspect exact-byte preservation and see a measured six-preset context comparison. An unavailable client, missing mandatory constraint, stale result or unverified restore prevents acceptance of the affected journey.
- **SC-011-010** — Build and install the base wheel and source distribution, run local journeys without vendor credentials and prove that missing gates, skipped checks, changed candidates and profile substitutions cannot prepare a scoped record. Preserve unscoped review and separate publication approval.
- **SC-011-011** — Prove version and inventory consistency, reject unreviewed changes and mismatched approvals, and check the same wheel and sdist on all three platforms. Record hosted preparation, approval, GitHub assets and installation from the PyPI release as distinct outcomes. Never publish from a pull request or on an ordinary push.

## Assumptions

Use the [constitution](../../.specify/memory/constitution.md), [project index](../../docs/project/index.md) and [ADR](../../docs/project/adr.md). Capabilities that lack verified prerequisites remain explicitly unavailable.

## US2 — Chat-start qualification

- **FR-011-012** Deliver the conversational path via the protected release flow. Verify the signed GitHub assets and installation by package name through uv on PyPI. Record each destination separately.
- **SC-011-012** Demonstrate the installed startup journey in fixtures and the entire user journey in a separately authorized real project with native Codex chats. Distinguish the two. Retain the existing owner and platform gates.

- **FR-011-013** P0 — Offer a reversible CLI update using a reviewed local wheel and the dedicated uv installation boundary. Preserve the active CLI if verification or staging fails. Keep installation by package name subject to FR-011-012.

## US2 — First public Core beta

- **FR-011-014** Freeze feature work at 030 for the first public GitHub Core beta. Permit qualification, documentation and fixes for release blockers. Keep the stable, PyPI and Full qualifications independent.
- **SC-011-014** Integrate only reviewed public files on top of the published main history. Verify the integration and rehearse the bot's beta proposal against the same three Core installation targets. Confirm the exact release metadata, changelog, checksums and workflow outcomes. Keep preparation, owner approval, signing and deployment distinct.
