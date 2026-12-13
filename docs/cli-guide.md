# ALVEO CLI guide

Use these recipes for configuration, project recovery, run planning,
the registry and local services. [Product overview](../README.md)

## Install from a local checkout

```sh
uv tool install .
alveo --version
alveo doctor --json
alveo completion zsh
```

The CLI starts without a runtime, daemon, container or provider account.
Journal and finance commands require a Python build linked against SQLite with the
[WAL-reset fix](https://sqlite.org/wal.html#the_wal_reset_bug). A verified Python choice
on Linux is uv 0.13.14 with CPython 3.13.18. Use
`uv tool install --managed-python --python 3.13.18 .` to select this build explicitly.
Check the linked version with `alveo doctor --json`.

Install a local wheel with `uv tool install ./dist/alveo_cli-0.1.0.dev0-py3-none-any.whl`
after building it with `uv build`.

To install a reviewed Git revision from an existing clone, set `REPOSITORY` to
its absolute path and `REVISION` to the approved full commit ID. With Git installed,
run `uv tool install "git+file://${REPOSITORY}@${REVISION}"`. For an approved
remote use `uv tool install "git+https://github.com/pvelp/alveo.git@${REVISION}"`.
The compatibility command for a local checkout is `pipx install --python python3.13 .`.
Use one installation at a time on your PATH. For pipx removal run `pipx uninstall alveo-cli`.
Initial installation needs Python 3.12 or newer and access to dependencies or a populated
uv cache. Use `--offline` to refuse downloads. Review [the runtime profiles](runtime-adapters.md)
before separately installing a provider. Installing ALVEO never installs a vendor client.

If the shell cannot find the command, inspect `uv tool dir --bin` and add that
directory to PATH. Generate completion for the selected shell with
`alveo completion bash`, `alveo completion zsh` or `alveo completion fish`.
Review the output before loading it. If doctor reports an unverified WAL fix,
select a compatible interpreter before creating a journal. If a provider is
unavailable, use the local preview and review its reported prerequisites.

Use `uv tool uninstall alveo-cli` to remove the command. Project registrations and
owner-provisioned journals are stored separately and remain yours to back up.

### Reversible package maintenance

For a reversible switch, use **two dedicated uv tool installations** with
private physical absolute base directories on the same host. Keep a separate working
ALVEO command for recovery. For each installation set `BASE` to a new private
directory (mode 0700) and `WHEEL` to a reviewed local wheel. Use `pwd -P`
to resolve physical paths before creating the installations.

```sh
UV_TOOL_DIR="$BASE/tools" UV_TOOL_BIN_DIR="$BASE/bin" \
  uv tool install --compile-bytecode --link-mode copy "$WHEEL"
"$BASE/bin/alveo" --version
```

Set `OLD` and `NEW` to the two base directories. Run the independent recovery
command from outside both installations.

```sh
alveo bootstrap package upgrade --installation "$OLD" --replacement "$NEW"
alveo bootstrap package upgrade --installation "$OLD" --replacement "$NEW" \
  --approve-plan "$FORWARD_DIGEST"
"$OLD/bin/alveo" --version
```

Check the first preview and assign its digest to `FORWARD_DIGEST` before
approval. The old launcher now points into the separate replacement. Keep
both bases intact. To retire a dedicated installation without replacement,
use `uninstall` and omit `--replacement`. ALVEO retains the old launcher and
tool tree in private backup slots.

For rollback repeat the exact original preview with
`--rollback "$FORWARD_DIGEST"`. Review that new digest and repeat with
`--approve-plan "$ROLLBACK_DIGEST"`. On interruption retry the same step
with the same inputs. A modified installation requires reconciliation.
This flow expects immutable tool trees, including bytecode caches.

## Find an existing Obsidian Vault

Pass the directories you want to inspect. Repeat `--root` for separate locations.

```sh
alveo inspect --root "/path/to/work" --vaults-only --json
```

Each root lists relative candidate directories. A dot means the selected directory itself
contains a real `.obsidian` directory. The scan stops at that marker before listing notes
or settings. It skips linked directories, hidden child directories and the usual discovery
exclusions. Entry, depth or access limits produce `complete: false` and warnings for the
affected root. A complete result covers the selected roots within those exclusions.
Use the candidates to select your Vault for further review. This command only reads metadata.

## Bind a Workspace

For a single repository, plain `alveo setup` is enough. Use a Workspace when you
want to connect a knowledge folder, additional repositories or named employees.
Run plain setup in a Git checkout first if you want to plan work there. Choose
a separate directory for private bindings, outside the selected source trees.
Keep the directory and its parents under your control.

```sh
mkdir -m 700 "$HOME/.alveo-workspaces"
export ALVEO_WORKSPACE_STORE="$HOME/.alveo-workspaces"
alveo setup --workspace studio
alveo workspace list
```

Choose `knowledge` or `vault`, enter the folder path, then enter each Git checkout
on its own line. Press Enter to finish. A project with no repositories needs no
runtime. With repositories, choose `none` to skip team setup or select a runtime
for the ten roles in the software starter. Check the folders, project and employee
names before confirming. Add `--dry-run` for the detailed JSON preview. The wizard
saves only the private binding. It leaves project registrations and files untouched.

The wizard uses the registered project ID if there is one, otherwise the Workspace
ID. Multiple registered checkouts require an explicit manifest even if their project
names match. For example, with a registered project named `product` in `studio`,
inspect a role with `alveo workspace show studio --project product --employee architect`.
The starter pins the packaged roles. It does not install Skills, grant permissions
or start agents. [Plan an assigned request](#assign-a-request-to-one-employee).

`workspace list` reads the selected private store afresh and reports only IDs
and status. A moved folder or changed registration needs review. `--json` returns
`complete: false` and exit code 2 for an incomplete scan, including unverifiable
bindings or a store exceeding the scan limits of 4,096 entries or 128 candidates.
Select the Workspace by ID even if the list has only one entry.

### Preview from the command line

For compatibility, the plain short form without a starter always uses the Workspace
ID for the project, even when a checkout has another registered name. To generate a team
as in the wizard, add `--starter codex` or another supported runtime. The starter
uses the registered project ID when present. Both the wizard and starter refuse to
overwrite a different existing binding. Use a reviewed manifest for changes.

```sh
alveo workspace bind product --source "/path/to/product-docs" --repo "/path/to/product-repo"
```

The first invocation prints a preview and its digest. Review the paths, project membership
and any replaced binding. Repeat the command with `--approve DIGEST`, using the displayed
digest. Pass `--vault` for an Obsidian Vault. Repeat `--repo` for additional checkouts.
With only a knowledge folder the project kind is business. With repositories the short
form chooses software for `--source` and hybrid for `--vault`. These are configuration
defaults. The manifest form lets you choose the project kind and source IDs explicitly.

```sh
alveo workspace show product
alveo workspace export product > product-workspace.json
```

`show` verifies the original directory identities and any existing ALVEO repository
registrations. `export` returns the portable logical declaration, including project
and root names and the policy revision identifier. Keep that metadata within the
appropriate audience. Local paths, filesystem identities and registration details
stay in the private store. To bind the exported declaration on another machine, provide
its root IDs and the new local paths, then review the new digest.

```sh
alveo workspace bind --config product-workspace.json \
  --root notes="/new/product-docs" --root repo-1="/new/product-repo"
```

For automated setup, select the matching Workspace ID and supply one `--bind ID=PATH`
per root or a JSON map in `ALVEO_WORKSPACE_ROOTS`. Mixing these inputs fails closed.
The explicit `--workspace-store` option overrides `ALVEO_WORKSPACE_STORE` for setup.

```sh
ALVEO_WORKSPACE_ROOTS='{"notes":"/new/product-docs","repo-1":"/new/product-repo"}' \
  alveo setup --workspace product --config product-workspace.json --non-interactive --dry-run
```

After reviewing the preview, repeat with the same environment and replace
`--dry-run` with `--approve-plan "$digest"`. Use the digest from the destination
machine. Plain project setup ignores both Workspace environment variables.

Check the portable declaration on any machine before provisioning a private store.
The JSON Schema includes an editable example in `examples[0]`. Validation checks
membership and runtime references offline. Binding checks the actual directories,
packaged role versions and digests before approval.

```sh
alveo config schema --kind workspace
alveo validate product-workspace.json --kind workspace --json
```

To share sources among several projects, declare each project in the same manifest.
Each project selects its own repository and knowledge root IDs. Use `--store DIRECTORY`
to override the environment for an individual command. A binding records the owner's
source selection. Agent assignment, content indexing and runtime permissions have their
own approval and implementation paths.

### Find the approved document for a project

A project can declare one Markdown source for each of `vision`, `strategy`, `marketing`,
`roadmap` and `business-backlog`. The source can live in a Vault, knowledge folder or
Git repository already assigned to that project. For example, an owner could bind
this manifest with `--root notes="/path/to/product-docs"`:

```yaml
schema_version: 1
workspace_id: studio
policy_revision: local-v1
organization: company
departments: [delivery]
roots: {notes: knowledge}
projects:
  product:
    kind: business
    department: delivery
    sources: [notes]
    canonical_sources:
      roadmap: {root: notes, path: Product/Roadmap.md}
```

Organization, department and source declarations are optional. Save the manifest and
review and apply it through `workspace bind --config`. To locate the current roadmap:

```sh
alveo workspace show studio --project product --artifact roadmap
```

The owner receives the approved relative locator, current local path and binding digest.
Lookup checks the selected root, directory chain and file metadata without opening the
document body. The result describes the path at lookup time. Recheck it before later use.
A missing or moved document can be resolved by updating its declaration and reviewing
the changed binding. Other projects may choose different documents for the same purpose.
Technical specifications and engineering tasks retain their registered provider.
Portable exports now include any declared organization, departments and relative document
names. Review those names before sharing an export.

### Reuse an employee across projects

Declare the employee once and select that ID in each project's assignments. For example,
the same architect can use different runtimes for two products. Use `alveo registry catalog`
to find a packaged role and its version.

```yaml
schema_version: 1
workspace_id: studio
policy_revision: local-v1
roots: {notes: knowledge}
employees:
  alex:
    revision: 1.0.0
    role: {namespace: alveo, id: architect, version: 1.0.0}
    runtimes: [codex, claude-code]
projects:
  product:
    kind: software
    sources: [notes]
    assignments: {design: {employee: alex, runtime: codex}}
  website:
    kind: software
    sources: [notes]
    assignments: {design: {employee: alex, runtime: claude-code}}
```

Review this manifest with `workspace bind --config` and apply its digest. Inspect the
assignment with `alveo workspace show studio --project product --employee alex`.
The owner sees the selected role's mission, quality criteria, Skills and runtime. The
binding pins the packaged role digest and records the reviewed employee revision.
Change the revision to change the profile. Removing one assignment and approving the
new binding withdraws that project's lookup. Other assignments keep their own scopes.
Use a role when you know which expertise you need. The first command finds the
architect assigned to the website. The second asks for a peer to review Alex's
product work.

```sh
alveo workspace show studio --project website --role architect
alveo workspace show studio --project website --role architect --review-of product/alex
```

With the example above, the first lookup selects Alex. The second explains why an
independent reviewer is needed. Add a second architect to the website and review the
updated binding to make that employee eligible. If several people match, select one
with `--employee NAME`. Use `--review-of NAME` for authors in the selected project
and repeat the option for every contributor. The owner supplies the author list.
Runtime execution and access to project content require separate authorization.
[Runtime profiles and qualification](runtime-adapters.md)

To require a particular Skill, add a professional profile under the same
employee, increment the employee revision and review the new binding. For
example, these fields extend Alex's existing packaged role.

```yaml
revision: 1.1.0
professional:
  source: studio-registry
  instructions: ["Compare the current schema with its previous revision."]
  quality_criteria: ["Check the migration plan."]
  skills: [{namespace: studio, id: inspect, version: 2.0.0}]
```

```sh
alveo workspace show studio --project website --skill studio/inspect@2.0.0
```

Repeat `--skill` to require several exact versions. This lookup checks
declared competence. The selected project must separately approve and lock
any Skill before use. Review instructions for conflicts with the role. The
automatic checks cover exact version conflicts and repeated prohibitions.

## Inspect and adopt an existing note

Set `ALVEO_WORKSPACE_STORE` to the [private store](#bind-a-workspace)
of an existing owner-local Workspace. The example uses a single
project called `studio` and its logical root `notes`. Keep reports outside
the inspected root in a private folder. Select files explicitly to compare
content and links. Without `--read`, document contents stay closed.

```sh
umask 077
REVIEW=$(mktemp -d)
alveo workspace inventory studio --project studio --root notes \
  --read vision.md --read goals.md --json > "$REVIEW/inventory.json"
alveo workspace inventory studio --project studio --root notes \
  --read vision.md --read goals.md --previous "$REVIEW/inventory.json" --json
```

Check omitted entries and unresolved links. Similarity is a local text
heuristic. No match merges files. A shared root needs ownership review.
The inventory reports branch and remote host. Migration checks Git status
inside the selected root only. Verify
the enclosing checkout separately if the vault is a subdirectory.

To make `vision.md` the project's business vision, review the following
operation. It changes one private Workspace binding. The note stays in place.
It does not move attachments or change the project's specification provider.

```sh
review_vision_binding() {
  alveo workspace migrate studio --project studio --root notes \
    --artifact vision --path vision.md --json "$@"
}
review_vision_binding --backup
review_vision_binding --backup --approve-plan "$BACKUP_DIGEST"
review_vision_binding
review_vision_binding --approve-plan "$ATTACH_DIGEST"
```

Set each digest from its preceding preview only after checking the exact
source, destination, link and Git findings. To undo, run
`review_vision_binding --rollback`, inspect the restore preview and then run
`review_vision_binding --rollback --approve-plan "$ROLLBACK_DIGEST"`.
An interrupted step can be retried with its original approval. If any input
or the backup changed, preserve both copies and reconcile them before retrying.

## Preview a project manifest

`alveo --help` puts the everyday project and run commands first. Configuration, agent and
workflow tools, and administration have their own sections. Use `alveo run --help` to find
planning, enqueue, inspection and cancellation together.

`alveo setup --dry-run` opens the interactive setup wizard. Enter accepts the suggested
answer, `back` revisits a question, and `skip` selects its default. For software, type
`starter` after naming the project. This previews the packaged software engineering team,
including its role revisions, review policy and agent limits. It uses a single detected
specification provider or continues with no provider if none exists. If discovery is
ambiguous, select the existing owner yourself. To select a provider explicitly, choose it
before entering `starter`.

After selecting the project kind, identifier and provider, type `defaults` to fill every
unanswered option while keeping saved answers. Both shortcuts lead to the normal plan
preview. To retain accepted answers across interruptions, pass `--session NEW_DIRECTORY`
inside an owner-private parent. Continue with
`--resume DIRECTORY` or reopen the answers with `--resume DIRECTORY --revise`. A completed session
also works with `--non-interactive --resume DIRECTORY` and the same reviewed plan digest.

Choose `alveo setup --advanced --dry-run` to set the runtime mode for an explicitly
selected runtime and per-attempt limits on steps, tokens, cost in micros or elapsed
milliseconds. Skip any individual ceiling to leave it unspecified. Zero is a hard limit.
A configured ceiling requires a known upper bound for that metric when planning a work
package. The runtime mode is a preference and requires separate execution approval.

Run `alveo agent create` or `alveo team create` to prepare an inert definition for
review. Both forms use the same private session options. In CI, pass a project-relative proposal
with `--config proposal.json --non-interactive` to use the same authoring compiler. Team slots
name an exact role version. A preview lists missing capabilities and reviewed dependencies.

```yaml
schema_version: 1
project:
  id: example
  kind: software
  roots: ['.']
```

Save the manifest as `project.yaml` in the project directory.

Use `alveo config schema --kind team` for the editable example under
`examples[0]` and the field reference under `properties` and `$defs`.
Save the example object alone as `team.json` to run
`alveo config validate team.json --kind team --json`.
The same commands accept `bootstrap`, `workspace`, `role`, `team`,
`agent-instance`, `team-instance`, `skill`, `power` and `canonical`.
For a Skill pass the frontmatter mapping alone. Validation works offline.
Binding, installation and execution each require their own checks.

For the project manifest, start with the following commands.

```sh
alveo config validate project.yaml --json
alveo config schema
alveo inspect --json
alveo inspect --root ./services/api --root ./services/web --json
alveo diff --config project.yaml --json
alveo bootstrap draft example --kind software --preview
alveo bootstrap guide --runtime codex --json
alveo setup --config project.yaml --dry-run --non-interactive --json
alveo status --json
```

The preview shows the resolved provider and workflow, affected path, file contents and plan
digest. Review the plan before accepting. A non-interactive apply requires passing its digest
with `--approve-plan`. Interactive apply can show and confirm the same plan.
Managed bootstrap writes `.alveo/project.json` in the selected workspace.
Adoption records the observed provider version and capabilities when available. Review proposals
for missing sources do not change the project's existing artifacts.
Manifest bootstrap currently supports one registered root (`project.roots: ['.']`).

For an existing root instruction file, review the edit before handing it to your editor.

```sh
alveo bootstrap instructions --root . --target AGENTS.md --action add --dry-run
alveo bootstrap instructions --root . --target AGENTS.md --action add --approve-plan "$digest"
```

Use the digest from the preview. Approval saves a private handoff in `.alveo/` with
status `awaiting-owner-application`. Apply it in your editor after checking the original
file still matches. See the [editor example](../specs/001-platform/evidence/adoption.md#owner-workflow).
The command also accepts `CLAUDE.md` and can propose removal of an intact block with
`--action remove` before detach.

## Record private project experience

Set `learning.enabled: true` in the manifest reviewed at attachment to allow collection from
the owner's run journal. Use `learning sources` to find eligible task events, `learning capture`
for one event, and `learning records` for paginated history. The `learning observe` command
records structured test, reviewer or retrospective labels as hypotheses linked to a scoped
event. A daily policy registered with `learning schedule` is advanced by explicit local
`learning tick` calls.

Use `learning candidate authority-context --store STATE` to print the registration binding
and schema for a separate, owner-private authority file. Place the reviewed
`candidate-authority.json` in the same journal directory. Pass its exact SHA-256 to
`learning candidate prepare draft.json --store STATE --authority-sha256 DIGEST`.
Repeat with `--approve` and the preview's receipt ID to record a private review draft.
The intake accepts structured non-executable procedure and routes uncertain material to review.

Use `alveo learning evolution context --store STATE` to obtain the grant schema for pinned
AI-DLC and Collaborative AI-DLC captures. Provision `evolution-authority.json` in the same private
journal. Use `learning evolution capture --store STATE --authority-sha256 DIGEST` to preview a
source-bound observation and pass `--approve` with its exact digest to retain the private receipt.
The source stays in the project. This command supports an operator-driven end-of-Operation capture.

### Observe Operation completion

For a native end-of-Operation observation choose `operation-completed` in the
private capture grant. The owner pins an independently accepted local attempt,
the exact receipt, corroboration and terminal audit hashes. The terminal
shard may arrive later, for example when copying reviewed evidence between
authorized local folders. With no learning, select `no-learning` and pin
the final phase block and completion shard. Keep raw records in the project.

```sh
alveo workflow observe-operation --store "$STATE" --authority-sha256 "$PIN"
alveo workflow observe-operation --store "$STATE" --authority-sha256 "$PIN" \
  --approve "$DIGEST" --wait-seconds 30
```

Set `PIN` to the SHA-256 of the owner-private grant. Review the first
command's selection and supply its digest as `DIGEST`. The observer waits
for up to 300 seconds per invocation, with a default of one immediate check.
A missing or mismatched file yields `waiting` and exit 1. Repeat after checking
the inputs. A matching terminal signal invokes Evolution once per scoped
observation. Invalid evidence records a private failure. Disabled collection
does not read the shard. No approval changes a task, promotes a Skill or
modifies a release verdict.

### Review promotion authority

Use `alveo skills authority-context --store STATE` to obtain the schema and binding for
the private `promotion-authority.json` in that journal directory. The authority pins an exact
Skill or Power version, its evaluation baseline, and separate Ed25519 keys for the reviewer,
grader, human approver, and release service. With the optional `registry` install extra,
`skills preview` emits the bytes for signing and `skills apply` verifies the 64-byte detached
signature. Use `skills inspect` to check the private release or withdrawal status.

### Adopt a reviewed Skill or Power in another project

Use two distinct registered projects and private stores accessible to the same trusted
local coordinator. Install the `registry` extra and any pinned Skill dependencies first.
The destination owner provisions `adoption-authority.json` in the destination store
with mode 0600 and content like `{"actor":"adopter","key":"<64 lowercase hex characters>"}`.
Use an independent Ed25519 public key and actor. Keep signing keys outside ALVEO.

Set the paths below and supply independently reviewed SHA-256 values for the exact
bytes of the source candidate and promotion authority files and the destination
authority file. Work in a private directory. Choose an expiry within 24 hours.

```sh
umask 077
adopt_procedure() {
  alveo skills adopt --root "$src" --store "$src_state" \
    --authority-sha256 "$candidate_pin" --promotion-sha256 "$promotion_pin" \
    --target "$dst" --target-store "$dst_state" --owner-sha256 "$owner_pin" "$@"
}
adopt_procedure --expires-at "$expiry" > selection.json
```

Both owners should reproduce the preview with the same expiry and compare it before
signing. The source owner checks `pin.procedure_sha256` against `active_sha256` from
`skills inspect` for the reviewed receipt. To confirm the version, compare
`pin.slot_sha256` to the SHA-256 of the JSON array `[kind,artifact_id,version]` from
the source promotion authority. Compare `pin.owner_sha256` to the digest of the parsed
destination signer object. For both comparisons use compact ASCII JSON with sorted
keys, no whitespace or newline. The `--owner-sha256` file digest includes formatting
and can differ from the signer digest.

The source human approver and destination owner each sign the 64 ASCII bytes of
`signing_text` with Ed25519, without a trailing newline or hex decoding. Save each
signature as 64 raw bytes. Keep the approved selection for future lookups.

```sh
adopt_procedure --selection selection.json --export-signature human.sig \
  --adoption-signature adopter.sig
adopt_procedure --selection selection.json
```

The expiry limits initial adoption. Each lookup rechecks the signatures, current
release, permissions and dependencies in both projects. Withdrawal blocks further
lookups. Only reviewed procedural text and metadata are available to the adopter.
Existing run locks stay fixed and the selection grants no executable permissions.

## Back up, move or detach a project registration

```sh
alveo export --root ./existing > project.bundle.json
alveo import project.bundle.json --root ./destination --dry-run
alveo detach --root ./existing --dry-run
```

Pass the digest from an import or detach preview to the same command with `--approve-plan`.
The portable bundle contains configuration and the selected provider. It omits runtime
credential references, the local project description, execution state and project files.
The destination supplies its own canonical documents and credentials.

For a local backup before package maintenance, preview the exact registration copy and
approve its digest. The project stays active. The private file includes the local description
and credential references. Keep it on the machine with the project.

```sh
alveo bootstrap backup --root ./existing --dry-run
alveo bootstrap backup --root ./existing --approve-plan "$backup_digest"
```

Detach moves the active registration to a private archive in `.alveo` and preserves
the checkout. To restore a backup or detached registration, take the filename from the
reported archive path and use its SHA-256 in the restore preview.

```sh
alveo project restore "$archive_name" --sha256 "$archive_sha256" --root ./existing --dry-run
```

Pass the reviewed restore digest with `--approve-plan` to create the registration from that
archive. Existing conflicting files require owner review. Restart a running Sidecar or MCP
service after detaching and reattaching a project to rebind it to the new registration.

`project context` also supports OpenSpec, cc-sdd, ALVEO's native manifest
and standalone projects with no specification provider. It asks for an explicit
provider when sources compete. Use `--provider-root` for a project-relative cc-sdd
directory or `--native-manifest` for a native index. The versioned digest report
records which files each provider owns.

### Migrate a pre-release AgentFactory checkout

Run the new CLI in an existing checkout to preview the portable settings that ALVEO can reuse.

```sh
alveo project migrate-legacy --dry-run
alveo project migrate-legacy --approve-plan '<digest from the preview>'
```

Applying creates `.alveo/project.json`. The old `.agentfactory` directory and canonical
documents retain their original bytes. A native specification at the old location remains
readable. If both native manifests are present, resolve canonical ownership before migrating.
Credential references must be rebound, and existing run approvals and registry grants are
tied to the old registration. Use a new owner-private run journal for new workflow activity.
The standalone ledger can read the existing finance store in the same project. CSV import
also accepts exports from the earlier CLI.

## Inspect an AI-DLC profile and Spec Kit context

```sh
alveo workflow profile --json
alveo project context --feature specs/001-platform --json
alveo project references --feature specs/001-platform
alveo project speckit-capabilities
alveo workflow bind --feature specs/001-platform --task T001
```

The profile lists pinned AI-DLC stage metadata, routing dependencies, required skip evidence
and the ALVEO Evolution phase.
Project context reads the selected Spec Kit files in place and returns their relative paths
and SHA-256 digests. Workflow execution and Evolution promotion are tracked in the canonical
backlog.

`project speckit-capabilities` reports the observed host stages and the hook declarations
that would require local dispatch approval. The command keeps inspection read-only and lists
the pinned MCP read tools to check through stdio discovery.

`workflow bind` previews how the AI-DLC stages refer to an existing task in a registered
Spec Kit project. Add `--native-state imports/aidlc-state.md` to inspect a local AI-DLC state
snapshot and see which stages, unit records and approvals need reconciliation before an
ownership handoff.

For project-level documents, use `specification.canonical_links` in the setup manifest to link
existing files such as `architecture: design/system.md` or `backlog: planning/backlog.md`.
`project references` resolves one link per role and reports its current digest. Unspecified
project-level links use `docs/project/` conventions. Spec Kit still supplies its constitution
and selected feature artifacts. The command reports missing paths for review.

## Query project knowledge and check derived drafts

```sh
alveo knowledge query requirements --feature specs/001-platform
alveo knowledge query released
alveo knowledge reconcile --store ../knowledge-state --check
alveo knowledge reconcile --store ../knowledge-state
alveo knowledge queue --store ../knowledge-state
```

Queries use the registered provider's source paths and content digests. Spec Kit queries parse
requirement IDs and checklist status. Other providers return their source references.
The `released` view reports unknown until trusted publication evidence is available.
`knowledge record` records an internal
draft and its source digests in an owner-private journal. Reconciliation checks both the output
and its sources, then queues affected drafts for regeneration and review. Use `--check` in local
hooks or CI for a read-only check that exits with status 1 when derived work is stale.
`knowledge propose` queues a change for owner review. Repeating the exact request returns the
original receipt even if the target has since changed.

Knowledge records belong to the registration that created them. When upgrading a journal from
before registration binding, review the original request files and submit them again with current
references. Unbound records remain in the private SQLite store.

`knowledge drift REQUIREMENT REVISION --store RUN_STATE` checks the current released-fact
consistency gate for one requirement and exits with status 1 when the evidence blocks it.

Use `alveo knowledge index --store STATE` to refresh the private FTS5 index and
`alveo knowledge search "literal words" --store STATE` to return current canonical
references. If you index a selected feature with `--feature`, pass the same option when you
search. Search verifies current scope and artifact bytes before returning a result.

`alveo knowledge generate request.json --output-dir docs/drafts` previews a draft
from exact canonical requirement IDs. Repeat with `--store STATE --approve DIGEST` to write
the reviewed draft into the assigned directory and record its provenance. Public drafts
require a trusted release receipt that authorizes the selected facts.

## Inspect a Workspace task context

Use a registered Workspace and a project with an assigned employee. The owner
chooses the exact documents for one internal preview. For example, in a root
registered as `notes`, prepare `policy.md`, `brief.md`, `task.md` and an optional
`spec.md`. This example creates a request in a new private directory using their
actual byte hashes. Adjust the assignment and names to match your Workspace.

```sh
umask 077
REVIEW=$(mktemp -d)
python3 - "$REVIEW/request.json" <<'PY'
import hashlib, json, pathlib, sys
sources = []
for name in ("policy", "brief", "task", "spec"):
    path = pathlib.Path(name + ".md")
    sources.append(dict(id=name, kind=name, root="notes", path=path.name,
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
request = dict(schema_version=1, workspace="studio", project="app", employee="alex",
               task="export", preset="feature-development", budget=4000, sources=sources)
pathlib.Path(sys.argv[1]).write_text(json.dumps(request))
PY
alveo knowledge context "$REVIEW/request.json" --store "$ALVEO_WORKSPACE_STORE"
```

Check the proposed assignment and every document, then pass the returned
`digest` as `--reviewed DIGEST`. The report lists selected lines, omissions,
duplicates, estimated initial tokens and cache hits. Add `--include-text` to see
the selected text or `--source spec` for one complete approved source. Keep
the output private. The role comes from the assignment. A missing mandatory
document, a conflicting rule or a mandatory core over budget blocks retrieval.

Supported presets are `feature-development`, `security-review`, `technical-writing`,
`marketing-research`, `copywriting` and `pm-status`. Use 4000, 8000 (default)
or 20000 for the budget. The estimate rounds up UTF-8 bytes divided by four for
each selected passage. Each CLI invocation starts cold. A host reusing the
resolver in memory can reuse derived terms after checking live access.

For optional observations, add `--report usage.json` with `schema_version` 1,
the exact `context_sha256` from the report and the assignment runtime as
`adapter`. Optional integer fields include `input_tokens`, `output_tokens`,
`cached_input_tokens`, `cost_usd_micros` and `credits_micros`. ALVEO labels
these values as owner-supplied. Missing values stay unknown. No model is
contacted and this command grants no employee access.

To interpret the [six-preset benchmark](../specs/008-knowledge/evidence/context-benchmark.json),
compare each selected set with the full authorized documents at the same budget.
Check for missing constraints and invalid citations before comparing initial token
estimates. The median is taken over six per-preset reductions. Read counts and local
assembly time measure retrieval overhead. The benchmark makes zero model calls, so
reported cost and provider token savings remain unknown. Reproduce the comparison
with `uv run --locked python tests/acceptance/benchmark_context.py` from the checkout.

## Publish a Workspace dashboard

Select a project and one of its registered Obsidian vaults. To include task
counts, select its registered Spec Kit repository and feature together.
Blocker and decision paths are optional original Markdown notes in the vault.

```sh
alveo knowledge dashboard studio --project app --vault notes --store "$ALVEO_WORKSPACE_STORE" \
  --repository repo --feature specs/001-site --blockers risk.md --decisions decisions.md
```

Check the pages and destination, then repeat with `--approve DIGEST`. Open
`Dashboard.md` inside the returned directory. Links and YAML frontmatter work
without plugins. Unavailable status stays unknown. For refresh, add
`--previous ALVEO-...` with the exact previous directory name before preview
and approval. A changed page stops the refresh. Each new generation has its
own directory. Old versions and any private interrupted `.alveo-*` staging
directories remain for owner inspection. Keep the vault private.

The default audience is internal. With `--audience shared`, omit repository,
feature and note options. Shared pages contain only navigation and unknown
values because no project data is cleared for external disclosure here.
The command never shares or syncs a vault itself.

## Turn an idea into a project brief

This checkout adds interactive authoring after the first Core alpha.
Start in a project directory, even an empty one. No registration, manifest,
Git repository or Spec Kit installation is required.

```sh
alveo brief
```

1. Describe the project in one line. For example, try “A portfolio and
   engineering blog where a scroll-driven timeline connects each project
   to its technical write-up.” For multiline input, prepare a plain UTF-8
   `brief.md` and approve reading it. Keep the idea under 16 KiB. Omit
   secrets, private paths, links, contact details and control characters.
2. Select `openbot` or `codex`. To skip the chooser, run
   `alveo brief --runtime openbot`. Use an isolated [OpenBot Desktop
   agent](client-delivery.md#openbot-desktop) with Local scripts enabled
   and no project access. ALVEO cannot disable the agent's own tools.
   [Codex](client-delivery.md#codex) requires the pinned executable, a
   reviewed boundary and two separately provisioned private login homes,
   one for each ephemeral turn. Enter their absolute paths when prompted.
3. Check the recipient and full message before approving the first send.
   Answer up to five questions in your language. Enter leaves a decision
   open. Use at most 600 characters per answer. Review the second message
   containing your idea, questions and answers before approving it.
   Either send may incur provider charges and retention.
4. Review the proposed scope, suggestions, unresolved questions and
   acceptance criteria. Confirm creation of `brief.md` or, if the original
   exists, `brief.proposed.md`. Nothing is overwritten. Declining a later
   step cannot recall previously approved messages. Review and reconcile
   the proposal yourself before using it for planning. No task is created.

For an ambiguous delivery ALVEO stops without retrying and prints the path
of an empty private `.pending` file under `~/.alveo-briefs`. Check the selected
client's activity first. Keep the marker while the result is uncertain or
another authoring session is active. Only after resolving the outcome, move
that specific marker aside to permit a new session. No conversation is
stored in the marker. A new session starts with the idea again.

## Plan work without a specification provider

In a registered project without a specification provider, write the task in a local
Markdown or text file, such as `change.md`. Choose a private journal directory, then
preview and confirm the same request.

```sh
mkdir -m 700 ../alveo-state
alveo run plan --request change.md --store ../alveo-state
alveo run enqueue --request change.md --store ../alveo-state --approve-plan '<reviewed digest>'
```

Use the digest from the preview after reviewing it. The journal stores the exact file
reference and digest. `run show`, `run check` and `run cancel` work with the resulting run
ID. The plan reports the selected workflow depth and review gates. The receipt is a planned
handoff. Work package admission and agent execution have separate requirements.

If you install approved Skills or Powers using the same `--store`, the request plan
automatically includes their exact versions and the verified lock generation. After an
update, removal or revocation, preview the request again before approving it.

### Assign a request to one employee

If your Workspace already includes this registered Git checkout and employee, run
the following commands from the project. Set `ALVEO_WORKSPACE_STORE` as described in
[Bind a Workspace](#bind-a-workspace), or pass `--workspace-store PATH` on all three
commands. The separate `--store` directory holds the project journal.

```sh
alveo run plan --request change.md --workspace studio --employee alex --store ../alveo-state
alveo run enqueue --request change.md --workspace studio --employee alex \
  --store ../alveo-state --approve-plan '<digest from the assigned plan>'
alveo run check '<run id>' --store ../alveo-state
```

Review the employee revision, role, Skills, runtime and gates in the plan. A change to
any part of the Workspace binding requires a fresh preview, even for an unrelated
project in the same Workspace. If the assignment is withdrawn, the check reports
`blocked`. You can still cancel the plan. Recording a plan leaves execution disabled.

For first use, register the checkout with `alveo setup` before binding it. This example
assumes a project ID of `delivery`, provider `none` and an existing knowledge folder
outside the repository. Save the following as `studio.yaml` beside the checkout.

```yaml
schema_version: 1
workspace_id: studio
policy_revision: local-v1
roots: {notes: knowledge, repo: repository}
employees:
  alex:
    revision: 1.0.0
    role: {namespace: alveo, id: frontend, version: 1.0.0}
    runtimes: [codex]
projects:
  delivery:
    kind: software
    sources: [notes]
    repositories: [repo]
    assignments: {ui: {employee: alex, runtime: codex}}
```

With the private Workspace store configured, preview from the checkout. Use your actual
knowledge directory. Review the full binding before repeating with `--approve DIGEST`.

```sh
alveo workspace bind --config ../studio.yaml --root notes=/path/to/notes --root repo="$PWD"
```

### Prepare a private task brief

After you enqueue an assigned request, use its run ID to preview a Markdown brief
for your own review. The command uses the same Workspace store as the plan. Keep
the private journal directory outside all declared sources and separate from the
Workspace store. Neither store may contain the other.

```sh
alveo run prepare '<run id>' --store ../alveo-state
alveo run prepare '<run id>' --store ../alveo-state --approve '<approval from preview>'
```

The preview shows the assignee, role, runtime, request hash, size, expiry and
destination filename. Check the original request for confidential material before
confirming. Approval writes `task-<sha256>.md` in the journal directory. Open only
that file in your local editor. It contains the request text, expected outputs,
acceptance criteria, role constraints and a JSON manifest for tracing the exact inputs.
No other notes or linked files are copied. The CLI screens the text for common
credential markers, private paths and active content. Screening can miss sensitive
prose and may reject legitimate examples.

The approval and file are valid for 24 hours from preview. Check before use. To
retire the copy and remove the exact approved bytes, use the file's `sha256` value
from the receipt. The request's `source_sha256` identifies a different file.

```sh
alveo run prepare '<run id>' --store ../alveo-state --check '<sha256>'
alveo run prepare '<run id>' --store ../alveo-state --remove '<sha256>'
```

Expiry, cancellation and revoked assignments block validation. The file stays
on disk until removed. Cleanup still works with the original project registration
after cancellation or withdrawal, even without the Workspace store. It retires the
approval first and preserves edited files for manual review. Repeat an interrupted
operation with the same arguments to finish it. A retired approval cannot publish
the file again.

**Keep this copy private.** Do not attach the journal directory to a client or upload
the file. Preparing the brief leaves the run in its planned state and grants no
permissions to a runtime. To exchange a task, use the separate
[manual file workflow](../specs/006-runtimes/evidence/file-exchange.md).
It requires recipient and package approval, stages the reviewed bytes locally
and checks signed worker submissions and independent review. Client access
and external delivery remain separate operator actions.

For Work or Codex, record the actual client, version, account entitlement,
permitted destination and files visible to it. When folder access is authorized,
expose only the dedicated outbox. For file-only access, transfer only the exact
approved packet through an approved channel. If either permission or client
support is missing, keep the packet local. Use a separate inbox for signed
results and verify the independent reviewer before acceptance. A local staging
receipt cannot prove that the client opened or returned a file.

## Review a team recommendation

Use `alveo workflow advise workflow.json --inputs observations.json --json` to compare
ready workers with a sequential route. In the observations set `project.root` to the
absolute registered checkout and optionally supply `project.feature` for Spec Kit.
Include the reviewed component owners, capacity, Skills and runtime availability.
For a single pending agent step with no active work, add `--workspace studio --employee alex`
to check that assignment against the required role, scope and runtime. Model selection
remains unverified. Advice never changes the model.

The advisor compares the same ready steps in series and in parallel. For two independent
steps estimated at 3–5 seconds each and `policy.coordination_seconds` of 2, the estimates
are 6–10 and 5–7 seconds. The estimated saving is at least one second assuming the same
step durations in both routes. Missing estimates or no positive saving keep the sequential
route. The default coordination cost is zero. Set `capacity.remaining_calls` (default 384)
and `capacity.max_iterations` (default 6 per step) to bound proposed calls including retries.

For a multi-worker proposal, inspect its status, then preview your choice. This example
selects only the API step. Repeat `--step` to select more steps.

```sh
alveo workflow decision workflow.json --inputs observations.json --store ../alveo-state
alveo workflow decision workflow.json --inputs observations.json --store ../alveo-state \
  --action partial --step api
```

Repeat the second command with `--approve DIGEST` from the decision preview to record it.
Other choices are `approve-all`, `reject` and `defer`. Only a deferred decision may be
revisited for the same proposal. Recording a choice grants no permissions and starts
no workers.

### Refresh recommendations from the scheduler

Add `--store` to include current scheduler capacity. If a workflow step already
has a scheduled package, add `--bind STEP=PACKAGE` for that step and omit its
progress from the observations file. Repeat the binding for each known package.
For example, with `API_PACKAGE` set to the API package ID, compare the current
recommendation with a previous one.

```sh
alveo workflow advise workflow.json --inputs observations.json --json \
  --store ../alveo-state --bind "api=$API_PACKAGE" > ../alveo-state/first.json
alveo workflow advise workflow.json --inputs observations.json --json \
  --store ../alveo-state --bind "api=$API_PACKAGE" --previous ../alveo-state/first.json
```

The first observation reports attachment and planning. On subsequent checks,
`triggers` explains what changed. A null `proposal` means there is no new
recommendation. Each invocation checks once. Keep the output private because
it includes the project root and selected file references.

Pass the same bindings to `workflow decision` to review this recommendation.
Use `--refresh` on the decision if you observed scheduler capacity without any
bindings. To record a local review request add `--request-review` on its own
without an action or approval. See [journal hooks](journal-hooks.md).
The owner can defer or reject a proposal even in automatic mode. A separate
current grant is required for every additional worker. When a lease changes
capacity, refresh before selecting the next worker. A worker retiring during
execution keeps its resources until cleanup and outstanding effects are settled.

## Plan work from Spec Kit

Use the routing preview to inspect the profile and policy gates for a classification.
The packaged workflow templates and JSON validator expose their dependency order and digest.
See [declarative journal hooks](journal-hooks.md) for owner-reviewed pre-dispatch vetoes
and bounded replay of committed events.

Use `alveo run package request.json --feature specs/001-platform --task T001 --store STATE`
to freeze a task and the declared policy lock, Skill lock, contracts, criteria and limits in a
JSON package. Save the preview and use `alveo run check-package package.json --store STATE`
to recheck its inputs within the same registered workspace and journal. Both commands are
read-only and bind the selected checkout. Lease admission uses the durable scheduler's own
checks in addition to this preview. Optional `obligations` and `unresolved` arrays in
the request each accept up to 32 distinct project-relative document paths. Restart
preserves the references and hashes. Changes to a document or the reviewed registry
generation require a fresh package. A revoked dependency blocks a pending start.

### Choose a task, phase or feature

For one registered project, the following package request assigns two open tasks
in a numbered phase. Substitute your own project files and canonical IDs.
Use one repository with `"root": "."` for a single checkout, or name disjoint
Git checkouts below the project root.

```json
{
  "policy_lock": "controls/policy.json",
  "skill_lock": "controls/skills.json",
  "criteria": ["controls/criteria.md"],
  "resources": ["contract:accounts", "migration:accounts"],
  "budget_units": 1,
  "timeout_seconds": 60,
  "dispatch_bounds": {"time_ms_bound": 60000},
  "workspace": {
    "repositories": [
      {"id": "web", "root": "web", "reads": ["shared.txt"], "writes": ["src/app.py"]},
      {"id": "api", "root": "api", "writes": ["add.py"]}
    ],
    "implementation": {"mode": "phase", "phase": 1, "tasks": ["T001", "T002"]}
  }
}
```

Omit `implementation` to assign only the task given on the command line.
Phase mode selects all open tasks under a heading such as `## Phase 1 — Setup`.
For a whole feature, set `mode` to `feature`, omit `phase` and list every open
task in canonical order. This takes an exclusive lease for the feature.
Use identical resource IDs wherever jobs share a contract, migration,
deployment or code generator. File paths and task IDs also participate in
conflict detection.

```sh
alveo run package request.json --feature specs/001-accounts --task T001 \
  --store ../alveo-state > package.json
alveo run scope package.json --store ../alveo-state
alveo run gaps --feature specs/001-accounts --revision "$REVISION" --store ../alveo-state
```

The first two commands preview the assignment. A trusted coordinator with a live
lease can prepare separate private Git directories for up to eight repositories
and 128 explicitly selected UTF-8 files, at most 1 MiB per file and 4 MiB total.
Dirty inputs remain in the original checkout. The coordinator stages creations,
changes and deletions against exact preimages for review. Keep the scratch
directories private and remove them after review. Execution requires separately
authorized isolation. These commands start no worker and merge no changes.

Use `gaps` after review with the exact 40- or 64-character lowercase revision ID.
This local `project-gap-check` compares canonical `FR-000-000` style identifiers
in `spec.md` and `tasks.md` with current independent reviews at that revision.
Exit code 0 means every requirement has linked, completed and verified tasks.
Exit code 1 indicates gaps, including unlinked tasks. Exit code 2 indicates
invalid inputs or an unavailable check. The report never edits the backlog
or claims native provider convergence.

### Check Superpowers compatibility

```sh
alveo registry superpowers --profile codex-interactive
alveo registry superpowers --profile codex-interactive --feature specs/001-accounts --task T001
```

The first command lists the pinned practice mappings, MIT notice, required tools,
unsupported helpers and policy checks. In a registered AI-DLC project the second
command also shows the canonical Spec Kit targets. Neither command installs a
plugin, activates Skills or creates another plan.

### Inspect decisions and recovery

`alveo audit read --store STATE` reads a bounded page of redacted effect decisions and
receiver outcomes from a registered project. Pass the returned `after_sequence` to continue,
including after a page contains only older or out-of-scope records. The owner view covers
90 days using the sealed decision clock. Earlier events remain available to execution recovery
in the private journal. Record hashes detect inconsistent edits to individual rows. The
operating-system owner controls the database and can rewrite both a record and its hash.

`alveo audit release PLAN.json --store STATE --policy-sha256 "$digest"` checks a
reviewed candidate against the current journal and files. See the
[offline release guide](releases/README.md) for report formats and owner approvals.

`alveo recovery backup RUN_ID --store STATE --destination PACKET` captures the run's
private checkpoint and exact referenced artifacts. Use
`alveo recovery restore PACKET NEW_DIRECTORY --reviewed-digest DIGEST`
to verify and restore an inert snapshot into a new directory. Its report records the tests
needed before the run can resume. Only the trusted coordinator can resume against
the original journal after rechecking the current head, permissions, receiver
evidence, input files, leases and budget. An uncertain delivery stays pending
until the receiver or an authorized independent reviewer confirms its outcome.
Existing editor-owned files remain subject to a reviewed handoff.

```sh
alveo workflow route --config project.yaml --work planned-work --risk standard --json
alveo workflow template spec-driven --json
alveo workflow validate workflow.json --json
```

In a registered Spec Kit project, choose an open task and create a private journal directory
outside the project checkout. The preview binds the task, artifact hashes and journal.

```sh
mkdir -m 700 ../alveo-state
alveo run plan --feature specs/001-accounts --task T001 --store ../alveo-state --json
alveo run enqueue --feature specs/001-accounts --task T001 --store ../alveo-state \
  --approve-plan '<reviewed digest>' --json
alveo run show '<run id>' --store ../alveo-state --json
alveo run check '<run id>' --store ../alveo-state --json
alveo run cancel '<run id>' --store ../alveo-state --json
```

Use the digest shown by the preview after reviewing it. Enqueue records a planned run
in the selected journal. Repeated enqueue preserves the current receipt, including a
cancellation. Check reports whether the frozen inputs and lifecycle route still match
the project. Previously recorded plans without a lifecycle binding remain readable and
require a current preview before admission.
Runtime admission and launch have their own integration and isolation requirements.

## Inspect runtime and registry capabilities

```sh
alveo runtime profiles --json
alveo registry catalog --json
alveo registry skill ./example-skill --json
alveo registry power --root ./example-power --json
```

The runtime inventory reports candidate versions, available evidence and qualification state
without running provider binaries. The catalog contains 14 roles and six team presets.
It also lists the starter Powers with their resource ceilings and resolved permission requests.
See the [starter Power catalog](power-catalog.md).
Skill and Power inspection reads the selected local metadata. Activation requires its own
installation, scope and permission checks.

### Author a local Skill

Create a directory named `example-skill`. Save this as `example-skill/SKILL.md`.

```markdown
---
name: example-skill
description: Check a proposed change against the approved requirements.
license: Apache-2.0
---
List each affected requirement, its supporting test and any unresolved evidence.
Ask the owner about missing references before making changes.
```

Run `alveo registry skill ./example-skill --json` and review the metadata.
Keep the directory and Skill names identical. Include any referenced resources,
their hashes, exact version, origin and license notice in the reviewed package.
Use [bundle intake](bundle-intake.md) to check trust before installation.
Read [journal hooks](journal-hooks.md) for declarative policy examples and
[runtime adapters](runtime-adapters.md) for a plugin example. The
[starter catalog](power-catalog.md) uses Apache-2.0 for ALVEO material.
The bundled Superpowers procedures preserve the [upstream MIT notice](../src/alveo/registry/superpowers_assets/LICENSE).

### Preview a role or team proposal

```sh
alveo registry author preview draft.json --root .
```

The preview resolves exact parent revisions, checks inherited restrictions, and reports missing
host capabilities. Use `--catalog` to select an owner-reviewed local pin file and repeat
`--capability` to report available host capabilities. The same compiler accepts agent-generated
declarations. Preview grants no permissions.

### Inspect or stage a locked registry bundle

Use the `registry` install extra for Ed25519 verification (`uv tool install '.[registry]'`
from a checkout). An owner-provisioned trust document pins the exact bundle lock and any
dependency provenance. A signed lock also needs the trusted public key and the detached
signature over the raw lock bytes. See the [bundle intake format](bundle-intake.md).

```sh
mkdir -m 700 registry-stage
alveo registry bundle bundle.tar --lock bundle.lock.json --trust trust.json \
  --signature bundle.sig --stage registry-stage/reviewed-package
```

Review the file inventory and digest before repeating the command with `--approve-plan`.
Staging writes regular files with owner-only permissions and leaves package activation to
the registry and runtime policy.

Preview a package's exact scoped Skill and Power lock changes.

```sh
alveo registry locks install bundle.tar --lock bundle.lock.json \
  --trust trust.json --signature bundle.sig --store REGISTRY_STATE
```

Repeat with `--approve` and the preview digest to publish both lock files as one reviewed
generation. See `registry locks --help` for inspection, removal, rollback and revocation.

To search a catalog from a publisher you trust, obtain its exact SHA-256 through your
reviewed distribution channel. The catalog names each package's kind, version, archive,
lock and detached signature. Select the catalog's audience using the registered project.
Keep the trust policy for the selected package under the owner's control.

```sh
alveo registry locks catalog catalog.json --catalog-sha256 "$CATALOG_SHA256" \
  --query review --store REGISTRY_STATE
alveo registry locks install-from-catalog catalog.json skill studio review 1.0.0 \
  --catalog-sha256 "$CATALOG_SHA256" --trust trust.json --store REGISTRY_STATE
```

For a local Git release, add `--git-tree "$REVIEWED_TREE"` to the install command.
Use the exact tree of the reviewed commit. Place the catalog at the checkout root and
track the catalog, archive, lock and signature as regular files. ALVEO supports ordinary
SHA-1 Git checkouts with a version 2 or 3 index. It verifies the tree and selected files
offline. The preview shows additions, before/after pins for updates, removals and digest
revocations. Repeat the command with the approved digest to commit the change.

Use `alveo registry powers validate request.json` for a custom Power proposal. The
`package` command previews or stages the exact tar and lock bytes with their reviewed notices.
`inspect` and `test` check independent trust and the static capability inventory. `sign` verifies
a detached Ed25519 signature made by an external signer. `register` uses the scoped lock workflow.

Use `alveo registry portable context --store REGISTRY_STATE` to obtain the sharing
grant schema. An export requires an exact owner grant for the target registration. Import
requires the origin's detached signature and a separate destination grant. Use
`registry portable export --help` and `registry portable import --help` to review their
inputs. An imported definition remains inert until separately authorized.

## Run a private finance ledger

Register a project with `kind: standalone` using the setup preview above. The default profile
uses one local finance worker, direct execution and no provider runtime. Create a separate
owner-private directory with `mkdir -m 700 ../finance-state`.

Save an income or expense as `expense.json`. Use a stable source reference, an ISO calendar date
and a positive integer in the currency's minor unit.

```json
{
  "source_ref": "invoice-42",
  "date": "2026-12-10",
  "account": "cash",
  "currency": "USD",
  "amount_minor": 425,
  "direction": "expense"
}
```

```sh
alveo solo record expense.json --store ../finance-state --idempotency-key invoice-42 --json
alveo solo monthly 2026-12 USD --store ../finance-state --json
alveo solo reconcile --store ../finance-state --json
alveo solo export-csv --store ../finance-state > ledger.csv
alveo solo import-csv ledger.csv --store ../finance-state --json
```

Copy the reviewed preview digest into `--approve` to apply a CSV import or a transfer
between ledger accounts. Forecast JSON uses a `forecasts` array of explicit entries and
can be supplied to `solo monthly --forecast`. Report scheduling supports `solo schedule set`,
`show`, `pause`, `resume` and owner-triggered `tick`. A daily schedule uses an IANA time zone
and reports the previous local calendar month when due. It records forward clock gaps and
quiet hours and uses the earlier instant for repeated times.
`solo schedule run` starts a finite foreground runner. `solo schedule show` reports whether
that runner holds the schedule lock, and `solo schedule receipt` reads a committed result.
For several reports with reconciliation, use `solo plan-execute` with a JSON request
that lists report periods and currencies and sets explicit step and ledger event limits.

## Use the local API and protocol clients

The optional Sidecar exposes scoped HTTP, journal events and AG-UI review over
loopback. An optional MCP stdio server reads project context, produces bootstrap
previews and can record one explicitly pinned decision. [Set up the Sidecar and MCP](sidecar.md)

The OpenBot package commands verify the pinned CopilotKit source checkout and inspect a
local package or preview a new bot declaration. [OpenBot integration](openbot-integration.md)
