# ALVEO

**English** · [Русский](README.ru.md)

ALVEO stands for Agent Lifecycle, Verification, Evolution, and Orchestration. It is a
portable AI-DLC and agent workforce framework. The local CLI discovers
projects, registers them from validated manifests, plans work from Spec Kit and operates
a private standalone finance ledger.

## Current development snapshot

ALVEO is at `0.1.0.dev0`. The CLI is installable from a checkout or a built wheel.
The following paths have local verification evidence.

| Area | Available today |
|---|---|
| Project setup | Read-only discovery, resumable setup wizards, shared manifest validation, reviewed registration, export and detach. |
| Spec Kit and AI-DLC | Read canonical requirements and tasks in place, inspect AI-DLC stages, validate workflow templates, and plan, enqueue or cancel runs in a private journal. |
| Agents, teams and Powers | Preview reusable definitions and review exact dependencies. Stage or verify Skill and Power bundles, including detached signatures and scoped lock changes. |
| Knowledge and Evolution | Search current project sources, check draft provenance and collect authorized Learning Loop receipts through an owner-driven command. |
| Standalone finance | Record and reconcile transactions, import and export CSV, generate monthly reports and run bounded report schedules. |
| Local protocols | Optional authenticated HTTP and AG-UI observation on loopback, plus MCP stdio tools for project context and bootstrap previews. |

Qualified end-to-end execution with Codex, Claude Code and a live CopilotKit/OpenBot deployment
remains open. Automatic workflow dispatch and Evolution triggers, production release gates and
the full platform verification matrix are still in progress. See the [canonical project
backlog](docs/project/index.md#backlog-and-dependency-graph) and [local verification
evidence](specs/011-release/evidence/alveo-identity.md).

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

Use `uv tool uninstall alveo-cli` to remove the command. Project registrations and
owner-provisioned journals are stored separately and remain yours to back up.

## Preview a project manifest

`alveo setup --dry-run` opens the interactive setup wizard. Enter accepts the suggested
answer, `back` revisits a question, and `skip` selects its default. To retain accepted answers
across interruptions, pass `--session NEW_DIRECTORY` inside an owner-private parent. Continue with
`--resume DIRECTORY` or reopen the answers with `--resume DIRECTORY --revise`. A completed session
also works with `--non-interactive --resume DIRECTORY` and the same reviewed plan digest.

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

Use `alveo skills authority-context --store STATE` to obtain the schema and binding for
the private `promotion-authority.json` in that journal directory. The authority pins an exact
Skill or Power version, its evaluation baseline, and separate Ed25519 keys for the reviewer,
grader, human approver, and release service. With the optional `registry` install extra,
`skills preview` emits the bytes for signing and `skills apply` verifies the 64-byte detached
signature. Use `skills inspect` to check the private release or withdrawal status.

## Move or detach a project registration

```sh
alveo export --root ./existing > project.bundle.json
alveo import project.bundle.json --root ./destination --dry-run
alveo detach --root ./existing --dry-run
```

Pass the digest from an import or detach preview to the same command with `--approve-plan`.
The portable bundle contains configuration and the selected provider. It omits runtime
credential references, the local project description, execution state and project files.
The destination supplies its own canonical documents and credentials.

Detach moves the active registration to a private archive in `.alveo` and preserves
the checkout. To restore it, copy the archive filename and SHA-256 from the detach report.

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
```

The profile lists pinned AI-DLC stage metadata, routing dependencies, required skip evidence
and the ALVEO Evolution phase.
Project context reads the selected Spec Kit files in place and returns their relative paths
and SHA-256 digests. Workflow execution and Evolution promotion are tracked in the canonical
backlog.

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

## Plan work from Spec Kit

Use the routing preview to inspect the profile and policy gates for a classification.
The packaged workflow templates and JSON validator expose their dependency order and digest.
See [declarative journal hooks](docs/journal-hooks.md) for owner-reviewed pre-dispatch vetoes
and bounded replay of committed events.

`alveo workflow advise workflow.json --inputs observations.json --json` returns worker
recommendations and a sequential alternative. In the observations, set `project.root` to an
absolute registered path and optionally supply `project.feature` to bind the advice to exact
canonical references. Capacity, runtime availability and component owners come from the
reviewed observation file.

Use `alveo run package request.json --feature specs/001-platform --task T001 --store STATE`
to freeze a task and the declared policy lock, Skill lock, contracts, criteria and limits in a
JSON package. Save the preview and use `alveo run check-package package.json --store STATE`
to recheck its inputs within the same registered workspace and journal. Both commands are
read-only and bind the selected checkout. Lease admission uses the durable scheduler's own
checks in addition to this preview.

`alveo audit read --store STATE` reads a bounded page of redacted effect decisions and
receiver outcomes from a registered project. Pass the returned `after_sequence` to continue,
including after a page contains only older or out-of-scope records. The owner view covers
90 days using the sealed decision clock. Earlier events remain available to execution recovery
in the private journal. Record hashes detect inconsistent edits to individual rows. The
operating-system owner controls the database and can rewrite both a record and its hash.

`alveo recovery backup RUN_ID --store STATE --destination PACKET` captures the run's
private checkpoint and exact referenced artifacts. Use
`alveo recovery restore PACKET NEW_DIRECTORY --reviewed-digest DIGEST`
to verify and restore an inert snapshot into a new directory. Its report records the tests
needed before the run can resume.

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
See the [starter Power catalog](docs/power-catalog.md).
Skill and Power inspection reads the selected local metadata. Activation requires its own
installation, scope and permission checks.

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
signature over the raw lock bytes. See the [bundle intake format](docs/bundle-intake.md).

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

The optional Sidecar exposes scoped HTTP, journal events and AG-UI run observation over
loopback. An optional MCP stdio server reads the same project context and produces bootstrap
previews. [Set up the Sidecar and MCP](docs/sidecar.md)

The OpenBot package commands verify the pinned CopilotKit source checkout and inspect a
local package or preview a new bot declaration. [OpenBot integration](docs/openbot-integration.md)

## Development

```sh
uv sync --locked --extra sidecar --extra mcp
uv run --locked --extra sidecar --extra mcp ruff check src tests scripts
uv run --locked --extra sidecar --extra mcp mypy
uv run --locked --extra sidecar --extra mcp pytest
```

Run `sh scripts/check_distribution.sh dist` after syncing a fresh, compatible environment.
It builds the wheel and sdist, exports the dependency SBOM, checksums the files and installs
both distributions in separate uv tool environments. Use an empty output directory.
The tests and build run offline after dependency sync. Clean tool installation can
fetch package-index metadata for the locked versions.

See the [development toolchain](.specify/tooling/README.md) for the pinned Spec Kit setup
and [CONTRIBUTING.md](CONTRIBUTING.md) to contribute. ALVEO is licensed under
[Apache-2.0](LICENSE). The repository includes [Spec Kit's upstream MIT notice](.specify/LICENSE.upstream)
and an [integration audit](docs/project/integrations.md) for upstream components.
See [SECURITY.md](SECURITY.md) for private vulnerability reporting.
