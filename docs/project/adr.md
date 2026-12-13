# ALVEO architectural decisions

Decision status applies to this project design. The [project index](index.md) owns feature order.
The owner approved ADR-002, ADR-004, ADR-005 and ADR-006 on 2026-12-11.

## ADR-001 | Python package and uv

**Status** Accepted for planning as a reversible technical choice. The owner selected uv distribution.

Use Python 3.12+ with typed domain models, Pydantic and a Typer CLI. Package `alveo-cli` with
PEP 621 metadata and a wheel. Publish a console script of the same name. uv tool installation
from a checkout, immutable Git revision and wheel is the primary distribution path. pipx is
a compatibility path. Use optional extras for server and provider SDKs. Keep the separately
pinned Spec Kit checkout tooling in `.specify/tooling`.

A Node monolith would align with some provider clients. Python gives the requested packaging,
typed schema ecosystem and standard SQLite bindings while keeping optional Node CLIs at the
process boundary. Release proof includes normal entry point tests from a clean uv tool store.
The `alveo` distribution name is occupied on PyPI. The provisional distribution name
`alveo-cli` returned HTTP 404 from PyPI's JSON API on 2026-12-11. Recheck availability
before publication. The Python import and CLI stay `alveo`.

## ADR-002 | Local modular coordinator and durable effects

**Status** Accepted by the owner on 2026-12-11.

Use a Python modular monolith with an optional loopback service. The coordinator is the sole
authority on state transitions and reconciliation for a given local workspace. Use SQLite on a
single host and local filesystem. For concurrent WAL, gate on the SQLite fixes recorded in the
[architecture review](architecture-review.md). Shared filesystems and multi-host coordination
require a separately approved design with verified fencing semantics.

Give workflow effects stable identities and durable intent, expected state, approval bindings
and receipts. The coordinator applies canonical file mutations under lock with an expected
digest and atomic replacement. Remote mutations require backend-recognized idempotency or a
reconciliation path. Restore checks canonical refs, owner grants and effect receipts before
resuming. Define the transaction protocol in the
[orchestration plan](../../specs/005-orchestration/plan.md).

An external queue and database could support multi-host deployments and would add services,
failure modes and installation requirements to the primary local product. An in-memory
coordinator would lose leases and effect state during recovery.

## ADR-003 | Artifact ownership and feature-scoped SDD

**Status** Accepted for planning. Adopts the user's Spec Kit and ownership requirements.

Use the project index as the only editable feature dependency and priority list. Use each
feature's Spec Kit files for its requirements, plan and task status. Keep corrective tasks
and release evidence bound to those files. In adopted projects, keep the selected existing
provider and explicitly define any tracker field ownership. The coordinator exclusively
updates canonical checkboxes based on evidence, lock and expected preimage. Use per-run effective
feature path, checkout, base commit and isolated feature configuration. A whole-feature
upstream executor is serialized and admitted only if its actual boundary matches the package.

Setup links existing project documents through `specification.canonical_links` in the managed
registration. For an unspecified project-level role, use the conventional `docs/project/`
path and report when it is missing. This fallback stays outside Spec Kit's feature directory
and requires no changes to upstream parsers. Keep provider-owned constitution and feature
references in their provider. A registration can retain the capabilities observed when it was
approved. Live capability reports and reference digests always come from the current files.

Attach, detach and restore lock the local project while applying a reviewed registration change.
Detach atomically archives the owned registration on the same filesystem and retains its exact
bytes for rollback. Use a no-replace rename on supported hosts so an unrelated file at the
destination survives a conflict. Restart project-bound services after replacing the registration.
Portable bundles use a separate versioned JSON envelope with a digest and omit credential
references and local descriptions. Imports pass through the same reviewed setup compiler.

The interactive project wizard uses that same compiler. Accepted answers can be retained as
private, append-only checkpoints tied to the exact project and journal directories. Publish
the first checkpoint with its directory in a single no-replace step. Compilation uses the
canonical root captured before prompting. Applying the registration still requires the
fresh reviewed setup digest.

Role and team creation use the same checkpoint protocol with separate wizard identities.
Compile their proposed definitions with the existing registry authoring compiler. Exact
role versions and review rules are checked before producing a preview. Registration and
execution remain separate authority decisions.

Registry intake uses bounded uncompressed tar and a separately pinned lock containing file
digests and source provenance. Staging uses a private, no-replace local directory and assigns
inert owner-only file permissions. Signed locks use the optional registry dependency
PyCA Cryptography at the same version already pinned for MCP. [Python tarfile](https://docs.python.org/3/library/tarfile.html) · [Ed25519 API](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/) · [PyCA licensing](https://github.com/pyca/cryptography/blob/main/LICENSE).

Registry install retains verified content and publishes paired Skill and Power lock files as
immutable generations. A single scoped journal revision selects which pair is active. Review
binds the expected revision and current registration so an interrupted stage or a stale plan
cannot silently change the active locks. Historical dependency pins and resource revocations
apply to updates and rollback.

Portable registry transfer requires separate source and destination owner grants for the exact
registrations and selected input lock. Verify detached origin signatures on the transferred
lock. Restrict staging to screened, inert definitions with their reviewed legal notices and
the exact dependency closure. Keep portable staging separate from installed generations.

## ADR-004 | Worker isolation and brokered capability grants

**Status** Accepted by the owner on 2026-12-11.

Start offline local operations in a core CLI without a container. Confine execution of
untrusted repositories, code, plugins and model-driven tools to separately identified workers
with verified enforcement. Use native runtime sandboxing only for profiles whose path,
network, environment and process guarantees are demonstrated end to end. Use isolated
restricted workers and brokered tools where the native runtime boundary is insufficient.
For more sensitive executable inputs, use a disposable VM or a boundary with equivalent proof.
Offer metadata-only or manual handoff where the required controls cannot be enforced.

The coordinator owns credential references, durable approval state and agent authority.
A grant binds owner identity, tenant, project, operation, precise target, payload digest,
current policy/context, expiry and unique use. Do not mount common Git metadata, host keychains,
container sockets or ambient credentials in a worker. For a required runtime profile, unavailable
enforcement blocks the profile. See the [threat model](threatmodel.md).

A trust-only profile and a blanket container requirement were considered. The former gives
insufficient guarantees for material tasks. The latter adds a service to ordinary local
discovery and ledger operations while still requiring separate approval and effect controls.

## ADR-005 | OpenBot upstream and protocol adapters

**Status** Accepted by the owner on 2026-12-11.

The target named in the brief is CopilotKit/OpenBot. Integrate its version-specific tenant
packages and authenticated AG-UI sidecar without forking. The installed Nightly Labs OpenBot
Desktop belongs to another upstream and requires its own verified adapter. Record observations,
licensing and coverage in the [integration audit](integrations.md). Keep direct CLI use,
protocol tests and vendor-dependent live E2E independently reproducible.

Prefer agent invocations scoped through the coordinator. Spec Kit's own workflow runner is
supported only when its stages and checkpoints can have a single execution owner and all
project gates can be enforced. Use negotiated protocol bindings for MCP rather than assuming
one revision is compatible with every observed host.

## ADR-006 | Product licensing

**Status** Accepted by the owner on 2026-12-11.

Choose Apache-2.0 for ALVEO-owned code, schemas and catalogs. Preserve MIT notices for
Spec Kit, Superpowers and other redistributed MIT material, and preserve Apache-2.0 notices
where applicable. Runtime binaries and separately licensed vendor services remain optional
user-provisioned integrations. Resolve transitive package obligations against the eventual
release SBOM. The alternative MIT license is shorter. Apache-2.0 adds explicit patent terms
suitable for a multi-contributor project.

## ADR-007 | Development Spec Kit pinned through uv

**Status** Accepted on 2026-12-11 following the owner's request to update.

Use the official 1.5.0 commit and a project-local locked environment, independent of global
Spec Kit and product runtime dependencies. Install the upstream Codex integration and keep
template provenance intact. The [toolchain guide](../../.specify/tooling/README.md) records usage.

## ADR-008 | AI-DLC profile and upstream reuse

**Status** Accepted as the design response to the owner's 2026-12-11 AI-DLC and Evolution scope.
Qualification and proof are tracked in the canonical feature tasks.

ALVEO is a portable AI-DLC and agent workforce framework. Set `ai-dlc` as the standard
software delivery profile. A lifecycle profile defines phases, stage mappings and gates.
A spec provider owns authored artifacts. A workflow executor owns execution within a declared
run scope. A runtime adapter invokes an agent. The three roles must be selectable and
inspectable independently.

For a Spec Kit project, use AI-DLC stage semantics and compatible upstream checks with canonical
Spec Kit sources. Stage mappings persist IDs, refs, digests and evidence only. Keep the
ALVEO coordinator as owner of the enclosing lifecycle. Prefer a verified native Spec Kit
subflow when it can own its delegated invocation and preserve its required gates. Reuse
documented CLI and skill entry points and supported extensions/overlays. Do not fork the engine
or import private internals. Keep one checkpoint writer for each delegated execution scope.
Use bounded native stage calls when the alternate execution owner cannot preserve the policy
and scoped acceptance contract.

| AI-DLC phase | ALVEO execution in a Spec Kit project | Canonical record |
|---|---|---|
| Initialization | Discover existing rules and provider, prepare project or attach, approve constitution as applicable | Project index and owner-approved constitution |
| Ideation | Capture intent, evidence and backlog intake, with feasibility or user research when relevant | Existing provider backlog, research references and feature intake |
| Inception | Specify, clarify, plan, define contracts, tasks, analyze and obtain required decisions | Existing `spec.md`, `plan.md`, contracts, `tasks.md` and ADRs |
| Construction | Map units and Bolts to referenced work packages, run scoped implementers and inspect material results | Canonical tasks, code, tests and verifier receipts |
| Operation | Converge, verify release, observe outcomes and handle explicit deployment or support work | Release record, operational evidence and approved external action |
| Evolution | Review captured experience, evaluate candidate Skills and Powers, approve promotion and pin revisions in later work | Private experience and the versioned Evolution registry |

Reuse AWS Labs AI-DLC v2.12.0 in two bounded ways. Consume pinned stage definitions, CLI probes
and compatible deterministic Sensors only through documented entry points and validated inputs.
Offer native delegation for an explicitly selected AI-DLC-owned intent in a qualified profile.
An already owned Spec Kit feature cannot simultaneously start an AI-DLC native intent over the
same deliverables. An owner-approved migration must preserve mappings, receipts and recovery,
with an exact version and compatibility check. Lifecycle selection does not authorize upstream
installs, native hooks, credentials, direct remote writes or a weaker sandbox.

Reuse Collaborative AI-DLC's native migration sample artifacts and test fixtures for
source-verified graph dependencies, attempt-bound evidence, callback races and checkpoint
projection. The AWS sample's cloud orchestration and artifact store remain outside the
local core. Use its exported data through a bounded reader, not its private Lambda APIs.
For reusable pure behavior, prefer the existing supported component. If its private Node
module closure is incompatible, retain the pinned behavioral fixture and port only the
necessary rules with traceable provenance.

Reuse the official Superpowers skills and compatible implementation tooling. Bind planning and
review to canonical paths. Any transient helper ledger stores execution refs and reports.
ALVEO implements the narrow ownership bridge, permission checks, portable coordination
beyond provider capabilities, and the Evolution promotion boundary. Do not recreate upstream
functions that meet those constraints through an existing interface.

### Evolution boundary

Reuse authorized AI-DLC Learning Loop receipts as provenance for candidate generation.
Capture only approved observations and relevant test/review outputs; a model diary or private
conversation is outside the import interface. A retained correction grants neither cross-project
visibility nor executable permission. Power candidates include a dependency and permission delta.
Use independent evaluation against a baseline and unseen projects, preserve release evidence,
and require authorized promotion before a new immutable version is available. Active and
existing locks change only under explicit policy or a recorded safety revocation. A failed
candidate or disabled learning leaves product release evidence and canonical requirements intact.

Private capture reconstructs task outcomes from the frozen package and exact journal event.
History, structured observations, schedules, and replay checkpoints bind to the registration
instance. Capture and scheduler commits recheck opt-in under the bootstrap registration lock.

Private candidate intake uses structured procedural edits. Resolve source identity and rights
before screening. Deduplicate accepted procedural text separately from private provenance.
The local CLI binds reviewed intake authority to the registered project and journal, and binds
commit approval to the fresh receipt. A saved intake decision conveys no publication, execution
or promotion authority.

Private promotion binds one exact version to signed transitions with four distinct signer
identities and an owner-pinned baseline. Ready, failed and withdrawn states remain local.
Reload current source rights after evaluating a release and before its journal commit.
Owner-provisioned authority documents are digest-checked observations. Journal CAS serializes
promotion transitions, and arbitrary edits to the authority documents are outside that CAS.

For local reuse, keep the source journal authoritative. Bind a destination selection to
one reviewed version, source release and target registration with separate signatures
from the source human approver and the destination owner. The signing window limits
initial adoption. Revalidate on each lookup under ordered project locks. A missing
source, changed authority, withdrawn release or revoked dependency prevents lookup.
Only the inert procedure crosses into project context. This reversible choice trades
disconnected use for withdrawal checks without replicating private evidence.

[Source comparison and alternatives](aidlc-upstream.md) ·
[Canonical-provider spec](../../specs/003-canon/spec.md) ·
[Lifecycle spec](../../specs/005-orchestration/spec.md) ·
[Evolution spec](../../specs/009-learning/spec.md)

## ADR-009 | Read-only Git discovery and completion reuse

**Status** Accepted as reversible implementation choices on 2026-12-11.

Use Dulwich 1.2.21 under its Apache-2.0 option for bounded in-memory parsing of observed Git
index and commit/tree metadata. Keep application filesystem scopes and size limits at
the discovery boundary. Do not initialize a general repository or invoke Git commands that can
run project filters and hooks in discovery. Unsupported metadata, incomplete inventory and
ambiguous state yield unknown dirty status. [Dulwich release](https://pypi.org/project/dulwich/1.2.21/)
· [Index API](https://dulwich.readthedocs.io/en/latest/dulwich.index.html)

Use the completion generator in pinned Typer 0.29.3 with an explicit shell selection. Generating
the script requires neither an interactive process tree nor changes to shell startup files.
The smoke test checks an actual completion response using the installed command.
[Typer completion](https://typer.tiangolo.com/tutorial/options-autocompletion/)

## ADR-010 | Bind run plans and journal decisions

**Status** Accepted as an additive implementation decision on 2026-12-11.

Use the project event sequence as the optimistic concurrency boundary for trusted local
owners. A transaction checks the expected head before a new write. An identical committed
event may return its original receipt and conveys no new dispatch authority. Keep schedule
state, lease transitions, effect claims and reconciliation in the existing scoped journal.
Unconfirmed execution holds its reservations until trusted cleanup and reconciliation.

Require a current verification receipt when a registered project declares `quality` or the
frozen package has high risk. The scheduler records the receipt as the cause of acceptance.
The transition rechecks the exact scheduler result, policy snapshot, optional waivers and
input digests on retry. Historical receipts without a policy snapshot remain readable.
Use one assessment stream per frozen task and verification profile. A newer decision
supersedes the previous receipt, and an identical retry reuses the latest assessment.

Capture a private SQLite checkpoint and the exact selected run's referenced artifacts.
The packet may include other rows from the same current project scope. Restore into an inert
directory for verification and reconciliation, keeping the source journal untouched.

Bind a planned Spec Kit run to the selected lifecycle, declared risk, applicable route
gates, current artifact digests and checkpoint owner. Preserved historical runs can still
be inspected. A plan lacking a lifecycle binding requires review before current admission.
Read stage edges and conditional classifications from the pinned upstream source. A skip
reason is a proposed route decision and any dependent stage still requires evidence of the skip.
[Orchestration plan](../../specs/005-orchestration/plan.md)

Use a reviewed declarative hook revision in the existing scoped journal for built-in
pre-dispatch vetoes and redacted post-event observations. Re-evaluate the veto at the same
expected head as the effect claim. Protect pending observations before policy replacement,
and make replay resumable with an idempotency key and checkpoint for each policy revision.
Apply the remaining hook deadline to SQLite lock waits and check it before committing.

Store the redacted audit stamp and UTC decision clock in the same event as an authorized effect
claim, terminal observation, or reviewed hook denial. The audit view uses scoped digests for
identities and references, checks integrity, and applies 90-day visibility retention. Preserve
historical execution evidence for recovery. A local digest cannot attest against its OS owner.
[Security plan](../../specs/002-security/plan.md)

Bind private knowledge drafts and proposals to the current registration instance. The bootstrap
lock covers the registration check and commit. Pre-binding rows remain in the original SQLite
namespace. A current owner can resubmit reviewed requests with current references. Reconcile
the recorded output and source identities together. Preserve idempotent proposal receipts
after a linked file changes. [Knowledge plan](../../specs/008-knowledge/plan.md)

Publish private FTS generations with native no-replace semantics. Bind each generation to the
provider and exact currently eligible references. Recheck ACL and source digests after staging.
Return only current canonical references after a second read-time authorization check.

## ADR-011 | Verify distributions with a patched Python build

**Status** Accepted as a reversible verification choice on 2026-12-11.

Use the standard-library SQLite driver and retain the runtime check for the WAL-reset fix.
Verify Linux distributions with the Python builds selected by uv 0.13.14. A previous uv
distribution selected SQLite 3.50.4 on both Linux architectures and failed the expected
gate. The verified Python 3.13.18 Linux distribution links SQLite 3.54.1.
Keep the interpreter separate from the wheel and sdist and export the dependency SBOM from
the lockfile. CI uses pinned actions, a digest-pinned GitLab image and separate tool
environments for the wheel and sdist. Release evidence records the actual environments.
[SQLite fix](https://sqlite.org/wal.html#the_wal_reset_bug) ·
[uv release](https://github.com/astral-sh/uv/releases/tag/0.13.14) ·
[CycloneDX export](https://docs.astral.sh/uv/concepts/projects/export/)

## ADR-012 | Local transport and canonical context inspection

**Status** Accepted as an additive implementation decision on 2026-12-11.

Use the optional FastAPI and Uvicorn profile for the local Sidecar. Bind the console
listener to loopback and use owner-private project bindings, token fingerprints and
expiry. Protected operations fail closed when owner provisioning or the cursor key
changes. Signed cursors bind the actor, resource and relevant revision. Publish an
OpenAPI document generated by the installed transport views.

Use the pinned AG-UI Python models and encoder for scoped run observation, and the
official MCP Python SDK for local stdio discovery, context and bootstrap previews.
Execution admission, approvals and remote registration retain their requirements
in the canonical integration tasks.

Resolve Spec Kit, OpenSpec, cc-sdd and explicit native ownership before reading
context. Report competing sources for operator selection. Native manifests contain
references to their selected canonical documents. Shared discovery treats the native
manifest as ownership evidence, and alternate contexts remain read-only.
[Sidecar plan](../../specs/007-sidecar/plan.md) ·
[Canonical provider plan](../../specs/003-canon/plan.md)

## ADR-013 | Rename the pre-release project to ALVEO

**Status** Approved by the owner on 2026-12-11. The constitution's name change is editorial.

Use ALVEO (Agent Lifecycle, Verification, Evolution, and Orchestration) as the product name.
Use `alveo` for the CLI, Python module and built-in namespace, `alveo-cli` for the distribution,
and `.alveo` for new local registrations. Change the preview-era protocol names and regenerate
the Sidecar contract in the same revision. Preserve historical proof and intake bytes.

Migrate the former AgentFactory registration through an explicit preview and exact approval.
Read the owner-private source and bind its byte digest and file identity to the normal setup
plan. Bind the exact native ownership manifest where present. Publish a new registration with
portable settings. Preserve the old directory and
existing canonical files. A single legacy native manifest stays readable at its original path.
When two native manifests are present, stop for resolution of canonical ownership. Existing
run journals, signed grants, approvals and credential references require separate reconciliation
or rebinding. The existing finance ledger is readable in the same checkout. Its unchanged CSV
row format accepts the old header on import.

## ADR-014 | Primary CLI workflow and setup defaults

**Status** Accepted as a reversible CLI design decision on 2026-12-12.

Keep setup, status, project context and run planning discoverable in the first command
group. Group existing specialist commands by purpose and show work-package tooling
separately in run help. Preserve command paths and structured output for existing callers.

After the user selects the project kind, identifier and specification provider, the setup
wizard can fill its unanswered options from the existing defaults. Store the resulting
answers as one normal checkpoint. Compile and review the plan through the shared bootstrap
path. Back, skip, resume and explicit settings remain available.

Offer the packaged software team from the same wizard. When chosen before the provider,
use the single detected owner or no provider for a project without specification artifacts.
Hold at provider selection if discovery is incomplete or ambiguous. The setup preview
binds the team and role content, exposes declared Skill references and uses the existing
registration approval. Activation and runtime grants remain separate.
Keep runtime automation and per-attempt ceilings behind the optional advanced setup
questions. Record them in the ordinary runtime and budget settings so wizard, manifest
and resumed setup use the same compiler. A runtime preference grants no permissions.
When a ceiling is set, require a known upper bound for that metric at package admission.
Omitting the optional settings retains the existing setup path.

[Platform plan](../../specs/001-platform/plan.md)

## ADR-015 | Local request run intake

**Status** Accepted as an additive local CLI decision on 2026-12-12.

Use the existing run CLI and journal for a registered project whose specification
provider is `none`. A local Markdown or text file supplies the request. Bind the path
and exact bytes to the project registration, checkout, selected route and private
journal. Approval records an inert snapshot. A subsequent edit makes the recorded
input stale. The request body stays in the source file.

The CLI can read, check and cancel these receipts within the same registration.
Use the project lock when approving or cancelling a local request run. Sidecar
operations retain the Spec Kit contract. Scheduler admission and checkpoint recovery
continue to require their qualified inputs.

**Optional employee selection under ADR-017.** For a local request, include the
employee revision, pinned role and Skills, runtime, assignment slot and digest of the
entire reviewed Workspace binding in the existing plan. Require the exact registered
repository in that project. Keep the local Workspace store path out of the receipt.
This intentionally invalidates the plan on any binding change. During enqueue take
the project lock first and try a shared Workspace lock without waiting. Retry after a
concurrent update. Unassigned requests retain their existing representation.
[Workflow plan](../../specs/005-orchestration/plan.md)

## ADR-016 | Registry locks in local request plans

**Status** Accepted as an additive local CLI decision on 2026-12-12.

Use the active registry generation for the registration and private directory already
selected by a local request run. Expose available Skill and Power identities and digests
from the verified package closure. Bind that snapshot to the reviewed plan. A project
without an active generation retains its existing plan format. A later registry commit
requires fresh review of the affected request.

Serialize the registry journal commit with request enqueue under the project lock. Keep
version selection under the existing registry approval. The run carries references
for context selection. Runtime activation continues to require its own grants and checks.
[Registry plan](../../specs/004-registry/plan.md)

## ADR-017 | Workspace identity and source ownership

**Status** Approved by the owner on 2026-12-12. Read-only inspection of explicitly
supplied roots follows ADR-009.

Existing registrations identify a project instance and authorize use of a selected local store.
A Vault can serve several projects, and two Workspaces can legitimately reuse a project or
employee ID. Treating a common directory, store path or Vault note as a grant could join them.

**Decision.** Bind a stable Workspace ID to a private local root map and policy revision.
Preserve existing project registrations as a single-project operating mode. Add explicit links
to existing project instances, employee definitions and knowledge sources, validated in that
Workspace. Resolve organization policy through an approved trusted binding. Content discovered
in notes is ordinary input. Derive search indexes and Dashboard pages from those sources. Reuse
the approved registry for portable professional profiles and keep grants and project information
on the assignment. A reviewed source map can retain business documents in Git or a Vault.
The approved specification provider continues to own engineering artifacts.

**Alternative.** A separate private store and registration for each Workspace needs fewer schema
changes but duplicates project attachment and requires enforcing isolation at every store entry
point. Making Vault YAML the mandatory source of role, policy and project identity would require
rewriting existing registrations and migrating user files. That option has the largest adoption
and rollback cost.

**Compatibility and migration.** Prototype the additive mapping on synthetic projects first.
Existing imports and single-project commands must still work. Test ID collisions, reattachment
and access revocation before exposing cross-root access. The owner chooses Workspace authority,
profile ownership and canonical business sources before applying any migration. An external
Work destination and its permitted data classes require a separate explicit decision.

**Initial implementation.** Keep the portable declaration separate from the machine's
private root map. Bind approval to the store, directory identities, any existing ALVEO
repository registration and the previous map. Recheck under the owner-store writer lock
before publishing. The short form chooses the workspace ID for its single project and
`local-v1` for its policy revision label. The manifest form can declare several projects,
logical source IDs and a different policy revision. Enforcement of an employee's access
remains with the scoped assignment and authority checks.
[Implementation evidence](../../specs/001-platform/evidence/workspace-binding.md)

For business documents the approved map keys an artifact kind by workspace and project.
Each entry names a member root and a portable relative Markdown path. An owner lookup
checks the reviewed root and file metadata at the time of the request. The binding
digest covers the declared locator. Document revisions and employee read grants belong
to the consuming knowledge and policy layers. Existing Workspace declarations can omit
the optional source map, organization and departments and retain their binding bytes.

**Setup and discovery.** Under the approved identity boundary, use explicit
`setup --workspace` selection for a new single-project binding or a portable
manifest. A new starter takes the exact packaged roles and versions and stores
the selected runtime per assignment. Infer the project ID only from a single
registration in the same root observation as the preview. Require an explicit
manifest to group several registrations. Preserve existing project setup and
avoid a second registry of Workspace identities by enumerating the selected
private store on demand. Directory status is a point-in-time owner observation.
[Owner guide](../cli-guide.md#bind-a-workspace)

## ADR-018 | Private owner task snapshots

**Status** Accepted as an additive local CLI decision on 2026-12-12 under ADR-015 and ADR-017.

An owner can review an assigned request as one generated Markdown file in the existing
private journal directory. Use a digest of the bytes, a 24-hour validity window from
preview and a separate explicit confirmation. Keep prose out of journal events. Record
authorization before publishing, and retirement before cleanup, so retries can reconcile
the exact same file and cannot reactivate a retired approval. Recreate current inputs on
every check. An expired file remains on disk until the owner removes it. Cleanup is
limited to the authorized bytes. The local snapshot carries no runtime or sharing grant.
External audiences remain subject to separate policy and approval.
[Runtime plan](../../specs/006-runtimes/plan.md#t012-owner-local-preparation)

## ADR-019 | Offline release review

**Status** Accepted on 2026-12-12 for the read-only local verifier under ADR-002 and ADR-010.

Use the existing project drift journal as the source of independent review. An operator
supplies the digest of the complete reviewed release plan through a trusted channel
outside candidate files. That plan pins the scope, gate classifications, report hashes,
artifact inventory and owner verification key. Never execute commands in reports.
Use separate domain-bound Ed25519 messages for optional waivers and recording an
owner's intent for a specific external destination. Neither message can authorize
a worker or establish actual publication. Treat output as private preparation evidence.
[Release plan](../../specs/011-release/plan.md#candidate-verification-and-record-preparation)

## ADR-020 | Scoped local assignments and recovery checks

**Status** Accepted on 2026-12-12 as reversible local implementation choices under
ADR-008, ADR-010 and ADR-017.

Keep the canonical task and feature identifiers in the existing package. For an
explicit phase or full feature, bind all open members in order and the exact
backlog digest to the enqueued run. Use the existing scheduler transaction for
file, task, feature and declared resource conflicts. Copy only selected text
preimages into fresh private Git repositories and return staged changes for
independent integration. Keep the original checkout untouched. Require separate
runtime isolation and authorization.

Use local scoped assignments while provider execution is unverified. Report
project gaps against canonical links and existing independent comparison
receipts. Keep Superpowers practices as pinned, license-preserving inputs to
the same plan and policy checks. A capability preview grants no access.

Retain the original journal as checkpoint owner. Require qualified receiver
observations to resolve uncertain claims and a fresh policy check for recovery.
A restored packet cannot become an authority source. Existing editor-owned
files require an owner handoff where conditional replacement is unavailable.
[Scope](../../specs/003-canon/plan.md#scoped-implementation-handoff) ·
[Registry](../../specs/004-registry/plan.md) ·
[Orchestration](../../specs/005-orchestration/plan.md)

## ADR-021 | Scheduler observations and local integration evidence

**Status** Accepted on 2026-12-12 for local orchestration under ADR-010, ADR-017 and ADR-020.

Use the current scheduler journal to refresh team recommendations. Let the
owner bind workflow steps to package IDs. The refresh checkpoint suppresses
unchanged advice and grants no permissions. Keep the existing observation-only
command for projects without a scheduler. At assignment, independently check
each exact grant and slot against the current scheduler head. Keep a retired
worker's checkpoint reference with its package and hold its resources until
cleanup is confirmed.

Use the existing verification receipt and project lock for local integration.
Reconstruct selected files from checked preimages and staged changes. The
trusted verifier supplies its own deterministic contract, security and
end-to-end checks. A task cannot provide code for those checks. Retain the
check revision and per-repository outcomes in the receipt. Keep authenticated
provider use and remote operations outside this decision.

Publish scoped lifecycle observations through the existing journal. A team
review request and a release verification receipt are explicit local actions.
Replaying them cannot change an owner decision or publish a release.
[Orchestration plan](../../specs/005-orchestration/plan.md#local-scheduling-and-integrated-review)

## ADR-022 | Local context previews, handoff and review

**Status** Accepted on 2026-12-12 as reversible delivery choices under ADR-010,
ADR-012 and ADR-017. This adds no live adapter, external destination or role.

Keep the resolver local. Revalidate scoped sources and policy on every lookup,
cache only derived terms and passage positions in the process, and require
trusted continuity for a delta. The owner CLI binds review to the assignment
and source inventory. Separate heuristic counts from supplied observations.
The agreed comparison uses every authorized full document once within the same
budget. [Paired measurement](../../specs/008-knowledge/evidence/dashboard-usage.md#t010)

For vaults publish immutable, content-addressed Markdown generations in the
selected root after preview. A refresh checks the prior generation if supplied.
This leaves earlier versions on disk and protects concurrent editor changes.
With no public evidence grant the shared pages show unknown values.
[Vault guide](../cli-guide.md#publish-a-workspace-dashboard)

Keep file exchange separate from the owner's private brief. Pin a recipient,
authorized content and distinct worker and reviewer keys in the private run
journal. Verify signed, linked return states against current artifacts and
assignment. The journal stores receipts. The canonical owner retains sole
control over changes to source tasks. No transport is invoked.
[File contract](../../specs/006-runtimes/evidence/file-exchange.md)

Use the existing project journal and plan enqueue operation for deferred
review across authenticated local transports. Bind an independent operator's
decision to its exact request, expiry and grants. A linked response can resume
only a current approved plan. MCP stdio defaults to inspection and requires
an owner pin for a specific decision. Removing a grant invalidates replay.
[Local protocols](../sidecar.md)

## ADR-023 | Local adoption, workflow ownership and observation

**Status** Accepted on 2026-12-12 for reversible local implementation under
ADR-004, ADR-007, ADR-008, ADR-010, ADR-012 and ADR-017.

Use separate, preinstalled uv tool directories with owner-only retirement
slots for reversible replacement. Leave the default shared uv installation
under uv management. For Workspace adoption, attach an existing Markdown
locator in place. Bind the preview to the private store, source bytes,
inventory and backup. Revalidate before changes and preserve ambiguous
ownership and links for operator review. No personal files are migrated by
discovery. [Operations guide](../cli-guide.md#inspect-and-adopt-an-existing-note)

Check control receipts separately from vendor profile qualification. A scoped
policy decision binds one object and recipient. Recheck grants on reads and
redirects and at disclosure. An owner-bound local credential handle is single
use. No network request or worker execution follows from a positive policy
check. Keep external destinations and additional permissions subject to owner
approval.

Give one coordinator ownership of direct progress or a compatible native
workflow checkpoint for a run. Reconcile ambiguous execution before retry.
Restrict optional hook dispatch to a reviewed local reference export. Preserve
custom stages, gates and unsupported statuses at the handoff. The authenticated
[terminal](../sidecar.md#use-the-keyboard-console) reads the same scoped
journal and calls the existing decision service. It has no independent status.

For local Evolution, consume a single approved terminal Operation shard with
a bounded wait. Reuse the private capture rules and accepted scheduler proof.
Store a receipt only for the authorized outcome. Release and task state
remain independent. [Observation guide](../cli-guide.md#observe-operation-completion)

## ADR-024 | Scoped delivery, employee activation and worker dispatch

**Status** Accepted on 2026-12-12 for reversible implementation within ADR-004,
ADR-017 and ADR-023. Existing owner approval and qualification gates remain in force.

Use generated schemas and examples for offline manifest inspection. A portable
employee revision can extend a packaged role. Resolve effective instructions and
competence in the current Workspace before use. Keep the project assignment,
review identity and live permissions separate. Installing a Power conveys no
execution rights. Recheck the assignment and required grants when using content.

Route one delivery through the current workflow owner. Represent tracker mirrors
as conditional edits to scoped aggregate labels. Keep the source field authoritative.
A missing receiver precondition blocks writes. Reconcile uncertain outcomes before
retry. Limit the first provider transfer to an existing Spec Kit project and a
reviewed native mapping over the same files. Back up the private registration,
switch it under lock and verify the resulting ownership and hashes.

For managed worker dispatch, bind a single command and input to a leased work
package and an approved effect. Require independent runtime measurements and
enforcement receipts. Keep policy, native account setup and executable control
outside the adapter. Deliver progress incrementally. Publish a proposal for review
only after schema validation and a successful observed exit. Cancellation and
uncertain external effects still use the existing journal and recovery rules.

The optional local inference broker uses one dedicated loopback listener and
read-only disclosure of pinned inputs. A trusted host must independently verify
the listener, measured capabilities, isolation and authorization. No default
listener, API credential, external transport or production entitlement is enabled.
[Worker and local model contracts](../runtime-adapters.md#coordinator-integration)

## ADR-025 | Conditional publication and qualification evidence

**Status** Accepted on 2026-12-12 for reversible implementation under ADR-004,
ADR-007, ADR-019 and ADR-024. No publication or new worker privileges are implied.

For an explicitly selected owner-controlled bare Git original, publish one
reviewed checkbox update on the existing branch with an exact parent and
verified objects. Bind the approval to the existing branch, checkout, task
handoff and accepted proof. Use the Git ref lock and a durable claim. Retain
owner handoff for ordinary editor-managed files and unsupported repositories.
There is no second editable backlog. [Conditional publication](../../specs/003-canon/evidence/task-handoff-inspection.md#conditional-branch-publication)

Use the pinned native AI-DLC CLI for local validation. Verify identity, source
bytes and structured verdict independently of process exit. Keep native
checkpoint ownership exclusive. A successful Sensor cannot release a gate.
Join a private Evolution receipt to the exact accepted package, workflow
route and current Spec Kit references before counting it as evidence.

Select existing permanent OpenBot registrations through the supported UI.
Read back identity, endpoint and grants before serving mapped observations.
Keep internal workers and human decisions in ALVEO. The loopback Compose
example exercises the sidecar separately from licensed deployment evidence.
[Operator instructions](../openbot-integration.md)

Bind the acceptance collection to the working candidate, including dirty
files and canonical task definitions. Keep independent operator observations
separate from the local suite. A reviewed campaign binds two distinct
verification keys and a unique nonce to the candidate and scope. Credentials
and raw transcripts stay on the operator's worker. A successful smoke test
does not by itself enable the corresponding profile or permit publication.
[Acceptance checks](../releases/qualification.md)

## ADR-026 | Separate the Sidecar runtime from build tools

**Status** Accepted on 2026-12-13 as a reversible packaging choice under
ADR-011. The CLI installation and worker permissions stay unchanged.

Keep the digest-pinned uv image in the offline build stage. Copy the
managed Python runtime and installed application into the digest-pinned
non-root [Distroless CC image](https://github.com/GoogleContainerTools/distroless).
The base-only variant lacked the required GCC runtime library in the ARM64
trial. Remove the installed pip package from the disposable staging copy.
Keep package metadata and verify imports, the CLI and SQLite under UID 65532.
The upstream [build project license](https://github.com/GoogleContainerTools/distroless/blob/main/LICENSE)
is Apache-2.0. Preserve separate component notices and review distribution
obligations for the Debian libraries and interpreter before release.

This reduces installed dependencies while retaining the existing scan
policy. The [image check](../../specs/011-release/evidence/installed-distributions.md#runtime-image)
continues to block on outstanding findings.

## ADR-027 | Independently qualified Core releases

Accepted by the owner on 2026-12-13. Windows and live Claude qualification
are unavailable. A base CLI installation can be reviewed and released
independently of optional workers and services.

Use the same package and source tree. Scope the release record and evidence
to a named profile chosen before verification. Core covers the base CLI on
macOS ARM64 and Linux ARM64 and x86_64. Core with Codex adds the four Codex
observations. Full retains all existing obligations including WSL2, Claude,
OpenBot and Sidecar. These boundaries concern qualification only. Preserve
runtime restrictions and every open integration task.

Keep the existing owner-pinned inventory, consistency reviews, verification
and separate publication decision. Include the profile and source candidate
in the inventory digest. Unscoped records remain readable and convey no
profile. A narrower record cannot satisfy a broader request. No migration of
stored projects or expansion of authority is required.

## ADR-028 | Operator delivery to Codex and OpenBot Desktop

Accepted on 2026-12-13 for the owner's requested integrations under
ADR-005 and ADR-024. Keep the two OpenBot products separate. Use the
installed Nightly Labs Local scripts interface through a constrained loopback
client and reuse the pinned Codex CLI and ALVEO proposal decoder. Do not
distribute either client or grant their agents workspace access.

Support one explicitly approved operator transfer of an issued portable
exchange to a designated external client. Revalidate the assignment, audience,
content and policy at delivery. Require a separate delivery grant, a fresh
preview and a durable claim before disclosing the task. Limit output to
untrusted review material. No automatic retry on uncertainty, task acceptance,
project write, account change or implicit provider call. The operator owns
the isolated recipient and its external privileges. This transport does not
qualify a managed worker or inherit its grants. Preserve the existing broker,
lease and independent verification requirements for managed execution.

## ADR-029 — Scoped code proposals and independent client review

Extend ADR-028 for the requested code, tests and review flow. Use an opt-in
portable exchange policy listing editable files, read-only context and new
files. The assigned client proposes Python file contents and requests the
fixed unittest profile. The operator separately approves the exact proposal
for offline testing, then a different client for advisory review of that
same proposal and result. Use the existing pinned local Python image,
without pulling it, exposing the host or trusting agent-selected commands.
Keep receipts in the exchange journal and proposals, patches and findings
in private content-addressed storage. Each stage has its own policy grant,
preview, claim and evidence. Keep human acceptance and application outside
these grants. No new access is implied by installing a client or by a legacy
policy. The operator verifies account separation and Desktop permissions.

## ADR-030 — Offline secret checks for ALVEO development

Use MongoDB Kingfisher 2.22.0 (Apache-2.0) in this repository's pre-commit
hook, GitHub Actions and distribution checks. Keep the system installation
unchanged. Check the Git index locally and reachable history in CI. Disable
validation, update checks, inline suppressions and credential output. Treat a
scanner error as a failed check. Permit one recorded fingerprint of a synthetic
localhost fixture in historical scans only. Keep the hook installation local
to ALVEO and preserve existing hooks. GitHub Secret Scanning and Push Protection
provide additional repository controls. Do not install hooks in user projects
during ALVEO setup.

## ADR-031 — Hosted source, dependency and image checks

Run GitHub CodeQL security-extended queries for Python and Actions on the
public repository. Only the analysis job can write security events. Do
not upload analysis databases. Reuse the pinned Trivy version for both
uv locks and the locally built OpenBot example. Do not publish images.
Reject missing coverage and high or critical findings with available
fixes in Trivy. Report unfixed findings for review. Keep the release
Sidecar OCI scan and its stricter offline acceptance policy unchanged.
Reconsider Semgrep when a project-specific rule needs a second engine.

## ADR-032 — Reviewed Core releases

Keep ALVEO's scoped release assembler and separate publication authority.
Use Release Please for PRs and changelogs only. Use SemVer tags and PEP 440
Python package versions. The first alpha targets Core under ADR-027.
An ordinary push cannot publish a distribution. Build once, qualify those
bytes on the three Core targets and attest the immutable inventory. Keep
private review data outside GitHub. Require an owner-signed intent bound
to the reviewed candidate and a separate protected deployment for each
destination. Never supply a PyPI password or reuse a publishing credential
in a build job. Reject an existing release rather than replacing it.

## ADR-033 — Interactive project brief authoring

Owner-approved on 2026-12-13 for FR-003-018. Add an interactive `alveo brief` before registration
or planning. The operator selects an isolated OpenBot Desktop recipient or a
dedicated Codex profile. Treat this as a separate permission for authoring
text. Never infer it from project or worker permissions. Use the existing
pinned client transports. No repository discovery, tool use by ALVEO, run
dispatch, automatic retry or acceptance of requirements. An external agent's
own tools and account remain under operator control.

Accept free text or explicitly selected `brief.md` in the current directory.
Preview the exact recipient and message before each of at most two sends.
Ask up to five project-specific questions, allow unknowns, then request a
structured proposal in the author's language. Distinguish commitments,
suggestions, unresolved questions and observable acceptance checks. Render
the original description with the proposal locally. Review before writing.
Create `brief.md` for new projects or a separate `brief.proposed.md` for
an existing file. Never replace user files. Neither file becomes a Spec Kit
specification or task list. Preserve ADR-028 for assigned work.

## ADR-034 — Bounded OpenBot task batches

Owner-directed on 2026-12-13 with permissive defaults. Extend ADR-028 only for a separately approved,
finite batch of Spec Kit tasks. A local preview pins canonical task inputs,
role-to-recipient bindings, the exact outbound messages, Desktop identity,
concurrency and maximum dispatch count. One approval covers initial sends in
that preview only. No standing consent, ambient repository access, agent
configuration changes, automatic tool approvals or acceptance of tasks.
Schedule only independent items marked parallel, with distinct recipients
and non-overlapping scopes. Block dependencies pending canonical acceptance.
Claim before disclosure. Retain private results for validation and human
review. Bind rework to the same task and reviewed feedback with another
confirmation, consuming the original budget. Do not retry unknown outcomes.

Desktop 0.89.0 Local scripts reports delivery state, not billable usage or
an enforceable per-turn cost ceiling. Enforce counts and concurrency locally.
Refuse monetary or token ceilings that cannot be guaranteed. The owner
configures the external agent's actual permissions and provider spending
controls. No live dispatch or account changes are authorized by this ADR.
