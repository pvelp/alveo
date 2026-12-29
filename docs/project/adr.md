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

## ADR-035 — Chat-assisted project connection

The owner selected the P0 chat workflow on 2026-12-14. Use reversible CLI
composition over the existing bootstrap, diagnostic and registry interfaces.
Keep the goal and clarifications in the initiating chat. Pass only structured
choices to ALVEO. The coordinator can use the packaged guide immediately
or offer a separately reviewed project-local Codex Skill. Never change global
client configuration, edit existing instructions or start agents at setup.
The current chat coordinates. Host subagent threads depend on explicit
delegation and host support. OpenBot recipients stay in OpenBot.

Keep discovery observational. Use a local recipient count when available,
with explicit recipient selection deferred to the existing delivery flow.
Distinguish Codex UI from the pinned CLI and installed clients from verified
execution. Reuse the software starter or solo mode. Suggest relevant members
and release-pinned Superpowers practices without installing or authorizing
them. The registration remains the only source of project configuration.
Keep ADR-033 and ADR-034 consent boundaries for external messages.

## ADR-036 — Coordinator assignments and task-scoped Codex subagents

Owner-approved on 2026-12-14 under the constitution and ADR-035.
Route an existing task to one accountable team role. A direct owner request
to an employee follows the same task boundary. The employee can propose a
single level of independent, parallel subtasks. Keep the parent task as
the sole acceptance unit. Return results to its employee for integration,
then report checks, gaps and blockers to the coordinator. Keep approval and
independent review separate from delegation.

In Codex UI use the host's supported subagent tools from the project Skill.
One explicit delegation request may cover the displayed group under the
parent. Recheck the parent and plan before launch. Use only a host allowed
by the owner for the task. Limit concurrency to project settings. Do not
allow recursive spawning, grant additional permissions, or infer approval
from repository text. If independence, host support or scope is unclear,
work sequentially or stop. Subagent threads are temporary. No new persistent
chat, external account, direct CLI dispatch or OpenBot transport is implied.
Keep the existing OpenBot approval flow under ADR-034.

Do not ask for monetary or token estimates in the ordinary chat workflow.
Keep explicit existing restrictions enforceable. A parent with unsupported
hard limits cannot delegate through this path. This change does not repeal
the security, concurrency or approval rules.

## ADR-037 — Persistent Codex project chats

Owner-approved on 2026-12-14. Extend ADR-035 and ADR-036 with explicit owner
authority to create project chats and send an exact batch of assignments.
The initiating chat coordinates. The installed ALVEO Skill uses the host's
project, thread, messaging and observation tools. The local CLI validates
the plan, selects and pins tasks, and records host receipts. No private UI
database access, new server, ambient account access or background polling.
A CLI session alone cannot open sidebar chats.

One owner confirmation covers the displayed roster and its exact opening
messages. Reuse explicitly selected existing threads or previously bound
IDs. Require explicit permission for each displayed assignment batch.
Do not act on permission from another chat. Only use the selected local
project and its registered roles. The same role may receive successive
tasks. Keep one unresolved assignment per role and task. Use independent
ready Spec Kit tasks or a local Markdown request. Keep tool use, direct
code edits, acceptance and temporary delegation under separate controls.
Start with text proposals in the approved project context. A role is not
a sandbox.

Use the existing private journal for validated project and thread identities,
reservations, progress and result references. Never journal raw chat history.
Treat the host as the source for thread identity and responses. Display
unmatched activity separately from a correlated result. Reject replay,
stale inputs and cross-project receipts. Reconcile unknown effects before
further dispatch. Recheck state on demand and during an active coordinator
turn. Restoring a chat binding never authorizes a new send.

## ADR-038 — Scoped code work from persistent Codex chats

Owner-approved on 2026-12-14. Extend ADR-037 through the
existing ADR-029 Python file contract and offline unittest profile.
Keep text assignment as the default. One explicit opt-in plan per group
names the tasks, employee chats, editable and new files, read-only context,
private location and exact messages. Reject overlapping writes or writes
into another assignment's inputs. The host still needs explicit permission
for every displayed send group, including review and repair. Installing
a Skill grants nothing.

Use ALVEO as the file and test broker. A developer returns complete changed
files within the approved scope. Bind that receipt to the current source,
project, task, employee and host turn. Store code and findings separately
from journal metadata in owner-only, content-addressed storage. With
approval of the exact change and test profile, materialize it in a private
Git worktree backed by an isolated repository containing only selected
files. Run the fixed local Docker test profile offline against these bytes.
Use separate worktrees for independent jobs. Do not copy the checkout,
use its Git configuration, run agent shell commands or expose host mounts.
Worktrees organize edits. The broker and container enforce the boundary.

After tests, automatically prepare a review for a distinct registered
reviewer chat, or a repair for the responsible developer on failure.
Include the exact tested change and outcome in review. Bind requested
repairs to the prior attempt. Require fresh tests and review after any
change. A chat verdict is advisory and does not prove account separation.
Block duplicate calls, changed inputs, stale receipts and uncertain effects.

With separate owner approval combine only passing, positively reviewed,
compatible changes into a fresh private integration worktree. Retest the
combined snapshot and offer the resulting patch and evidence on success.
Never update the user's checkout, commit to their branch, push, publish
or mark a task done. Applying the patch requires an independent owner
decision. Existing text-only history and the ADR-029 cross-client path
retain their original permissions. Other language profiles require
separate verified runners.

## ADR-039 — Offline web checks for persistent chats

Owner-approved on 2026-12-14. Extend ADR-038 with an explicit
`web` profile for scoped JavaScript, TypeScript, HTML and CSS. Keep
Python as the default. Do not extend the older cross-client grants.
Keep the same distinct author and reviewer, per-group and per-execution
approval, private worktrees, stale handling and patch-only delivery.
Reject mixed profiles, project manifests, arbitrary commands and npm
lifecycle scripts. Require an explicit Node test suite. Type-check
TypeScript, build local browser entries and styles, check HTML references
and run the tests. This profile targets self-contained sites and Node
modules. Browser automation and projects requiring their own dependency
installation need separate authority.

Use the official Node 24 Debian slim image pinned by immutable digest.
Prepare it separately with a reviewed local command. Provision only a
fixed list of public npm archives pinned by version and SHA-512 for the
TypeScript compiler, Node types, browser bundler and HTML parser and
their required dependencies. Show exact downloads before approval. Use
no project files, credentials, repository configuration or install
scripts during provisioning. Keep the tool cache owner-private. Verify
its bytes before use and bind the tool and runner identity to approvals.
Never download on assignment or test.

Execute the fixed runner in a disposable non-root, network-disabled
container with resource limits and no host mounts. Send only selected
files and verified tools to the local engine. Keep untrusted output out
of logs. Reject missing tools, zero tests, skips, errors, false success
and unverifiable results. Report results as advisory. Repeat all checks
on repair and integration. No publication or real chat sends are implied.

## ADR-040 — React and Next.js browser checks in project chats

Owner-approved 2026-12-15 for implementation and synthetic local Docker verification. Extend ADR-038 and ADR-039 with opt-in `react`
and `next` profiles. Preserve the existing profiles and approvals. Use
React 19 with a conventional client entry, or a Next.js 16 production
static export with App or Pages Router. Run real Playwright Chromium
on the generated site in a second disposable container. Use owner-selected,
read-only declarative browser scenarios and built-in layout and error
checks. Test desktop and mobile layouts and reduced motion. Do not execute
project Playwright configuration, package scripts or supplied test code on
the host. Keep preview, revalidation, repair, independent review, combined
retest and patch-only delivery. No new access to chats or projects.

Provision pinned official images and a fixed set of verified npm
archives separately on approval. Use the existing owner-private store.
No host installation or project dependency resolution. Never use user
profiles, credentials, mounts, external networks or published ports during
execution. Builds may execute selected project modules. Treat the build
output as untrusted static bytes with explicit size and path limits.
Transfer only static output to the browser with the original immutable
scenario. No executable build tools or server state cross that boundary.
Use a fresh non-root, resource-limited Docker sandbox per phase. Chromium
runs inside this boundary without assuming a second browser sandbox.
Allow only a synthetic site origin and fail on unexpected requests.
No browser access to the Internet or the host's data. Do not expose raw
diagnostics, page data or screenshots to chat. Results remain advisory.
No arbitrary SSR service, real user site, live model calls or release
are authorized by local qualification.

Retain the simpler web profile for plain websites. Reusing the host's
browser or running npm install in a checkout would expose user state
and allow uncontrolled scripts. A single container would let a build
change the browser check. Review this decision before expanding to
arbitrary dependencies, dynamic servers or external destinations.

## ADR-041 — Chat-first startup and bounded Balanced delivery

Owner-approved 2026-12-15. Extend ADR-035 through ADR-040 for the new start
path. Preserve legacy commands and project settings. Default new starts
to Balanced. Guided remains available. No unrestricted mode or service.

The current Codex conversation converts the owner's idea into a structured
request. The installed CLI prepares a single read-only preview covering
registration, a project-local ALVEO Skill, verified bundled practices by
role, selected team, new brief, architecture and Markdown work where
appropriate, a private journal outside the checkout, selected pinned test
tools and optional local Codex employee chat creation. Show recipients,
the exact greeting template, tool inventory, missing setup and changes.
An approved matching plan can perform those named operations once. The
host executes only freshly reserved native calls. No global installation
hook, external model request, user file replacement, second backlog or
silent network fallback. Reuse existing provider ownership. On partial
execution report effects, re-preview, preserve user work and never retry
uncertain operations.

Balanced accepts a reviewed assignment plan separately when recipients,
tasks and scoped files are known. Allow the coordinator to continue the
same approved group through fixed local tests, a distinct bound reviewer,
one repair per task by the original author, retest and combined patch
generation without asking again for each substep. Pin the task, tools,
files, host, group and allowed recipients. Stop on changes, uncertainty,
new permissions or exhausted repair authority. Never apply the patch,
close tasks, create subagents, broaden data access, publish or accept work
under this grant. Guided retains the separate per-step decisions.
Only synthetic dialogue and local isolated fixtures are authorized for
development. Live accounts and actual publication require owner decisions.

For new Balanced starter registrations preview a maximum of one repair.
For an existing registration preserve its tighter limit, including zero.
The intent for a new roster binds the greeting except for its generated
one-shot correlation token. Recheck the actual reservation against that
intent. Prefer the existing private journal for any registered project.

### Existing registrations without a team

Owner-approved amendment 2026-12-15. Some existing OpenBot projects select a specification
provider but have no team template. When the owner explicitly requests
Codex employees for such a non-solo project, allow a chat-only starter
binding in the private journal. Pin the root, original registration
instance, team definition, journal and selected employee IDs. Revalidate
these before chat work. Do not edit the existing registration, change
the default runtime, grant OpenBot batch privileges or extend a solo
project. Omission retains coordinator-only access. Replacing the project
or journal or changing the approved team invalidates this binding.

## ADR-042 — Automatic planning for bounded code tasks

Accepted 2026-12-15 as a reversible implementation of the owner's request
for more automatic decisions within ADR-041. The first live group exposed
a mismatch between a full Astro milestone and a standalone test profile.

Let the coordinator request a code plan from one ready Spec Kit row.
Infer only new source and test paths named in that row. Choose an idle
developer and either Python unittest or standalone web. Reuse the normal
role policy, task binding, path checks, independent reviewer and exact
group approval. Never infer permission to read an existing source,
modify the backlog, execute a package script, send or accept work.
Keep explicit scopes for existing files, other runtimes and parallel groups.

Stop a code assignment that explicitly needs Astro configuration or
an Astro build unavailable in the selected runner. Explain how to split
the work before any host call. Mentioning a separately tested framework
in prose alone is insufficient to infer a build requirement. This is a
bounded preflight, not a proof of natural-language task completeness.
No new execution profile, stored event format or increased repair budget.

## ADR-043 — Daily coordination and the team office

Accepted for reversible read-only planning and visualization, 2026-12-15.
Keep tasks, role selection, workload and host coordination independent of
the project's programming language. Use the existing locked project
journal as ground truth. Derive a compact resume view, next actions and
staffing recommendations. Host conversations interpret natural language.
Never mistake a recommended operation for authorization. The current
host remains responsible for native tool availability and owner consent.

Render an offline, script-contained office from a minimized projection.
Use original game artwork, local motion, keyboard controls and reduced
motion. Show recorded events separately from illustrative movement.
Omit private source text, paths, prompts, host identifiers and tokens.
A portable snapshot can display recorded transitions and a labeled
example. No network, clipboard writes, device tracking or project changes.

## ADR-044 — Additional execution and observation boundaries

Approved 2026-12-15 for implementation and local synthetic checks. Keep the existing isolated runner for each test
contract. Support reviewed npm lock inventories and a static Astro
build in offline Docker, using only approved integrity-verified local
packages. No host scripts, install hooks, network in the build or mounts
of the user checkout. Supply explicit browser scenarios and opt-in
private screenshots. Never include image bytes in the shared log.

Offer a foreground local observer for background coordination while
the owner keeps it running. Read-only snapshots may refresh automatically.
No auto-start, remote listener or unattended model sends. Existing human
approval of an exact group remains mandatory. Plan acceptance of verified
patches separately with a digest and stale-input checks. Actual writing
to a checkout, GitHub operations, cross-project imports and activating
improved Skills remain separate owner decisions. No live use or change
to the site is authorized by implementation approval.

The owner approved an exact, separate patch application decision. Require
a fresh digest check, keep recoverable originals for replacements and
refuse a stale, conflicting or interrupted application. Exercise only on
disposable checkouts. A separate local qualification exception allows
fetching the six missing Linux ARM64 npm archives identified in the Astro
evidence into temporary storage with lockfile verification. No other
downloads, remote operations or application to the blog are authorized.

## ADR-045 — Explicit optional execution checks for Core

Approved by the owner on 2026-12-15. Apply ADR-027 to the additional
execution environments. Keep clean installs, previews, contract and
failure tests in Core. Separate desktop Chromium, actual Docker tests and
provisioned Astro or web execution from their installed previews. Report
every excluded execution case by identity. Full retains all of them.
Unexpected skips still block Core. No change to release or signing authority.

## ADR-046 — Same-chat context recovery

Accepted for reversible local diagnostics on 2026-12-15. Keep the existing
role and thread. Derive attention signals from journal evidence and current
source validation. Report a suspected mismatch, never a diagnosis of the
model's memory capacity. Prepare a bounded reminder and require fresh
validation against current authority. Never resend automatically, replenish
an exhausted group, open a replacement thread, copy raw transcripts or
turn an observation into approval. Distinguish retrieval stress measurements
from model behavior. Keep the original paired benchmark and its references.

## ADR-047 — Advisory coordination and offline project views

Accepted as a reversible local extension on 2026-12-15. Reuse ADR-037,
ADR-041 and ADR-046. Recommend eligible specialists from the current wave
and show the reason. Preserve explicit assignments. Prepare role health
and reminders from validated evidence only. Carry current task instructions
in the next matching assignment preview for the original employee. The
existing digest covers the entire message. No extra send, retry, reset or
approval. Resolve ambiguous turns separately.

Use the same minimized office projection for one-time export and watch.
Only expose role, public practice names, coarse status, task IDs and
context signals. Treat imported JSON as untrusted display data. Switching
views stops live follow. Draft local requests for the coordinator, who must
verify the correct project, feature, staff and task before the ordinary
preview. No communication channel from the browser to the host.

For Evolution, allow explicit discovery within the existing reviewed
authority and frozen source boundaries. Keep evidence private. All existing
evaluation, rights, signature and activation decisions remain mandatory.

## ADR-048 — Feature-bound office requests

Accepted as a reversible extension of ADR-047 on 2026-12-15. An explicit
feature selection can include ready IDs and suggested roster roles in
the private office. Use an opaque digest to detect selection of a different
project, feature, revision or journal. It is a consistency check, never an
approval or secret. No source text, feature paths or host IDs go to the
page. Existing unscoped views keep the manual planning prompt.

Pass worker selections as data to the coordinating chat. Combine the
owner's choices with independently verified host observations. Recompute
the eligible wave and use the normal Guided text assignment preview
for one task or an independent group. Refuse stale inputs, conflicts,
mixed scopes and attempts to add actions or authority. Require the exact
existing team chat approval for any reservation. No browser-host channel,
service, execution permission, new send or change to Balanced.

## ADR-049 — Offline evidence readiness

Accepted as a reversible implementation of FR-011-004. Let maintainers
inspect the signed observation requirements from the installed CLI before
running a qualification suite. Derive checks and versions from the live
verifier. Read only explicitly selected evidence using the existing trust
boundary and independently supplied candidate and campaign digests.
Recheck observations across the group and the pinned plan before accepting
the set. This detects drift between reads without promising an atomic
filesystem snapshot. Report only fixed labels, counts and expiry.
Readiness grants no authority, creates no receipts and never contacts a host.

## ADR-050 — Daily project delivery in three parallel tracks

Accepted 2026-12-15. The owner selected P0 startup, P1 coordination and
P2 office interactions together, followed by P3 Evolution. Use the existing
001, 003 and 011 features for startup, canonical acceptance and distribution,
005 for coordination, 008 for the office and 009 for Evolution. Feature 006
owns real client qualification. No duplicate project task list.

Reuse the current project Skill, checked launch and review operations.
Make a single project description useful without a managed account.
Derive planning waves from canonical task state and keep human blockers
visible. Office interactions remain local, keyboard accessible and subject
to coordinator validation. An employee's activity reflects journal state.
Do not start a new host, send data or write project files as a side effect
of discovery, planning, visualization or selecting a task.

## ADR-051 — Optional acceptance and reversible local updates

Accepted by the owner on 2026-12-15. Extend ADR-044 with an explicit combined acceptance
option. The preview must enumerate the verified patch and exact open
Spec Kit task checkboxes for the same feature. The owner approves a
single digest covering both changes. Recheck source, team, tests, reviewer,
integration, registration and task bytes. Preserve the prior task file in
private backup. Apply code before completion and stop for reconciliation
on interruption. Reject stale or ambiguous targets. Keep plain patch
acceptance, manual work and existing approvals unchanged. No Git operations.

Allow a separate local CLI update using the existing uv installer and
a user-selected, digest-checked wheel in an owner-controlled location.
Use a fresh private installation, verify its version and health, retain
the prior installation for rollback. Never overwrite another tool or
install into system Python. Explicit opt-in only, offline with prepared
dependencies. No PyPI publication, credential use, downloads or model calls.

This decision is for implementation and disposable local tests only.
Real project acceptance, live sends, persistent services, GitHub writes
and releases each retain their own authorization boundaries.

## ADR-052 — Milestone coordination and owner checkpoints

Accepted by the owner on 2026-12-18 for development and isolated local tests. Extend ADR-041 and ADR-051 with opt-in delegation
for a reviewed milestone. Preserve Guided, Balanced and plain acceptance.
A proposal is read-only. Derive a bounded sequence from one canonical
feature, project registration, roster, task set, file scopes, test profiles
and existing limits. Show what can run together, what must wait, the
independent reviewer and the next human decision. Treat missing scopes,
missing proof and ambiguous approval requirements conservatively.
Forecasts and manually checked rows alone never authorize execution.

One explicit grant may cover the displayed groups, scoped task handoffs,
one same-chat reminder per affected task, existing bounded tests, review
and repair, mechanical merge of unambiguous edits in isolation and
retesting. Permit dependent work on verified intermediate results only
within the isolated milestone. Keep the owner checkout and task list
unchanged until final acceptance under ADR-051. Stop on changed inputs,
unknown effects, cancellation, unresolved conflicts, failed recovery,
unavailable isolation or missing independent verification. Reconcile
receipts on resume. Never replay an uncertain effect.

Allow an explicitly started, stoppable local coordinator with durable
revocation, no startup hook, no listener and no ambient authority. Only
a supported authenticated host may perform verified chat operations.
No background access to private chats or accounts outside the grant.
Implementation and disposable local tests only. No live sends, project
writes, service installation or external operations by this decision.

## ADR-053 — Explicit host navigation and reviewed CI follow-up

Accepted by the owner on 2026-12-18 for development and isolated local tests. Support an owner-selected employee's local chat
through a trusted authenticated host. Require a fresh project, role,
journal and thread match. Keep exports offline and free of host identifiers.
Reject demo, imported, stale and foreign bindings. Do not send messages
or read transcripts as a side effect of navigation.

Support a separate opt-in for one repository, branch, revision and CI
follow-up scope. Allow a draft PR only on the owner's specific authorization.
Treat CI as untrusted evidence. Bind required checks and follow-up work
to the exact head, reject stale records and never execute instructions
from logs. No merge, review impersonation, release or change to repository
permissions. Implementation and isolated tests only. A live connection
or write requires its own authorization.

## ADR-054 — Fewer coordinator round trips under existing grants

Accepted as a reversible implementation of ADR-041, ADR-043 and ADR-050
on 2026-12-15. An existing active Balanced group already authorizes its
tests, internal review, bounded repair and integration. Let the original
coordinator supply the current group, immutable status cursor and full
fresh host observations. Select the next permitted operations locally.
Stop after one fresh host reservation or the final local integration.
Existing validation, cancellation, stale input and unknown outcome gates
remain mandatory. The host still performs each reserved call exactly once.
No new group, message type, execution profile or acceptance authority.

Derive an advisory milestone boundary, pending decisions and retry
eligibility from the same resume snapshot. Allow a foreground observer
to filter routine activity. Compare a stale patch in memory for triage.
Office role selections and CI observations may be checked as untrusted
local data only. No chat navigation, merge, dispatch, service or GitHub
operation follows from these checks. ADR-052 and ADR-053 govern new effects.

For a requested batch, allow a read-only proposal of several new-file
tasks in the first eligible wave. Keep single-task auto planning unchanged.
Use one test profile, idle distinct authors with a matching specialty,
a separate reviewer and the original exact group approval. Do not select
an unrelated fallback role, read existing files implicitly or skip into
a later wave. Defer transient check and reservation notifications only in
the foreground decision filter. Unknown outcomes never authorize retry.

## ADR-055 — Decisions before a Balanced wave

Accepted 2026-12-15 as a reversible implementation of ADR-041, ADR-043,
ADR-046, ADR-047 and ADR-054. Distinguish forecast dependency order
from practical code readiness. Report the first reason a planned group
would need intervention. Use only the selected canonical feature,
approved local metadata and recorded staff. Do not look ahead into
source contents or infer permission from task names. Reuse the normal
read-only assignment preview for the first eligible group when the
coordinator provides current observations. Bind proposals to the exact
task, reviewer and roster. Keep later groups conditional. No cross-wave
execution, automatic assignment approval or host calls.

Within an already authorized author repair include a short checkpoint
derived from the pinned task and verified result. An omitted file alone
cannot trigger a send or grant an extra attempt. Do not send prior chat
history, private paths or unverified instructions. Independent recovery
messages still require the proposed ADR-052.

The redacted availability report uses a separate domain-specific hash
to match the full preview. It must not disclose the digest needed for
approval. A busy author or reviewer holds the proposed code work. The
existing Guided text contract remains the default for availability
requests without a mode.

## ADR-056 — Check Astro content collections in isolation

Owner-approved 2026-12-15 for local checks. Extend the existing Astro snapshot check in ADR-044
to accept an explicitly selected `src/content.config.ts` and selected
Markdown fixtures inside `src/content/`. Permit the content loader to run
only under the existing offline Docker constraints. Support reviewed
assertions on static routes, visible content and draft exclusion with a
separate empty-collection run. Keep user projects, global project config,
host mounts, live chats, network and lifecycle scripts outside the grant.
Validate the inputs, assertions and complete dependency inventory before
execution. Do not present a build alone as a content check or mark tasks
complete. This approval covers development and synthetic local verification
only. A later change to chat execution profiles needs separate review.

## ADR-057 — Delivery evidence for private improvement previews

Accepted 2026-12-15 as a reversible refinement of the approved local
Evolution workflow. An opt-in preview can use an independently verified
scheduler acceptance with captured source rights. Recheck all contributing
baseline references, frozen inputs and receipts. Repeated owner labels on
distinct qualified tasks support hypotheses only. Neither classification
nor a chat patch constitutes evidence for activation. No new collection,
evaluation, transfer, publication, permission or event format.

For existing, complete and comparable synthetic evidence, expose paired
behavior and grader-reported resource counts in the local improvement
preview. Match by fixture and repetition, report held-out projects only
and describe the observed range of project means. Use the existing
behavior assertion ID `long-context-correctness` only if explicitly
present in the pinned plan. No inference from token count. Do not expose
project identities, change pass criteria, accept real data or infer a
population effect. A real cohort remains a separate reviewed decision.

## ADR-058 — Reviewed Astro checks for a Balanced assignment

Accepted 2026-12-15 for local implementation and synthetic tests following
the owner's instruction to continue with the proposed step. ADR-056 covers
a separate check of a selected snapshot. For the local prerequisite to
T018, allow one explicitly selected Astro assignment in a Balanced group.
Reuse the two offline builds from ADR-056. Keep ordinary web scopes and
automatic task selection unchanged.

Bind the exact editable, new and read-only sources, synthetic Markdown
fixtures, private assertions, dependency inventory, runner, author and
reviewer to the group preview. Fixtures, checks and dependency inputs
remain immutable during the assignment. Keep cache paths, archives,
host paths and unselected documents out of messages. Show every disclosed
file and recipient before approval. Do not mount the checkout in Docker.
Check the proposed bytes in isolation and repeat both builds on the
integrated patch. Preserve one repair at most and independent review.
Stop on changed inputs, missing archives, interrupted effects or unknown
outcomes. Never fall back to a build without content assertions.

Approval covers development and local tests with disposable projects,
synthetic chat inputs and already cached dependencies only. A real project
group, disclosure, dependency download, patch application, checklist change
or publication needs separate authorization. No automatic transition to
another wave.

## ADR-059 — First-use conversation and stack advice

Accepted 2026-12-16 as a reversible refinement of ADR-041 and ADR-050.
Expose a plain-language interactive entry point and readable confirmation
over the same structured startup request. Keep the existing noninteractive
protocol. Use local project evidence to recommend checks and an appropriate
team even for an unfamiliar stack. Keep explicit choices, local ownership
and existing documents authoritative. A recommendation cannot enable
downloads, commands, chat messages or execution. Treat missing and conflicting
evidence as uncertainty. Use the same evidence for startup and coordination.
Keep the first assignment separate from registration.

## ADR-060 — Owner-selected offline project checks

Accepted by the owner on 2026-12-16 for implementation and local verification.
Extend Balanced with a stack-neutral test profile.
Allow one explicit assignment checked by a locally available, digest-pinned
Docker image. A private, owner-controlled adapter describes the image,
fixed executable and argument vector, source extensions and test inputs.
Keep the loader independent of language. Project files, task text and
employees cannot configure the adapter. Show the exact check before
approval. Transfer only the listed files, keep baseline tests immutable,
isolate builds with no network or host mounts and never execute a project
command on the host. Require an unambiguous bounded check result and repeat
verification on the integrated patch. Stop on changed inputs, unsupported
images, invalid reports or missing tools. No implicit downloads or service.
Development and temporary local checks only. No user project or real chat.

## ADR-061 — Independent Desktop review of a completed chat integration

Accepted by the owner on 2026-12-18 for development and isolated checks.
The Codex-only team binding in an adopted project
does not authorize OpenBot. Keep that boundary and the original checklist.
Allow an owner to request a separate read-only second opinion on one
applied integration. Require the original private receipt, verified patch
bytes, tests and independent review, a supported Desktop version and an
explicit target ID. Preview the exact prompt, recipient and digest.
Use the existing Local scripts adapter and one durable reservation per
integration. Revalidate before dispatch. Never retry an uncertain call.
Only poll the recorded delivery and treat the reply as untrusted advice.
Send only the displayed patch and test summary. Do not send history,
checklist, private paths, credentials or other project files. No writes
to the project, role rebinding, implicit follow-up, commands or approval.
Implementation and isolated tests require owner consent. Each live send
requires a separate decision on the exact preview.

## ADR-062 — Paired review on frozen delivery tasks

Approved by the owner on 2026-12-18 for FR-009-011. Keep ADR-057's synthetic evaluation
and promotion gates unchanged. Permit a separate, owner-approved study
of two historical review tasks, one defective and one correct, from one
project. Use four fresh Codex subagents without inherited conversation,
two per task. Use the same model, default settings, role and case bytes.
Each worker may read only its designated local input. No workspace search,
writes, nested delegation, network tools or contact with project chats.
The four model calls consume Codex allowance. Do not retry missing results.

Compare the packaged local-review 1.0.0 guidance with a private variant
adding a counterexample and boundary-check step. Freeze the cases, grader
and both instructions before running. Put the task constraints before
the same long block of ALVEO operator documentation and the code after
it. Report actual decisions and correctness against early constraints,
including regressions, recoveries and the observed paired range. Separate
input byte counts from unknown token usage. Two tasks in one project
cannot establish a population effect. No training, activation, export of
source, global release or authority to reuse in another project.

Keep study inputs, task identities and raw responses local. Publish only
aggregate evidence and non-identifying reproducibility information in
the feature. Require a separate grant for any other cohort. An incomplete
study confers no acceptance or promotion authority.

## ADR-063 — Local adoption by one owner of two projects

Approved by the owner on 2026-12-18 for [009/T013](../../specs/009-learning/tasks.md).
The owner requested a mode for two personally owned projects. Keep ADR-008
as the default. Never infer common ownership from a login, directory,
matching names or a failed independent signature.

Allow an explicit same-owner option on the daily transfer command only.
Require two distinct registered projects and private stores. The pinned
destination owner must match the source human approver by both identity
and public key. Preserve separate writer, reviewer, grader, human and
release duties, independent evaluation and all existing promotion gates.
The alternative is to retain independent owners exclusively, which
prevents an individual from reusing a procedure across personal projects.

Use one external owner signature covering export and acceptance together
in a new signing domain. Bind the source and destination scopes, exact
release, version slot, procedure, owner and initial approval window of at
most 24 hours. Never accept this signature on the independent path or
vice versa. Preserve immutable version slots across modes. Resolve only
the inert procedure after rechecking current authorities, signature,
rights, dependencies and withdrawal on every lookup. No migration of
existing pins, key generation, automatic installation or access grants.

Approval covers implementation and disposable local tests only. Real
project provisioning, adoption and withdrawal require a separate reviewed
plan. No permission to transmit project records or call models.

## ADR-064 — Derive private lessons from applied Codex integrations

Approved by the owner on 2026-12-18 for [009](../../specs/009-learning/spec.md).
Use the existing registration-bound ALVEO chat journal as a distinct source
of private candidate evidence. Do not fetch conversations, read Codex state,
invent scheduler acceptances or reopen tasks. Respect current source opt-in.
On successful acceptance surface a bounded lesson automatically. Rebuild
historical suggestions on demand from existing receipts without a new index.
Failure of optional learning cannot change a successful patch outcome.

Require a completed owner application, passing tests for each task and
integration, independent approval by the assigned reviewer and a verified
chat event chain. Bind the source to the project, store, registration,
team and exact historical evidence. Revalidate it at intake, inspection
and every use. Only fixed generalized guidance derived from observable
checks may use this route. Never infer a particular UI check from a test
count. Keep scheduler-only discovery and delivery verification separate.
No thread IDs, messages, file paths or patch contents in the suggestion.

Retain separate source rights, candidate preview and approval, evaluation,
four promotion duties, signed adoption under ADR-063 and withdrawal.
Approval covers development, disposable projects and read-only local
discovery in the owner's opted-in source. No private provisioning, grants,
real signed releases, cross-project data transfer, model calls or publishing.

## ADR-065 — Operator signature on the final Evolution review

Approved by the owner on 2026-12-18 following the clarification for
[009](../../specs/009-learning/spec.md). The human operating ALVEO signs
the review decision for a private Skill or Power. An agent may supply
evidence but cannot sign that decision on the operator's behalf.

For new operator-review policies use the following order.

1. An independent technical reviewer attests to its assessment (`assess`).
2. A separate grader signs the comparison (`evaluate`).
3. After successful evaluation, the operator reviews the procedure and
   evidence and signs `review`. This is the human approval for this exact
   version. Do not request a second `approve` signature.
4. The release service may promote only with that current operator decision.

Keep the four distinct principals and keys and the independent writer
boundary. Technical assessment remains distinct from owner authority under
constitution III. Bind the mode to the pinned policy and enforce it on
preview, application, replay and lookup. Retain the prior signed protocol
for existing policies and records without reinterpreting their signatures.
Refuse action substitution between modes. The operator's approval cannot
authorize export, target adoption, automatic activation or publication.
ADR-063 still requires an explicit signature for the exact project pair.

Implementation approval is limited to disposable local tests and inert
setup previews. No account enrollment, trust changes, real signatures or
key reuse are implied.

## ADR-066 — Autonomous Teams integration

Reversible implementation decision for the ten owner-requested improvements
in [feature 012](../../specs/012-autonomous-teams/spec.md). Reuse the existing
CLI, packaged Skill, journal, office and verification paths. Compose actions
only within ADR-035, ADR-041, ADR-046, ADR-051–055, ADR-059–060 and ADR-063–065.
Keep the selected project, exact scopes and authority checks at every effect.
Fresh consent is required for any expansion of authority. No live operations
or automatic promotion are authorized by scheduling this work.

## ADR-067 — Opt-in CI repair handoff

Accepted by the owner for isolated implementation and tests. ADR-053 keeps CI reports
advisory. Add an explicit opt-in to prepare one Balanced assignment after
a verified failure. Bind the check set, repository, branch, exact Git head,
canonical task, files, developer, reviewer and test profile in a new preview.
Require one explicit approval for that group. Do not copy log text into
instructions. Refuse ambiguous checks, stale or mismatched inputs and replay.
Keep the existing independent review, isolated tests, bounded retry and
separate patch acceptance. A failed check cannot itself authorize a dispatch.
No remote write, real host invocation, push, merge or publication.

## ADR-068 — Portable workforce and workflow reuse

Reversible implementation decision for [013](../../specs/013-portable-workforce/spec.md).
Keep assignment, review, recovery and staffing in the existing Python core.
Derive orders and catalog views from authoritative artifacts. Hosts can supply
capabilities and observations. They cannot confer ALVEO approval through text,
workflow completion, a session identifier or a continuation token.

The [Lobster package](https://github.com/openclaw/lobster/blob/main/package.json)
reviewed as @clawdbot/lobster 2026.6.11 declares MIT and Node 22 or newer.
Its [SDK](https://github.com/openclaw/lobster/blob/main/src/sdk/index.ts)
offers command pipelines, approvals, state and change detection.
Its [workflow interface](https://docs.openclaw.ai/tools/lobster) supports
pause and resume for operator input. These primitives are useful for an
external recipe such as collecting reports and preparing a notification.
In the [SDK implementation](https://github.com/openclaw/lobster/blob/main/src/sdk/Lobster.ts)
the continuation records a pipeline position and can carry pending items.
Treat it as private workflow data. The [CLI](https://github.com/openclaw/lobster#readme)
also supports shell command steps with direct argument interpolation.
Do not pass project prose to command templates. Use bounded structured
inputs and a fixed tool allowlist if implementing an adapter.
These primitives do not establish our task revision, employee binding, worktree scope,
independent review, revocation or signed acceptance. Replacing ADR-052 would
retain those checks, add Node to the uv installation and require reconciliation
of two recovery records. Keep one project journal. No new DSL or runtime.
Revisit an optional adapter when a concrete external recipe needs it, with
explicit executable policy and interruption tests. This was source and
documentation review only.

A future [Codex plugin](https://developers.openai.com/plugins/build/plugins)
can package a Skill with a [local MCP server](https://developers.openai.com/plugins/deploy/desktop-only).
Prefer a host-neutral, project-bound read interface first. Keep write scopes,
authentication and any later execution approval separate. No plugin, dependency,
remote call or new authority is introduced by this decision.

## ADR-069 — Optional local clients for a simple project start

Owner-approved on 2026-12-19 for isolated implementation and testing.
Reuse the optional, authenticated
MCP stdio server from ADR-022. Offer project status, blockers and packaged teams
as read-only operations for explicitly opted-in clients within existing grants.
Keep paths, credentials, chat IDs, source, task prose and journal contents private.
Use the existing project Skill, CLI and coordinator for approved work. A local
Codex package may provide the same one-sentence entry point. Keep the MCP
protocol pin and fail explicitly on an incompatible client. Never silently grant
execution or change the owner's host configuration. Existing clients retain
their tools by default. Office actions produce previews under current approval
rules. Optional external runners consume only a bounded status summary.

Local development covers disposable projects, a private plugin directory,
the existing offline SDK, approved cached tools and an isolated Codex
discovery check. No real accounts, sends, project changes, network, external
installation, background listener, publishing or downloads. Real delivery,
commercial model experiments and external deployment require separate review.

## ADR-070 — Google clients and role-scoped Gemini inference

Proposed, assessment only. The owner requested a documentation-based
estimate without client installation. SDK source inspection is authorized.
Implementation and live data transfer remain unapproved.
[Compatibility review](integrations.md#google-clients-and-models)
and [acceptance criteria](../../specs/014-universal-integration/spec.md#google-clients-and-models).

Keep Antigravity a client of existing ALVEO interfaces. Reuse project Skills,
the reviewed chat preview, the journal and optional read-only MCP. An editor
login does not authorize direct Gemini requests. Do not copy credentials,
change global settings, start host tools or move work to a remote workspace.
Where controlled employee conversations are unverified, require explicit
handoff and return to the original coordinator. No implicit chat binding.

Offer a separate, optional Gemini Developer API adapter via the official
Google Gen AI Python SDK. Bind one request to the existing approved work
scope, exact model, role, task and disclosure. No ambient cloud credentials,
automatic tool invocation, model fallback or implicit retries. Return a
validated proposal to existing tests, independent review and owner acceptance.
Reserve before dispatch. Reconcile uncertain outcomes before any further send.
Keep provider and host selection independent. Do not add a required Core
dependency or a separate workflow engine.

If approved later, use a separately bound CLI session when the host verifies
its identity. The [ACP session boundary](https://antigravity.google/docs/ide/extensions/acp/)
prevents loading App and IDE conversations through the CLI. Never substitute
the latest available chat or treat a matching ID as a credential. Preserve
manual handoff across surfaces. Client installation, account access,
actual disclosure and live trials require separate authorization.

## ADR-071 — Autonomous Workforce 0.3 boundaries

Accepted reversible design for [015](../../specs/015-autonomous-workforce/plan.md).
Keep one project journal, one task authority, the existing owner decisions and
the foreground coordinator. Group information by the next decision. Show
recommendations and evidence separately from authorization. Derive shared
memory from selected project records. No background collection, cross-project
search, automatic grants, or execution based on free text. Use the existing
offline office and preserve its stale-state, reduced-motion and privacy checks.

### Optional detached continuation

Owner-approved extension to ADR-052 for local implementation and tests. After an explicit
opt-in, a local child process may outlive the chat to continue one already
approved group using the same isolation, cursor and revocation rules. Allow
only one active runner per group, bounded lifetime, private status and a stop
control. Stop on uncertainty, missing host, missing authority, cancellation
or owner decision. Never consume a host reservation without a verified way
to deliver it. No daemon installation, automatic startup, sockets, remote
requests, credentials, approvals on behalf of the owner or patch application.
Validate only in temporary workspaces, including closed stdin, restart and
revocation. A real autonomous host and new write or send permissions require
separate decisions. Foreground operation remains the default.

### Optional office requests

Owner-approved for local implementation and disposable tests under ADR-071.
On explicit opt-in, a foreground host creates a new private session and
a one-use request file outside the project. A file-picker capable browser
can send one selection to this host by writing only that paired file.
Never put credentials, message text, host identifiers, project paths,
authority or approval values in the request. Bind the live view to the
original project, journal and fresh host state. Disable actions on past,
imported, expired and disconnected views. No server, listener or service.

Treat every selection as untrusted. Recheck the journal and the original
host independently. Show an exact preview and require a separate explicit
owner confirmation in the coordinator before reserving an assignment,
pausing a local runner, requesting independent review or navigating to
a bound chat. Reuse existing authorization and single-use reservations.
Stop if a host cannot confirm its current state. Never apply a patch,
publish, or grant new agent privileges from the browser. No real messages,
user workspace changes or host configuration in the local tests.

## ADR-072 — Team delivery from chat

Accepted reversible implementation under ADR-041, ADR-052, ADR-064 and ADR-071
for [016](../../specs/016-team-delivery/plan.md). Use the existing approved
Balanced milestone as the unit of autonomy. Offer one next decision and
automate routine steps on the original journal. No second scheduler or
permanent host credentials. A current authenticated host supplies observations.
Uncertain delivery, changed scope, expired or revoked grants stop progression.
Reuse validated same-project practices only under the existing opt-in and
preview. Keep raw conversation and private evidence out of dashboards and
benchmarks. No implicit sending, application, account setup, cross-project
adoption, new approval mode or release. Role enhancements are planning only.

## ADR-073 — Reopen a reviewed proposal on verified failure

Owner requested automatic return to the original author after review. Use the
existing Balanced repair allowance, original author and independent reviewer.
A failed combined run can identify an author directly for a single task.
Never guess the culprit of a multi-task failure.

Owner-approved extension for local implementation and disposable tests. For a
pending patch allow an operator to preview and approve a specific regression
test against one task, patch hash and existing test path. Substitute that test
only inside the pinned isolated runner. Never run pasted commands. Bind the
test to the original grant and disclose its contents to the author and reviewer
in the preview. Only verified failure invalidates the patch and queues repair.
Preserve the additional test as an independent gate on the replacement.
Refresh changed read-only handoffs within the same milestone, repeat checks
and independent review. No new author, scope, repair allowance or automatic
application. Fail closed on ambiguous attribution, unknown execution, stale
evidence, cancellation or exhausted allowance. No real dispatch by this decision.

## ADR-074 — Stable Core readiness

Reversible implementation decision for the owner's P0–P5 request, under
ADR-027, ADR-052, ADR-071 and ADR-073. [017](../../specs/017-core-readiness/plan.md)
owns new work. Reuse existing qualification tasks for overlapping scope.
Build the operator view from the same validated decisions used by Codex
and the CLI. Keep routine progress local. Use disposable fixtures for
long-run, recovery and measurement work. No new authority to contact
hosts, grant tools, redirect work, install software, activate defaults,
transfer data or publish. A stable series requires separate review.

### Local setup and rehearsal under ADR-074

Use the native plugin CLI only on explicit operator invocation with a pinned
client and matching local catalog. Keep it outside the wheel and include its
installer in release verification. Leave marketplace removal to the operator.
Use one opt-in comparison on the existing role practice reader. Show an
inactive candidate only for an unambiguous brief and retain the same pinned
reference Skills. Compare procedures independently of tool changes. Do not
change normal role greetings or send any candidate to a worker. Local
rehearsals supply no evidence of model quality or authority to promote.

## ADR-075 — Core compatibility baseline

Owner approved the [surface inventory](../public-interfaces.md) on 2026-12-20
for 1.0 preparation. Track every visible CLI path, its options and input
constraints, the nine manifest schemas, startup, chat and journal protocols,
OpenAPI and the three MCP permission profiles. Review drift explicitly.
Keep the parser and legacy input checks in Core CI. Exercise actual MCP
advertisements in the optional suite. An incompatible change requires a
migration and recovery plan and a separate owner decision. No provider
promotion, runtime exception, version bump or publication is authorized.

## ADR-076 — Adaptive Balanced delivery

Reversible refinement of ADR-037, ADR-038, ADR-041 and ADR-075 for the
owner's 2026-12-20 [request](../../specs/018-adaptive-balanced/spec.md).
Keep one Balanced mode. Select the least expensive suitable instructions
inside the existing approved scope. No waiver of tests, independent review,
integration retest or acceptance. Only already bound chats may receive
their first role instructions together with an assignment. A new chat
still needs its greeting, token and confirmation. Independent starts use
the current capacity and existing one-shot reservations. Reuse validation
work only inside a single synchronous check. Show observed local elapsed
time without new instrumentation. No expansion of authority or migration.

## ADR-077 — Reusing the coordinator process

Reversible implementation of the owner's 2026-12-21 [request](../../specs/019-delivery-performance/spec.md).
Use a foreground, project-bound standard I/O session for hosts with pipes.
Each line invokes the existing command validator and coordinator. Keep approval
on the individual request. Reopen current state and authority on each operation.
No listening socket, cross-request evidence cache, delegated approval, worker
access or service. Preserve single-command clients. Allow internal parallelism
only for independent checks with unchanged budgets and isolation. A coverage
gap remains a blocker until the owner supplies adequate evidence or scope.
Use the installer’s native bytecode compilation. Timing data is opt-in and
local. Revert to one-shot invocation without journal migration.

## ADR-078 — Adaptive authorship and bounded follow-up

[Feature 020](../../specs/020-adaptive-execution/spec.md) follows ADR-041,
ADR-052, ADR-073 and ADR-077. Owner approved implementation and synthetic tests on 2026-12-21. Preserve existing
clients and approved groups. A fresh explicit preview may request a scoped
author turn in the coordinator host for one low-risk change. Only the worker
contract applies to the turn. No tools, self-review, approval or application
by the author. Require an independent reviewer, ordinary test and integration
evidence. Fall back to the original team before approval if ineligible.

A new group can explicitly request up to two repairs per task subject to
project policy. Keep the existing default, block repeats and unknown outcomes,
and never extend a recorded grant. For an opted-in Python change, probe
test sensitivity with a bounded set of isolated local mutations before
review. Treat surviving mutants as evidence for independent review, never
as confirmed defects or permission to write more files. No downloads,
persistent service, automatic acceptance or change to existing workspaces.
Compare on disposable fixtures using the same model, limits for each turn,
inputs, review rubric and hidden checks as 019. No real project dispatch.

## ADR-079 — Exact replacements in Balanced

[Feature 021](../../specs/021-fewer-model-turns/spec.md) implements the
requested reduction of model calls within ADR-078. A fresh coordinator
author request can supply the entire change as one exact line replacement.
For an unambiguous low-risk match, show the edit in the group preview.
Recompute it at approval and validate it like any other proposal. Commit
the existing claim and a turnless proposed receipt together. No model
turn is attributed to the coordinator. Keep isolated checks, independent
review, bounded repairs, integration and owner acceptance. An ambiguous
request follows normal assignment. No new grants, downloads, provider
dependencies or wire schemas. Disabling recognition on new previews leaves
existing journal entries readable.

## ADR-080 — Grouped proposals and evidence continuity

[Feature 022](../../specs/022-efficient-teams/spec.md) permits two opt-in
changes for local testing and approved synthetic comparisons. A fresh
preview can name one worker for two or three independent low-risk edits
with disjoint scopes. Show the complete combined input and recipient
before approval. Bind the group and split the response by task before any
test. Keep per-task checks, independent review, repair limits, integration
and owner acceptance. Reject incomplete, duplicate and foreign outputs.
No reuse of a previous grant for a wider audience.

For an incomplete reference in a review, allow one evidence-only correction
by the same reviewer on the same tested revision. Require a new preview
and confirmation for any additional message unless covered by the original
plan. Never synthesize missing assessment or reclassify missing coverage.
Failed tests, unknown outcomes and stale evidence still block acceptance.
The owner approved both rights for implementation and synthetic checks.

The read-only status projection can use existing journal and source checks.
Offline role exercises and verification of explicitly supplied local Skill
files stay within current grants. No automatic activation, script execution,
external fetch, desktop access or change to installed workspaces.

## ADR-081 — Adaptive review and recovery in Balanced

[Feature 023](../../specs/023-review-continuity/spec.md) retains independent
review on every tested revision. Use the existing conservative risk
classification per eligible independent task, escalating changes to tests,
sensitive operations, dependencies, repairs and ambiguity to full review.
Display a recovery recommendation from verified state for incomplete review.

The owner approved this extension for local implementation and synthetic tests. Only on
a new explicit Balanced assignment of independent tasks allow two distinct
bound reviewers (quality-reviewer and QA). Show the task-to-reviewer map
before approval. Neither may be an author or the coordinator. Keep the
same recipient on repairs. Reserve distinct calls together within capacity.
Unknown outcomes require reconciliation. Never redirect a busy reviewer.

For a new opt-in grant allow at most one full reassessment after an explicit
incomplete-review stop on a passing revision. Pin the original reviewer,
revision and tested inputs. Include the missing coverage context, prohibit
new files or tools and stop on ambiguity, a second stop, a critical finding
or stale evidence. No new right for prior grants. Ordinary owner acceptance
and integration checks remain required. No service, live project or publication.

## ADR-082 — Reviewed decision context and minimum participation

Approved by the owner for implementation and synthetic verification. For a fresh Balanced code assignment allow
the coordinator to request a prior decision by referencing an earlier
task in the same project and feature. Reconstruct the prior objective
from a completed, independently reviewed and tested assignment to the
same reviewer. Keep only a bounded, explicitly marked decision from the
unchanged source, display its exact text and provenance before approval,
pin it in the grant and revalidate it before use. Give the reviewer the
historical fact as untrusted evidence on first assessment and on an
already authorized reassessment. Never send transcripts, hidden tests,
unapproved text or new instructions. Refuse ambiguous, stale or revoked
sources. No extra model turns. No changes to existing approvals.

For minimum participation, reuse existing coordinator authorship only
when explicitly enabled on a capable host and the light route qualifies.
Prefer a verified exact local edit where possible. Retain the specialist
path on risk or uncertainty and an independent reviewer on every path.
Preserve existing assignments and owner acceptance. No new tools.

## ADR-083 — Evidence before independent review

Approved by the owner on 2026-12-21. For one fresh Balanced assignment, let the
coordinator opt into automatic discovery of an explicitly referenced
prior decision in the same project and feature. Only marked assignments
already authorized for this reviewer qualify. Resolve a unique match
under ADR-082 and show the exact source, fact and recipient. Never search
chat transcripts or arbitrary files. Reject missing or ambiguous links.

A new opt-in may preview one bounded behavioral example derived from the
current objective, an eligible decision and the approved read-only tests.
Support a small deterministic grammar and a Python unittest adapter first.
Use literal data only. Freeze the example before the proposal, bind its
digest to the grant and verify it on resume. Run a missing example in
the existing offline test sandbox with the ordinary tests. No new files
in the project or patch. A failing example blocks approval. Supply the
reviewer the verified example and outcome. Never export private grading
inputs or free-form reviewer feedback. Typed review gaps may explain a
stop but cannot increase the reassessment budget. Existing grants retain
their limits. No extra model turns, new host tools or automatic acceptance.

Keep journal optimizations local, preserving full validation on changes.
Synthetic model trials require explicit scope and budget. No publication.

## ADR-084 — Bounded recovery and overlapping delivery

Approved by the owner on 2026-12-21. For a fresh single Balanced unittest assignment,
preview a second distinct typed example from the same authorized public
rule. Bind both to the same revision and grant. Only an explicit
insufficient-coverage stop with an already authorized reassessment may
activate the reserve example. Require passing evidence before returning
to the same reviewer once. Stop on failure, stale state, unsupported rules
or ambiguity. No second author turn. Repeat activated checks at integration.
For new opt-in plans run compatible public and supplemental unittest
assertions together in the same disposable offline sandbox. Check the
exact count. Retain the old execution path for old grants.

For a new explicitly approved independent pair, permit testing and
reviewing one proposal while its sibling author is working. Require
distinct roles, disjoint files, scoped receipts, fresh snapshots and
verified unchanged inputs. No implicit sends, dependencies, repairs or
integration while waiting. Never extend an existing grant. Owner
acceptance stays separate. Keep deeper review on uncertainty and use
only request-local reuse of validated environment information.

## ADR-085 — Actionable independent assessment

Approved by the owner on 2026-12-21. A new opt-in Balanced group may use
`evidence_review` to distinguish a verified defect, a specific unresolved
requirement and optional advice. Only the reviewer may explicitly approve.
Record one bounded scenario category and a checked resulting source
location for coverage stops or advice. Never turn a stop into approval.
Require changes for proven defects. Preserve all critical, stale and
uncertain stops. An invalid reply cannot start a second call.

For simple supported Python changes, reuse approved unittest assertions
and verified results for deterministic review evidence. No automatic
approval or change in author rights. A second assessment is permitted
only under ADR-084 when an additional previewed example addresses the
identified condition, has not been used and passes for that revision.
Never forward reviewer prose to an agent to invent new tests. No new
tools, external data, application or publication. Preserve prior grants,
their prompts and legacy parsing. Upgrade strict readers before opt-in.

## ADR-086 — Checked repair and repeated delivery measurements

Approved by the owner on 2026-12-22. For a fresh, explicitly approved single-task
Balanced unittest group the coordinator may preview one additional
regression check supplied by the operator. Bind its exact content to the
grant. Only after an independent request for changes, run the pinned
check in the existing offline sandbox on the rejected proposal. A
reproduced failure permits the existing bounded repair turn in the same
author role. Include the regression in the new checks and final integration.
Require fresh independent review. Stop on uncertainty or stale evidence.
No reviewer-generated executable code, additional recipients, network,
application, retries beyond the grant or extension of earlier grants.

Keep independent review for every risk tier. Reuse an existing verified
team and schedule an eligible early review only under existing authority.
Never persist environment trust across requests. Compare complete workflows
and stopped attempts separately, keeping diagnostics outside the frozen
grading. A live trial needs a separate owner-approved call budget.

## ADR-087 — Minimal plans and bounded waiting

Local implementation decision under ADR-080 through ADR-086. Select a
minimal eligible team and group compatible tasks **in preview**. Use
existing grants for grouped work, overlap and review. A timeout is a
reason to surface the last known state and reconcile the same dispatch.
It never grants a replacement turn. Reuse prepared local resources only
after current validation. Do not retain trust across requests. Keep
measurement opt-in and offline. Report actual operator effort separately
from waiting and unobserved values. No additional recipients, network,
persistent service, permissions, model budget or change to old grants.

## ADR-088 — Required project regressions

Approved by the owner for local implementation and tests. Keep ADR-086
unchanged for existing groups. A fresh Balanced single-module Python
assignment may preview a required literal example using the same offline
runner. Check it on the first proposal, each repair and final integration,
regardless of the reviewer. Only a verified failing assertion on an author
proposal can use the existing bounded repair path. Inconclusive checks,
stale execution, exhausted repair or failed integration block delivery.
Keep independent approval and separate application.

Derive reusable examples locally from the same registered project's
verified journal. Only promote an observed failure followed by a passing,
independently reviewed, applied correction. Scope examples to the exact
module. Show the candidate in the next preview and pin it only in a new
approved grant. Do not select silently between conflicting examples.
No new model rights, executable reviewer text, external storage, sharing
or background tracking. No change to previous approvals.

## ADR-089 — One local project and reusable employee identities

Approved by the owner for local development and tests only. Target post-beta work. Keep the 011 release
frozen. A project is the same registered checkout and private journal,
not a directory label or a copied manifest. Keep the existing registration,
Spec Kit or Markdown authority, project files and host-owned credentials.

Extend ADR-028, ADR-034, ADR-037 and ADR-041 with an opt-in bridge in the
current project chat. Reuse the exact OpenBot Desktop recipient by ID, never
by role or title. Read existing private project bindings and explicitly
selected Local scripts agents only. Persist a project-scoped association
between that employee, role and a verified local Codex thread. Reuse
confirmed threads, including existing compatible chats chosen by the owner.
For missing views reserve one reviewed batch of exact host greetings. A
view is a communication endpoint, not another worker. Reconcile ambiguous
creations in place. Never silently replace a lost chat or an offline worker.

Preview each message with its recipient and exact text. Only a separate
approval may send one text assignment through the existing verified
Desktop transport. Use a durable claim before sending, verify the project,
session, employee and thread, and poll by receipt without sending again.
Never authorize a second unresolved delivery. Return attributed advice
to the requesting chat only. No raw history import, model impersonation,
direct repository writes, settings changes, access grants, background
workers or automatic approval. A native execution handoff requires a new
decision and reconciliation. Existing grants do not migrate.

Reuse the packaged project Skill, verified host operations and private
event store. Do not fork either client. A later MCP transport or interactive
HTML view needs separate review and qualification. See the upstream
[Desktop API](https://github.com/openbot-hub/openbot/blob/v0.92.0/docs/automation.md),
[optional MCP](https://github.com/openbot-hub/openbot/blob/v0.92.0/docs/openbot-mcp.md)
and [Codex thread lifecycle](https://developers.openai.com/codex/app-server/).
No changes to the beta's public schemas. New verbs need compatibility
checks. Live client access and model calls require their own owner plans.

### Advisory views alongside a full native roster

Approved by the owner after the 031/T005 preflight for development and local checks. Existing projects with chat-only
team selection can already have a native thread for every eligible role.
Treat an explicitly selected `openbot-advisor` as a text-only view, never
a new native role, worker, reviewer or source of approvals. Keep the
registered role checks for every other selection. Preserve team capacity,
budgets, pending-work gates, employee and thread uniqueness, original
coordinator, one reviewed mapping and separate message consent.
No new execution powers, change to native grants, project files or role
selection. Test coexistence and resume in both roster orders. With a
mixed team the chat guide must check for linked views on resume without
replacing the native work queue or forwarding it to Desktop.

## ADR-090 — Universal projects and scoped local operations

The owner approved local development and synthetic checks for all four
priorities in [032](../../specs/032-universal-projects/plan.md). Independent
contract work can proceed in parallel. Acceptance follows the story gates.

Extend startup with a distinct versioned local project record and a shared
chat and terminal path. Preserve legacy registrations and software journeys.
Preview all changes before approval. Share employee identity only through
explicit project assignments. Never share credentials, project memory or
tool grants. Keep professional promotion subject to Evolution review.
Allow local checks of owner-selected materials, scoped schedule and event
processing on demand, and local Office views and coordinator requests.
Require exact decisions for external effects. Test adapters only with local
fixtures. No real outbound messages, new accounts, background service,
downloads, purchases, live integrations, migrations or releases are authorized.

### Local service exchange and Office navigation

Within the approved synthetic boundary, support a portable JSON exchange
with a separate service process. A confirmed local handoff consumes the
decision before returning the request. Bind receipts to that request and
block retries on unknown outcomes. Allow owner-selected local receipt files.
Do not transmit files, credentials or commands. Test with disposable folders.

Office can propose a client target from an explicit owner mapping. Require
fresh coordinator observations of the project, employee and thread on each
use. Never infer identity from display names or embed thread IDs in HTML.
Treat the coordinator as the trusted client boundary.

The owner approved an isolated service exchange using a separate local
process and a single navigation check against an existing AgentFactory
test chat, with a return to the original chat. Only client metadata may
be used. No message, transcript access or change to a real project.
The OpenBot check is limited to signature and session availability.
No provider account, network transfer or live service trial is authorized.

## ADR-091 — One reviewed OpenBot request from a universal office

Approved by the owner for 032/T033. Reuse ADR-028 and the installed Desktop transport.
An owner opens a task in an offline Office snapshot and requests a draft.
The local coordinator selects an existing Local scripts recipient by exact ID.
An explicit preview covers the exact task title, project revision, employee,
recipient and session. The owner approves the exact digest once. Persist a
claim before sending. A lost receipt blocks replay. Poll only that delivery.
Treat the bounded reply as an untrusted draft. Show it only on owner request.
No new agents, tools, project files, credentials, history, automatic acceptance,
client configuration, customer data or publications cross this boundary.

The approved live check uses an isolated temporary marketplace office, one
synthetic task title sent once to the existing test agent, status reads and
a private local snapshot. Leave the user's projects and installations intact.

## ADR-092 — Interactive Office sessions

Approved by the owner for local development and synthetic tests in 032. Add the optional command `alveo office` for one owner and
one universal workspace. Preserve offline exports. A foreground, time-limited
loopback server serves bundled resources only. A random session capability
in the launch URL fragment stays out of HTTP request URLs and logs. Require
same-origin requests, strict Host checks, no CORS, no caching or framing,
bounded JSON and fixed operations. Never expose a filesystem, shell, native
credentials, raw journal, unselected answers or client configuration to JS.

Use the existing workspace lock and approval digests. The owner can create,
start and pause local tasks. Show the exact text, role, recipient and client
before one explicit send. Claim durably before dispatch. Poll only known
OpenBot receipts, never resend on refresh or uncertain outcome. Permit
Codex through the isolated approved CLI profile or the active trusted
Codex coordinator using the employee's previously verified chat. The latter
must claim one approved request, verify fresh thread metadata, and report
only the matching reply. No background access to conversations. No silent
fallback, privileged tools, automatic acceptance or publication.

No real model calls, profile changes, installation, background service or public
network listener. Live sends require separate exact approvals.

## ADR-093 — One interactive pixel Office

Approved for local implementation, verification and CLI update. Extend ADR-092 to the
optional positional directory, the existing software registration and the
default private team journal. Preserve explicit --root and offline exports.
Use one first-party pixel renderer and one set of browser controls.
Read existing software staff, bindings and delivery status without copying
history. Local Office assignments are draft requests scoped to that project
and its current team. Store them privately using the existing workspace
transaction rules. Never mirror or edit Spec Kit progress or dispatch code
from the browser. Confirm each draft as in ADR-092. No implicit migration,
chat creation or real model calls. Offer guided setup for unregistered folders.

### Interactive Office appearance

Default to dark for the pixel Office. Store the explicit light or dark choice only in the current browser tab. Leave the room lighting, project state and provider requests independent of appearance.

## ADR-094 — Project operations in the interactive Office

The owner requested five parallel tracks. Reuse 032, ADR-090, ADR-092 and ADR-093.
Read-only projections and deterministic planning use existing local data. Keep
the current employee binding and workspace revision as the authorization scope.
No global staff directory, provider grants or cross-project recall.

Approved by the owner for local development and synthetic tests. Extend the existing
preview and confirmation transaction for private goal plans, local draft
dependencies, owner feedback, project-specific employee notes and recurrence.
A confirmed plan may prepare dependent local drafts after acceptance, never
send them. A confirmed recurrence can create local drafts only while Office
is open or on explicit catch-up. No service. Review and changes apply only
to Office drafts. Preserve provider confirmation per message, prohibit automatic
retries, keep native tasks immutable and never change Spec Kit from the browser.
Existing records need no migration. Omitted collections default to empty.
Read-only validation on the commercial project. All effects use synthetic fixtures.

### Optional Office evidence and conversation views

Approved by the owner for local implementation and synthetic tests.
The operator may open an existing
project's registered deliverable from the authenticated session by delivery
ID, current version and component name. Revalidate assignment and digest
before returning a bounded PNG or JPEG preview. No browser-supplied paths,
arbitrary files or access to commercial content. Restrict switching to the
current workspace's existing project list. Never discover other roots.
Derive a team and employee conversation history only from the selected
Office assignments and their verified replies. Reveal one reply on demand.
Keep each new message a separate reviewed assignment under ADR-092. No
import of chat logs, new recipients, file transfer or automatic sends.

## ADR-095 — Coordinated work in Office

The owner requested five parallel tracks. Reuse 033 employee bindings, goal
waves, reviewed drafts, local transactions and the event and receipt contracts.
Read-only suggestions and previews are reversible local views. They grant
no skills, tools, provider access or authority.

Approved by the owner for local implementation and synthetic tests. Permit the operator to
authorize a bounded stage of shown Office tasks, role routes and stop conditions.
During a visible session the coordinator may start eligible local drafts and
queue exact, approved assignments for the verified Codex coordinator. It may
also prepare one correction for the original worker. Keep the existing host
claim and receipt protocol. Missing bindings, unknown delivery, changed plans,
unapproved text, exhausted attempts and material decisions stop advancement.
Allow an explicit handoff of selected accepted replies between dependent
assignments inside one workspace, with the exact outgoing text shown before
sending. Never forward files, credentials, private notes or transcripts.
OpenBot and isolated CLI deliveries keep their per-message authorization.

Allow confirmed local staffing of missing supported roles in universal
projects only, confirmed decisions and event-based local draft rules.
No underlying account edits, client creation, native team replacement, new
tool grants, external actions, unattended service, automatic acceptance,
purchases or publications. No real provider requests or commercial changes.
Use the commercial registration only for read-only roster and status checks.

### Optional handoff of accepted text components

Approved by the owner for local implementation and synthetic tests only. Permit the
operator to select one current, accepted, single-line UTF-8 text component
of a registered delivery from the same project as an unsent Office assignment.
Show the entire proposed message and provenance. Require attachment and
outgoing message confirmations separately, even in a stage. Bind the latest
review, assignment and content hash through dispatch. No paths supplied by
the browser. No binary data, file uploads, transcript access, background
reading of unrelated files, external calls or commercial content.

### Storage and compatibility

Keep opt-in stage stamps and attempt markers on the existing local goal
assignments. Persist an approved document excerpt only in the private
workspace journal. The public task title and activity list exclude it.
A selected reply is pinned by its acceptance record. Revalidate claims
against current bindings, dependencies and procedures. Previously recorded
tasks have no stage or reference by default. No migration or additional
host protocol is needed. Use the same updated ALVEO checkout for Office
and the trusted coordinator when processing stages.

## ADR-096 — Project memory and measured company operations

The owner selected five directions for parallel work. Reuse 032–034 local
workspace identity, the existing confirmation digest, role catalogue, draft
reviews, source pins, Evolution gates and Office projections. Read-only
projections and synthetic evaluation grant no additional authority.

Approved by the owner for local implementation and synthetic tests. Permit the operator to
preview and confirm local company setup, scoped fact revisions with impact
drafts, missions with owner-supplied measurements, and private teaching
candidates from deliberately entered examples. The operator chooses what to
record. Accept only current, scoped evidence. Approved local drafts confer
no permission to send work. Keep role bindings, issued skills, native software
projects and external effects under existing controls. The office may visualize
reviewed state and prepare meetings for confirmation. No background service,
model dispatch, new file discovery, publication, spend, skill activation,
or cross-project transfer. On the commercial reference project restrict
verification to read-only roster and aggregate status. Use fictional data
for all other checks. Existing workspaces gain optional fields only.

### Local records and starter work

Store versioned facts, mission observations, comparison checks and starter
fingerprints as optional private workspace fields. Use the existing transaction
for both clients. Company setup replaces the generic first task only in a
new, unsaved plan. Brief edits do not rewrite approved starter assignments.
After a separate chat attachment, require an explicit plan to connect intact,
never-dispatched local starter tasks and their unused starter rule to the same
employee. This consumes the starter fingerprint. Later chat changes invalidate
those assignments. No history or delivery authority moves. A title marker
indicates fact impact. Only an explicit fact follow-up pins a required revision.
Owner measurements and example comparisons are local observations. They
cannot substitute for independent evaluation or signed adoption.

### Follow-up boundaries for the remaining journeys

Local display may animate a confirmed reference using only the two roles
and a revision change. It must not infer a delivery or send a request.
The operator can provide synthetic material directly for local comparisons.
Simulation does not qualify as live operator or service evidence.

The owner approved this extension for fictional projects only. Allow explicit selection of
one or two relative UTF-8 project documents in a disposable business
workspace. Reject links and unsafe or oversized paths, do not enumerate
folders, bind reviewed input to its exact digest and recheck before saving.
Surface conflicting facts and require a source choice. Use the same intake
for proposing a new team from a selected brief. Only approved local fields
may enter the workspace. Also allow submission of a screened teaching
procedure to the existing signed Evolution gates in an isolated test
registry with synthetic evidence. Keep real activation, transfer, external
measurements and sending outside this approval. The commercial reference
remains read-only for team and aggregate status.

### Snapshot integrity and isolated evaluation

Selected project files are chat inputs. Browser forms accept pasted
statements only. Pin the full source bytes at preview and confirmation.
Keep the selected statement, decision, source selectors and revisions in
the private journal. File edits after confirmation require a new import.
No automatic watcher or directory search is involved. Approval of a new
fact revision invalidates the previously pinned follow-up and affected
dependencies. Keep opaque experiment IDs in the journal and use a derived
display label in references after verifying the original experiment.

For the isolated teaching bridge, the caller keeps the workspace stable
through each operation. Independent scheduler evidence, a matching license,
operator authority, signed assessment, held-out evaluation and private
promotion remain mandatory. A private candidate receipt binds the entire
teaching snapshot, including practice history, without adding example
values to the procedure. Omit the optional fingerprint for all legacy
receipts, preserving their identifiers. The bridge grants no runtime access
and makes no automatic transfer or installation.

## ADR-097 · Company intelligence from local evidence

**Decision for the read-only increment.** Reuse the same operator-authorized
workspace snapshot and Analytics room in Office and chat. Compute a ranked
operating brief, staffing recommendations, typed dependency graph, opportunities
and an evidence timeline on demand. No model or new storage. Use only existing
scoped records. Exclude private payloads. Treat software projects as roster and
aggregate status only. What-if results are conditional arithmetic, never business
forecasts. Keep existing action-specific previews and approval checks. This
reversible view changes no execution rights or required persisted fields.

**Extension approved by the owner for local development and synthetic tests.**
Allow one reviewed operating
plan to prepare at most three ready mission experiments locally in a single
existing transaction. Recompute the exact selection and revalidate every
experiment at confirmation. Abort the entire operation on stale evidence or a
changed plan. Staff changes retain their own preview and confirmation. No
automated execution, new permissions, file discovery, background service,
provider calls or publication. Test mutations only in disposable fictional
workspaces. In the commercial reference inspect only roster and aggregate
status, with no writes.

## ADR-098 — One business goal across several teams

**Reversible local view.** Derive a director's report from the same authorized
business snapshot used by Analytics. Reuse departments, task links, confirmed
drafts, fact expiration and measured objectives. Report each team's state and
the next owner decision without projecting customer text. Keep a single small
job simple. Registered software projects retain the roster and status view.
No new reader, persistent store, contact with a provider or execution right.

**Approved by the owner for local implementation and fictional tests.**
Let the coordinator propose an explicit selection of workstreams in the
existing company startup preview. A single confirmation creates one business
workspace, one coordinating role and separate local teams with their own
initial work, goals and acceptance criteria. Separate parallel work until
a specific prerequisite is needed. Use existing acceptance and delivery
boundaries. A dependency can show readiness but never conveys its contents.
Local software roles prepare a product brief and verification criteria.
Only the registered software project's coordinator can execute code changes.
Preserve existing registrations and prior workspace semantics. No registry
changes, new grants, real project access, file synchronization, campaign
publication, purchase, customer communication or autonomous dispatch.
Any later cross-workspace bridge needs a separate reviewed decision.

### Company dashboard and reported business activity

Use a separate Company view in the local Office and the same projection in
chat. Derive workload and accepted outputs from existing records. No background
collection. Suppress unsupported conclusions and leave unknown measures empty.

**Extension approved for local development and fictional tests.** Let the operator preview and
confirm an explicit dated business observation in this private workspace.
Support money received, expenses, refunds, published posts, audience counts
and anonymous funnel events. Store no customer records, bank details, free
text or credentials. Derive totals by currency, period and team, keeping cash
flow distinct from profit. Require stable event identities, reviewed
correction and a single ledger shared by chat and Office. Use only disposable
fictional workspaces for tests. This does not grant account access, external
collection, publication, payments or any action in a real business.

Accounting interpretation is limited to reported sums. Keep receipts, refunds
and paid expenses in a cash view. Show the difference between reported revenue
and cost only when both exist, with no inference about accounting or taxable
profit. No currency conversion. A lead can convert directly or after qualification.
Keep its original channel and team. Corrections retain the original record.

## ADR-099 — One Core distribution for individual projects, teams and companies

The owner selected three local operating modes for 1.0 Core. Keep one CLI,
one chat entry and the existing project identity and approval boundaries.
[017](../../specs/017-core-readiness/tasks.md#core-10-release-path) owns
qualification. A company can span disciplines under one operator. This
decision gives no multi-tenant access, real provider credentials, payment
execution, network services or cross-workspace writes. Live clients qualify
separately. Preserve the three mandatory Core platforms and test the optional
Chromium cases on a provisioned local runner under ADR-045.

The owner requested local work only until release, and waived recruitment
and live comparative measurement for this scope. Record the two omissions
as unmeasured, with no claims of adoption or time saved. Never manufacture
a participant result. Local rehearsal does not authorize distribution,
a push, CI on external hosts, a signature or publication.

Reconcile a separate clean checkout at the public revision, keep release
metadata intact and prepare stable numbering only on disposable copies.
Never carry over private Git history. Verify dashboard journal keys before
use. Restrict new activity identifiers to opaque values. Preserve history
for prior local report formats. Keep raw reports out of unrelated replies.

## ADR-100 — Project data for the Company dashboard

**Approved on 2026-12-27 for local implementation and synthetic checks of
037/T020–T024.** The owner subsequently included these capabilities in
the next Core 1.0 candidate. Preserve the earlier frozen package for rollback.
The owner selects one project-relative JSON file. The approval covers
preview, explicit local reconciliation, correction, stopping intake and
separate historical withdrawal. It permits no real project data, remote
client, service, discovery or background refresh. The
[versioned contract](../../specs/037-business-portfolio/contracts/application-export.md)
defines the selection, accepted fields and verification boundary.
[037/US6](../../specs/037-business-portfolio/spec.md#us6--fr-037-06--connect-reported-outcomes)
expands the existing source qualification task. The [Core boundary](#adr-099--one-core-distribution-for-individual-projects-teams-and-companies)
and the owner report format stay unchanged.

Prefer a narrow export produced by the project itself. The application knows
what a booking, cancellation or payment means. Its maintainer selects the
authoritative event and removes customer data before it leaves the application.
Start with one owner-selected, bounded local file. No database credentials,
project discovery, arbitrary queries, account connections or scheduled pulls.
Use the same reviewed input boundary for future read-only adapters.

Keep the existing company journal and one calculation for Office and chat.
Bind each measure to one authoritative source for a defined scope and period.
Record coverage, missing data and revisions. The operator can inspect the basis
of a number, stop new imports and separately review exclusion of old records.
A source proposal cannot approve a transfer between projects or a code change.

Direct database access couples the product to each schema and exposes excess
data. Starting with vendor integrations alone excludes custom applications.
A separately qualified connector can later remove the manual export step.
Each service needs a scope, terms review, accuracy test and revocation path
before it may be advertised or enabled. See the [proposed source matrix](../../specs/037-business-portfolio/plan.md#proposed-source-matrix).

### Inclusion in the local 1.0 candidate

The revised 1.0 rehearsal includes the reader, journal, reporting rules,
chat instructions and Office controls. Keep the synthetic exercise in a
disposable company. Ship the producer and its schema with the local source.
Changing the release scope grants no access to real data, customer projects,
external APIs or authenticated delivery. No new dependencies are needed.
Verify both installed distributions and the exact reviewed source under
[017](../../specs/017-core-readiness/tasks.md#core-10-release-path).

An older writer cannot enforce the new overlap rules. Do not mix versions
against the same journal. Close all sessions and keep the original journal
and executable together before updating. For rollback, retain the newer
journal separately and restore the verified original pair. No in-place
downgrade, automatic conversion or deletion of history is supported.

## ADR-101 — Business brief and signed software feedback

**Design only. Implementation requires a separate owner decision.** Under
[ADR-098](#adr-098--one-business-goal-across-several-teams) a company can
ask for a product change. Only the software coordinator can propose applying
it. A receipt can report a target revision, never approve another operation.
The [T017 design](../../specs/037-business-portfolio/contracts/software-handoff.md)
keeps the existing registrations, signed verification primitives and one
authoritative backlog per project. It excludes shared working directories,
inherited credentials and automatic retries. An offline test of this
proposal grants no access to a second workspace.

## ADR-102 — One daily work brief from current company state

**Reversible local presentation within ADR-097 and ADR-098.** A new
portfolio can have ready work even when no mission metrics exist. Keep the
existing analytics and decisions authoritative. In the private director
view, prioritize outstanding decisions, then existing work, before prompting
for a new mission. Reuse local readiness, checked assignment bindings,
current knowledge, returned drafts and prerequisites. Give Office and the
coordinator the same ordering and counts. Use position within the current
revision for navigation. Never turn a position into an execution token.

The projection runs on demand. No grants, persistent fields, dependencies,
new public commands or external clients. Never predict commercial gains,
rank humans, change a skill, mark a decision complete or send from this
view. Native software projects retain the existing roster and status view.
The frozen 1.0 bundle is not changed. See [037](../../specs/037-business-portfolio/plan.md#daily-work-brief).

Use the existing occupancy check under the workspace lock. Intersect
active employee identities with the selected roster and pass only local
roles to the work projection. Never return another project's identity or
work. A visible Company view rechecks availability even when this project's
revision is unchanged. Recheck again before opening a task. Keep assignment
drift separate from expired knowledge. If there are no recorded figures,
show team status and retain the history of corrections, omitting empty plots.

## ADR-103 — Local reconciliation of Core recovery reports

**Reversible verification under ADR-099.** For 017/T038, inspect the existing
Core installation and rollback evidence offline before manual review.
Recalculate the four distribution hashes and require the independent
manifest digest. Check each release-candidate host against the existing
installation policy. Require the exact public baseline, reviewed wheel,
dependency parity, successful resumption of both local modes, preserved team
history and rollback in the corresponding upgrade probe.

Use the existing download layout with fixed names. Read bounded regular files
only. A single-platform rehearsal is explicitly partial. The existing upgrade
probe has no signed host or run fields. An offline consistency check therefore
cannot prove the origin of downloaded files. Run provenance, native runner
identity, independent review, signatures and owner acceptance remain separate
checks. No credentials, archive extraction, network, automatic installation,
publication permissions or changes to the frozen candidate are involved.

### Hosted integration checks before 1.0

On 2026-12-29 the owner approved a public integration branch, a pull
request and CI for Core 1.0. Release approval, merging and publication
remain separate. In [the macOS 3.12 job](https://github.com/pvelp/alveo/actions/runs/52523484293/job/162498705637),
the tests passed in 33 minutes 54 seconds. The 35-minute job deadline
interrupted the second installation. Allow 60 minutes for macOS in Verify
and retain 35 minutes on Linux. Keep both Python versions, both package
formats, runner labels, permissions, required checks and failure rules.
A queue cancellation is separate from the execution deadline and still
requires a successful rerun. This integration job provides no 1.0.0 upgrade
receipt. Revisit the time allowance after measuring complete native runs.

## ADR-104 — Locate evidence requiring attention in Company

**Reversible local presentation within ADR-096, ADR-098 and ADR-102.**
[037/T019](../../specs/037-business-portfolio/plan.md#local-resource-review)
includes a local check and a separate external qualification. Compute a
private queue of affected work from the same fact histories and explicit
links already used in the director's brief. Recompute on existing Office
refreshes and chat reads, including UTC day changes without journal writes.
Expose only the team, position in that team's current Library, revision
number, relative time, issue category, affected count and fixed advice.
Keep the source and contents in the Library. Positions confer no authority.

Recheck the workspace, view and selection before opening the matching
Library record. Never infer that revising a fact updates a pinned task.
Keep title markers advisory, show invalid histories without opening them
and preserve existing work, decisions and approval gates. No additional
files, network, background work, durable fields or host permissions.
Provider observation and external action remain separately gated.

## ADR-105 — Explain the basis of owner-reported figures

**Reversible local reporting within ADR-098.** A reported sale can appear
in history while being excluded from conversion. Explain that difference
in the same read-only projection used by Company and chat. Classify each
selected event exactly once during the existing chronological calculation.
A previous-period lead, a withdrawn lead, an explicitly voided entry and
a repeated stage have distinct explanations. Retain the original acquisition
denominator and the first active occurrence of a stage.

Keep the reason on each history row. Only aggregate counts, dates, source
kind and scope are appropriate for the summary. Label observed days and
latest reporting activity as partial owner observations. Never infer
completeness, freshness of an outside provider or a change in cash from a
sale. No new input, workflow, permissions or stored data. Use fictional
examples. [037](../../specs/037-business-portfolio/plan.md#reported-figures)
retains the independent decision for data imports under ADR-100.

## ADR-106 — Test discovery on the bundled Codex client separately

**Reversible installation compatibility under ADR-069.** The Codex binary
on the shell path and the one bundled with the desktop app can differ.
Exercise the exact installed macOS ARM64 client in a disposable profile,
with the native signature and executable digest checked first. Reuse the
existing seven-step local plugin probe. Accept an additional exact version
for the installer only if registration, installed bytes, enabled discovery,
restart, idempotency and removal all pass. Continue to require an
operator-selected trusted executable. No version ranges or silent fallback
to a different installation. Preserve the existing standalone client.

This concerns only [local discovery](../../specs/014-universal-integration/plan.md#bundled-client-discovery).
Do not change approved worker versions, permissions, model execution, the
real profile or the frozen release. The offline probe cannot establish
delivery, hosted support or user acceptance.

The operator may select the identified ChatGPT macOS bundle explicitly with
`--chatgpt` on the standalone installer. Check the physical executable,
pinned digest and native signature before invocation. Never search other
apps or try another executable on failure. Preview remains the default.

## ADR-107 — Preserve ambiguous or concurrently changed local journals

Accepted 2026-12-27. Defensive fix under ADR-090, ADR-092 and ADR-093.
A duplicate key in one workspace was silently discarded when saving a second
workspace. Both local stores serialize several projects in one file. Require
an unambiguous UTF-8 document throughout each store before allowing use.
Do not silently rewrite a decimal as a different number on a later save.
Reuse the existing JSON checks, the 16 MiB store limit and the directory lock.
Check the observed file identity and metadata again before replacement.
If the file changed during the operation, keep the current file and reject
the write. Cooperating writers still serialize through the same lock.
This is no guarantee against a non-cooperating process racing the final
filesystem operation. No recovery by rewriting data, new storage, migration,
external access or change to valid actions is authorized.

## ADR-108 — Build only the requested startup command on direct invocations

**Reversible local performance work under ADR-069 and the public interface
baseline.** In 12 alternating pairs on an existing fictional site, the
local 1.0 rehearsal was slower than beta.1 for both preview and readiness
in all 12 pairs. Profiling a direct start showed the CLI constructing
167 commands, including unrelated administration and release operations.

For 014/T015 keep the same Typer root, callback, startup command and
validation path. Defer loading the other command registrations for a direct
`start` invocation only. Keep the complete application for programmatic
callers, completion, other commands and any ambiguous invocation. No
hand-written parsing of options, result caching, relaxed schema validation,
alternative approval flow, new CLI flag or external access. Keep the change
only with matching output, side effects and improved measured startup.
Revert by always loading the full tree. No workspace migration is needed.
