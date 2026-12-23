# Implementation Plan: Quality, packaging and releases

> Use Superpowers test-driven development, independent review and verification within the
> [canonical tasks](tasks.md).

**Specification**: [spec.md](spec.md) | **Date**: 2026-12-11

## Summary

Compose reproducible verification receipts and prepare portable distributions with uv.

## Technical Context

Python 3.12+, typed application services, uv, pytest, and the local-first platform described in
the [platform plan](../001-platform/plan.md). Use actual provider contracts and fixtures.
Separate executable use cases from server and CLI transport.

## Constitution Check

Require exact canonical refs and appropriate authorization. Retain private provenance under its
original scope. Do not equate protocol shape, environment capabilities and deployed verification.
Record owner approvals for material effects and evidence before acceptance.

## Source structure

quality/ tracks acceptance and convergence. CI runs a matrix using locked environments. Build wheel and sdist and install each in a fresh uv tool environment. Exercise a local Git URL pinned by commit in automated CI and a documented remote Git URL when available.

## Proposed interfaces

EvidenceVerifier.verify(requirement_ref, result, revision) -> VerifiedEvidence. ReleaseAssembler.prepare(scope, revision, evidence, artifacts) -> ReleaseRecord. Publisher is a distinct operator-controlled process.

## Implementation boundaries

Separate offline deterministic checks, real protocol tests, runtime enforcement matrix and authenticated live checks. Report exact environment, tool versions, failing commands and proof gaps. Keep live secrets out of pull requests. Verify package resources after installation. Use optional service containers only for optional integrations.

## Review focus

Check a corrupted wheel, direct Git revision example, clean uninstall, mandatory skipped check, runtime version skew, and public capability claimed before verified release.

## Dependencies and verification

Follow the [project graph](../../docs/project/index.md#backlog-and-dependency-graph).
The [tasks](tasks.md) name the verification suite and expected behavior for each requirement.

## Release acceptance cross-reference

The table maps the local master brief's acceptance scenarios to their implementation and
evidence owners. Record proof and status in the canonical tasks and release record.
[Intake provenance](../../docs/project/index.md#intake-provenance)

| Scenario | Feature requirements | Verification task |
|---|---|---|
| 1 · Clean install and bootstrap parity | [001](../001-platform/spec.md), FR-001-001–008 | T002, T005 |
| 2 · Existing custom Spec Kit with concurrent features | [003](../003-canon/spec.md), FR-003-006 and FR-003-008–012 | T002 |
| 3 · Complete new project SDD and stale context | [003](../003-canon/spec.md), FR-003-007–014; [005](../005-orchestration/spec.md), FR-005-006, FR-005-012–013 | T001, T002 |
| 4 · Brownfield provider choice and backlog ownership | [001](../001-platform/spec.md), FR-001-004, FR-001-007; [003](../003-canon/spec.md), FR-003-001–006 | T002 |
| 5 · Monorepo and multi-repo DAG, teams and recovery | [005](../005-orchestration/spec.md), FR-005-001–013 | T003 |
| 6 · Standalone finance and scheduling | [010](../010-solo/spec.md), FR-010-001–005 | T003 |
| 7 · Superpowers, Powers and reviewed learning transfer | [004](../004-registry/spec.md), FR-004-006–012, FR-004-016; [009](../009-learning/spec.md), FR-009-001–005 | T003 |
| 8 · Project answers and audience-safe derived artifacts | [008](../008-knowledge/spec.md), FR-008-001–005 | T003 |
| 9 · Live Codex, Claude and OpenBot plus protocol contracts | [006](../006-runtimes/spec.md), FR-006-001–009; [007](../007-sidecar/spec.md), FR-007-001–009 | T004 |
| 10 · Security and recovery controls under negative tests | [002](../002-security/spec.md), FR-002-001–011; [005](../005-orchestration/spec.md), FR-005-008–011 | T001, T004 |
| 11 · Installation, artifacts, licenses, docs and release review | [011](spec.md), FR-011-001, FR-011-005–007, FR-011-010 | T001, T005–T007, T010–T012 |
| 12 · AI-DLC composition and Evolution | [003](../003-canon/spec.md), FR-003-017; [005](../005-orchestration/spec.md), FR-005-014–015; [009](../009-learning/spec.md), FR-009-006–007 | T008 |

For local reporting, require milestone handoff, foreground reconciliation
and patch acceptance in journey 5, Desktop second-opinion checks in
journey 9, daily learning and the offline review scorer in journey 12
and workspace enumeration in journey 13. Missing suites must prevent
a local pass. These checks do not replace authenticated host evidence.

## CR v2.1 regression sequence

1. Before changing behavior, identify the checkout, dirty feature inputs, installed toolchain and last tested revision. Run the existing CLI, bootstrap, registry, context, migration and handoff suites. Record any pre-existing failure alongside its command and environment.
2. Use synthetic temporary directories for two workspaces with colliding IDs, one Vault with Unicode and spaces, a dirty external Git checkout, two linked repositories and a business project with none. Retain the original command and v1 manifest forms. Compare hashes of user-owned files, links, Git index and dirty content across discovery, preview, attach, retry and rollback. Verify rollback preserves intervening user edits and reports a conflict. For a real migration require an owner-reviewed inventory, exclusions, plan, recoverable backup and restore proof.
3. Assign one existing employee to two projects, address the employee directly and change one project's policy, source or spec during work. Test access before indexing and export, cache invalidation, required-context overflow, ambiguous roots, absent files, symlinks, untrusted instructions, secret-shaped fixture markers and conflict-safe result import. Check that the generated Dashboard and cross-role product claims cite the appropriate canonical and release records.
4. Compare the six task presets against the same approved synthetic corpus and quality checks. Report median initial-context reduction against the agreed baseline, calls, repeated reads, duration and provider-reported usage when available. Preserve unknown measurements. Link the candidate's context manifest, knowledge source revisions and workflow budget receipt to each comparison.
5. Verify the file handoff locally in both directions. Capture a separate owner-authorized live Work/Codex receipt using the supported client, approved folder or minimal export, returned artifacts and reviewed import. Record version, visibility, limitations and disposition for each mode. Run the full locked suite, schema and static checks, installed-wheel CLI examples and the target OS matrix on the integrated candidate. Publish capability claims only at the level supported by these receipts.

## Candidate verification and record preparation

Use a private owner-reviewed JSON plan pinned by an independently supplied SHA-256.
Bind one registered checkout, revision, exact artifact inventory, check reports and
per-requirement independent consistency decisions. Resolve the current accepted task and
its bounded generation from the coordinator journal. Preserve the existing repair path
and report unresolved checks without dispatch. Verify every check's report and referenced
output bytes locally. Only an explicitly optional omission may carry an owner signature.
Use the registry extra for Ed25519 verification. Preserve the original outcome.

Expose the check through the existing owner audit CLI. Assemble the versioned record only
after comparing current inputs and decisions again. Bind any separate owner publication
intent to that record and an exact destination. This command performs no external action.
[Local verification decision](../../docs/project/adr.md#adr-019--offline-release-review)

## Packaging and guide verification

For T005 and T006, build once per test session from frozen sources. Exercise
the installed wheel, generated OpenAPI and documented CLI examples in isolated
stores. Check the signed or independently pinned inventory before trusting a
received candidate. Keep build and test environments separate from signers
and provider accounts. Require explicit WSL2 and image reports from protected
disposable hosts. [Installation and scan evidence](evidence/installed-distributions.md).

## Integrated journeys for T002, T003, T004, T008 and T009

Use a fixed mapping of release scenarios to the actual integration, contract,
security and acceptance suites. Run these suites against one candidate. Record
collected, passed, failed and unavailable checks per file. Reject empty, partial
or drifted runs. Pin the reviewed product, verification code, schemas, locks
and canonical feature specifications and plans before and after the run. Keep
the candidate digest separate from a Git commit and from the distribution
inventory in the owner-reviewed release plan.

Keep independent live checks opt-in. Accept only current evidence bound to
the selected candidate, pinned profile, campaign and approved scope. Separate
the operator's observations from independent verification. Require distinct
pinned keys and byte-checked outputs. An absent credential, isolation proof,
manual client or deployment remains a visible gap. Never use a local test
server or a provider fixture as an authenticated vendor observation. Record
local deterministic results independently of release eligibility.

## Independent release qualification

Apply ADR-027 to the existing release assembler. Select core, core-codex or
full before assembling evidence. Exercise the same offline local journeys
for both Core profiles, report exclusions and verify additional signed
observations only for profiles claiming live capabilities. Pin installation
results for the same wheel and sdist and enforce the profile's platform and
security checks. Test downgrade, replay and omission through the CLI. Keep
the full default pipeline and test the base package independently in CI.

## Contributor secret checks under ADR-030

Under FR-011-005, test ignore patterns against local state and tracked inputs.
Use a repository-local pre-commit hook and an independent GitHub Actions job
with read-only access and full history. Check the pinned Kingfisher release
before use. Test clean and synthetic staged content, including partially staged
files. Keep dependency scanning separate. Verify host settings and record
the status of hosted runs independently from local proof.

## Hosted security checks under ADR-031

Run Python and Actions CodeQL analysis and separate dependency and image
scans alongside the installation matrix. Exercise missing coverage and
blocking findings in tests. Verify the hosted checks against the pushed
revision. Keep the offline release image scan on its provisioned host.

## Core publication

Follow ADR-032. Propose a version and changelog in a reviewable PR.
Check the manifest against both Python version fields and the tag. Build
Core once, run the Core scenario suite and base-package scans, then use
the exact same inventory for the three host checks and provenance.
Require the existing owner-reviewed release record, the exact candidate
revision, a successful Verify run and an independent destination approval.
Recheck the downloaded inventory before each external action. Preserve
completed destinations when another destination fails. First target
`v0.1.0-alpha.1` (`alveo-cli==0.1.0a1`).

## Second GitHub Core alpha

Qualify the interactive brief and OpenBot changes for GitHub only under
ADR-032 with a fresh Release PR, owner review, pinned package inventory
and destination-specific decision. Retain all three Core platforms, scans,
attestations and independent review. This delivery does not certify external
worker accounts, publish to PyPI or reuse the first publication decision.

## Chat-start qualification

After platform and orchestration testing, verify an installed wheel with a fresh
project. Require an owner-authorized live project for the independent native journey.
Prepare only a clean public-base diff. Follow the [publication procedure](../../docs/releases/publishing.md)
and verify GitHub and PyPI separately. No release approval can be inherited from setup.

### Publication confirmation for T015, T018 and T019

After protected publication, use read-only jobs to compare the destination with the approved inventory, install into isolated uv stores and verify conversational startup from the installed package. Require the GitHub verification before retiring the release proposal. Exercise local controls on a fresh distribution and keep the two hosted receipts separate.

### T004 evidence preflight under ADR-049

Share the live profile inventory, two-pass evidence review and cross-profile
uniqueness checks between the installed audit command and scenario runner.
Verify missing, replaced, invalid, reused and valid inputs with synthetic
signatures in tests/live/test_runtime_acceptance.py. Test inventory with
the base wheel. Signed host observations remain separate acceptance gates.

### Local CLI update

Reuse the dedicated uv installation lifecycle and immutable wheel hashes
under ADR-051. Bind a dry run to the active installation, trusted package
and destination. Install offline into a fresh private slot, verify CLI
health, activate only through the existing rollback-aware package
manager and report the exact recovery command. Avoid system-wide updates
and silent network fallback. Test with actual uv tool stores.

For already staged installations (T022), reuse bootstrap package upgrade
without new write permissions. Infer the original base only from a
dedicated bin/alveo launcher, including after switching. Keep an explicit
installation override for recovery. Never infer a provider from PATH.

Include the offline milestone, coordinator and office tests in journey 5
and the opt-in delivery preview in journey 12. Verify the mapping with
`tests/contract/test_core_scenarios.py`. These checks do not qualify a
live worker or authorize any release.

Keep the Astro proposal, inventory and Balanced routing contracts in
Core journey 5. The installed Astro delivery rehearsal needs the local
compiler and Linux cache. Only its exact Docker case belongs to Full.

### T023 · GitHub Core alpha.4

Use the protected Release Please proposal and the exact reviewed main
revision under ADR-027 and ADR-032. Verify the three Core installation
targets, workflow results, security checks, inventory, attestations and
independent review before requesting a fresh GitHub-only owner signature.
After protected deployment, compare all five release assets, install the
wheel in a fresh uv tool directory and check interactive startup, stack
advice, resume and the demo office on synthetic inputs. Preserve the prior
release and the user's active CLI. PyPI and live provider acceptance retain
their own gates.

### Local evidence for the remaining acceptance checks

For T002, T004, T005 and T009, keep the [local results](evidence/remaining-gates.md)
separate from signed observations. Journey 7 requires operator review.
Journey 12 also requires the applied-chat lesson checks. Journey 11 must
exercise Linux and WSL evidence validation, uv installation and the local
publication rehearsal. Journey 13 requires feature context isolation.
Omitting any of those files must produce an incomplete journey. These tests
cannot attest to a platform, provider, publication or real transfer.

### Future signing review

Before proposing a change to ADR-032 or ADR-065, evaluate Cosign separately
for distribution artifacts, operator decisions and independent evaluation
receipts. Compare identity and issuer binding, offline verification, privacy
of project metadata, replay across projects, revocation and verification of
historical signatures. Include a migration and rollback exercise on synthetic
records. A future ADR and owner approval are required before changing trust
roots, sending metadata externally or accepting a different signature format.

## First public Core beta

The owner requested a feature freeze after 030 and authorized an integration
merge after successful CI and review. Use a clean checkout based on public
main. Preserve prior changelog and release metadata. Exclude local history,
private trials, journals and signing material. Run Kingfisher before push.
Use the normal release automation with a one-time Release-As footer for
0.1.0-beta.1 and the beta prerelease series thereafter. Review the bot's
proposal and run Verify and Core candidate on its exact head before owner
review. Keep all protected approval and signature gates. Do not publish
from the rehearsal. See [publishing](../../docs/releases/publishing.md).

### Return to a project with an outstanding patch

Exercise a pending patch after the active Spec Kit feature changes. Keep
the original delivery rows visible. Only offer patches belonging to the
selected feature. If no patch matches, ask the owner to select the original
feature. Do not write to the project or advance the checklist. Integrate
the fix through a reviewed change on main and refresh the generated
release proposal before the next rehearsal.
