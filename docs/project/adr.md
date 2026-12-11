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
