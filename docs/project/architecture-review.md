# Independent architecture review

**Initial disposition — conditionally support the design for implementation planning.** A typed Python modular monolith with SQLite WAL and an optional authenticated local service fits the required standalone, brownfield and team workflows. Implementing or shipping the design requires distinct evidence. This review covers the initial proposal against the master brief. No implementation or live adapter tests formed part of this assessment. [Master brief](index.md#intake-provenance) · [Platform plan](../../specs/001-platform/plan.md)

## Architecture choices

| Choice | Decision and qualifying conditions |
|---|---|
| Coordinator and storage | Keep authority in one coordinator per project with durable transactions and fenced leases across CLI and sidecar clients. Use a host-local filesystem for SQLite WAL. Verify the SQLite library linked at runtime against the upstream WAL fix or a documented backport. Test consistent online backup and restore, including the referenced artifact generation. Multi-host deployment would need shared coordination and equivalent recovery evidence. [SQLite WAL](https://sqlite.org/wal.html) · [SQLite online backup](https://sqlite.org/backup.html) |
| Canonical data | Keep norms, intent, design, tasks and releases with their designated providers. The manifest resolves IDs, current owner and source for each field. Database caches are rebuildable. Preserve conflicting user edits, block only affected work and present reconciliation to the owner. |
| Workspaces | A worktree supports parallel editing but shares refs and configuration. Expose a private scoped snapshot to untrusted workers or protect host-side metadata with actual OS isolation. The coordinator imports a bounded diff and independently checks the integrated revision. [Git worktree](https://git-scm.com/docs/git-worktree#_refs) |
| Isolation and deployment | In-process execution suits trusted parsing and validation. A child process requires verified OS restrictions on filesystem, credentials, networking and descendants. A restricted container adds a separate filesystem and tighter resource controls but depends on host mounts and privileges. A disposable VM provides a separate kernel for higher-risk workloads at higher startup and administration cost. Preserve simple CLI operation without Docker. A profile that cannot enforce a required boundary offers metadata-only or manual handling. |
| Sidecar and adapters | Keep transport optional and share the same command, identity, approval and persistence layer with the CLI. Localhost is a routing choice. Authenticate clients and authorize tenant, project and object on every request. Prove native controls per supported runtime/version/OS combination before offering a mutating profile. |

## Conditions and release evidence

Severity prioritizes design risks. Each condition below is open until evidence exists for the product version under review.

| Severity / owner | Condition for closure |
|---|---|
| Critical · Security and runtime owners | Verify that worker processes, hooks and plugins cannot perform out-of-scope reads, writes or network calls or reach shared Git control data, host credentials or the release principal. Distinguish the effects actually denied by the runtime from settings reported by its probe. [Policy](../../specs/002-security/spec.md) · [Adapters](../../specs/006-runtimes/spec.md) |
| Critical · Identity and service owners | Demonstrate that only the authenticated human principal can grant a sensitive operation, the executor cannot accept its own work, and changed payloads, stale policy and replayed actions are rejected at the effect boundary across CLI, AG-UI and MCP. [Services](../../specs/007-sidecar/spec.md) |
| High · Provider and scheduler owners | Freeze the feature path, cwd, base revision, canonical refs, policy, selected skills and lease generation per assignment. Recheck the relevant hashes at start, acceptance and integration. Run overlapping feature updates, stale-worker recovery and a manual edit during completion. Confirm byte preservation for unknown Markdown and dirty files. [Orchestrator](../../specs/005-orchestration/spec.md) |
| High · Storage and integration owners | SQLite, the filesystem and remote receivers have separate commit points. Persist intent, unique effect key, expected state and receipt. On restart reconcile uncertain outcomes before a retry. Track each repo revision and partial integration explicitly. Exercise interruption before and after each commit point and restoration of a backup predating an external receipt. [Orchestrator](../../specs/005-orchestration/spec.md) |
| High · Knowledge and registry owners | Apply the same ACL to search indexes, events, evidence, derived documents and exported bundles. Validate removal of proprietary data before independent cross-project evaluation. Show the previous lock remains stable after promotion and unsafe revoked versions fail on subsequent use. [Threat model](./threatmodel.md) |
| High · QA and release owners | Re-run trusted checks against the integrated commit and built artifact from a reviewer identity distinct from the worker. Record platform, dependency versions, command, status and evidence digest. Keep offline fixtures, actual protocol contract tests and account-backed live runs separate. Unrun mandatory gates keep the release incomplete. [Release](../../specs/011-release/spec.md) |

## Dependencies and decisions

1. Establish canonical field ownership, immutable references, trust classification and permission vocabulary. Probe upstream versions and capabilities before committing to specific invocation methods.
2. Deliver a read-only discovery slice, then safe configuration apply, compare-and-set provider updates, storage recovery, effect journaling and independent evidence collection. Exercise these paths from the CLI before introducing additional transports.
3. Implement scoped worker execution, cancellation, fencing, budget reservation and review. Introduce parallel scheduling only after a single worker can recover without repeating an effect.
4. Put real adapters, service transports and continuous schedules through those same boundaries. Cross-project learning depends on scoped provenance, isolated evaluation and controlled publication. Public capability claims require release records.

The project owner decides provider/backlog ownership, adoption of material ADRs, platform and runtime trust profiles, substantial contract changes, privilege expansion, new data destinations, promotion and external publication. Engineering can choose reversible module boundaries and test fixtures within these decisions. Record the decision, scope, approver, revision and expiry where applicable. Open product acceptance cases remain in the canonical backlog. [Draft decisions](./adr.md)

## Follow-up review of the written design

On 2026-12-11 the independent reviewer compared the written platform plan and ADR-001 through ADR-007 to the initial conditions. ADR-002, ADR-003 and ADR-004 explicitly assign effect ownership, freeze feature state and require evidence of containment. ADR-005 resolves the integration target provisionally and preserves the distinction between protocol and vendor E2E proof. The plan supports progression to owner review. ADR-002, ADR-004, ADR-005 and ADR-006 retain their stated approval conditions.

Three details affect implementation acceptance. First, reserve an approval and its effect intent in the same transaction so a crash cannot leave a reusable grant beside an uncertain external result. Second, disclose the guarantees of each canonical writer. An advisory lock plus atomic replacement still allows lost updates from an independent editor that ignores the lock. Providers lacking an enforceable conditional write need a conflict-preserving handoff. Third, keep conflicting resources blocked when cancellation leaves a worker running, even if its lease has expired. These obligations now appear in the feature plans. Their closure requires concurrency and interruption evidence. [Security plan](../../specs/002-security/plan.md) · [Orchestration plan](../../specs/005-orchestration/plan.md)

## AI-DLC reuse review

The four pinned source trees support a compositional architecture. Upstream stage definitions and
deterministic checks can be reused with verified inputs. Native AI-DLC owns an intent's progress
and authored deliverables. Collaborative AI-DLC owns both orchestration state and its graph's
authored artifacts. Spec Kit already persists its own workflow checkpoint. Every delegated
run scope needs exactly one execution owner and no duplicate owner for its planned work.

Import parity must resolve methodology release, every custom stage and gate, original statuses,
current artifact digests and owner approval provenance. A fallback to a base workflow that omits
a custom gate blocks automatic continuation. Source-supplied approval strings are insufficient.
Superpowers scratch progress and AI-DLC runtime graphs are evidence and recovery aids, with
no authority over canonical task status.

The upstream Learning Loop can retain approved project practices in files that later stages
reread. The Evolution boundary must keep raw histories private and separate the local correction,
evaluated candidate and promotion decision. Critical policy checks are enforced at the assigned
tool or effect boundary even where an upstream profile allows an override.
[Source audit](aidlc-upstream.md) · [Reuse decision](adr.md#adr-008--ai-dlc-profile-and-upstream-reuse)
