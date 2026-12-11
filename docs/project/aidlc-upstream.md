# AI-DLC and agent workforce upstream audit

Reviewed on 2026-12-11. The source checkouts and tagged release objects were inspected read-only.
This audit establishes candidate integration surfaces. Upstream executables and the cloud
sample were not run against ALVEO. The [reuse decision](adr.md#adr-008--ai-dlc-profile-and-upstream-reuse)
owns product choices. Requirements and implementation progress belong in the feature folders.

| Source | Release baseline | Additional inspected revision | License |
|---|---|---|---|
| AWS Labs AI-DLC Workflows | [2.12.0](https://github.com/awslabs/aidlc-workflows/releases/tag/v2.12.0), `a278ff752ef08068e491adaebd191767e4e203d9` | `802bd30dd53035af49804141400d962788279f1a` | [MIT-0](https://github.com/awslabs/aidlc-workflows/blob/a278ff752ef08068e491adaebd191767e4e203d9/LICENSE) |
| AWS Samples Collaborative AI-DLC | [2.5.1](https://github.com/aws-samples/sample-collaborative-ai-dlc/releases/tag/v2.5.1), `21f0d7d565c9577a5d2e2d420fa0f2a4a0aa1891` | `f7882db7691fca3e3cf5ee90dcaa1f869e5886a0` | [MIT-0](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/21f0d7d565c9577a5d2e2d420fa0f2a4a0aa1891/LICENSE) |
| GitHub Spec Kit | [1.5.0](https://github.com/github/spec-kit/releases/tag/v1.5.0), `5e688358d1b016b4ea9ff0c06d463e0a526bdecf` | Same as baseline, CLI installed and probed locally | [MIT](https://github.com/github/spec-kit/blob/v1.5.0/LICENSE) |
| Superpowers | [7.0.2](https://github.com/obra/superpowers/releases/tag/v7.0.2), `22f0b463e7a5e579904dd6211a520321035526f7` | Same as baseline. Local plugin cache 7.0.1 | [MIT](https://github.com/obra/superpowers/blob/v7.0.2/LICENSE) |

## AWS Labs AI-DLC Workflows

**Architecture and data model.** The TypeScript/Bun project generates native distributions for
different harnesses and a compiled standalone binary. The repository-level npm package is private
development tooling. Stage Markdown frontmatter defines stable stage slugs, phases, personas,
consumed/produced artifact kinds, dependencies, gate modes, reviewers and Sensors. The engine
compiles workflow scope, rules and Sensors into a graph. The conductor follows structured
orchestration directives; the host and model perform the stage work. The native phases are
Initialization, Ideation, Inception, Construction and Operation, with adaptive scope depth.
[Build package](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/package.json) ·
[Stage format](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/reference/15-stage-definition.md) ·
[Stage schema source](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/tools/aidlc-stage-schema.ts) ·
[Orchestrator](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/reference/03-orchestrator.md)

**State and teams.** The native record belongs to a workspace space and intent. Its
`aidlc-state.md` tracks stage outcomes and gate settings. Stage deliverables, verification
receipts and append-oriented per-host/checkout audit shards live nearby. The derived runtime
graph reconstructs execution from evidence and diaries. State and audit have separate writes and
recovery semantics. Construction supports scoped parallel Bolts, units, ownership and team
handoff; graph and unit state identify branches and stage attempts. Source audit confirms
mechanisms, with live concurrency and security evidence reserved for qualification.
[Artifact reference](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/guide/14-artifacts-reference.md) ·
[State machine](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/reference/12-state-machine.md) ·
[Runtime graph compiler](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/tools/aidlc-runtime.ts)

**Extensibility and runtimes.** Native plugins can supply stages, rules, commands, Sensors and
workflow shapes. The documented CLI includes `aidlc plugin validate ... --json` and
`aidlc plugin test ... --install <project-root>`, which composes into a copy. The native
runtime offers status and read/summary operations. Supported harness projections include Claude
Code, Codex CLI, Kiro IDE and CLI variants, Cursor, OpenCode and Copilot. The pinned release
requires Codex CLI at least 0.145.0 and project hook trust. The 0.46.0 CLI found in this
workspace does not meet that documented minimum. Hook visibility and sandbox guarantees vary.
[Install and runtime matrix](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/README.md#pick-your-harness) ·
[Codex guide](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/guide/harnesses/codex-cli.md) ·
[CLI operations](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/guide/12-cli-commands.md) ·
[Plugin validation source](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/tools/aidlc-plugin-validate.ts) ·
[Plugin composition](https://github.com/awslabs/aidlc-workflows/blob/802bd30dd53035af49804141400d962788279f1a/docs/reference/18-plugin-mechanism.md)

The native binary does not require the Bun runtime. The manual-copy channel requires Bun.
Pin the machine release and workspace distribution together. The release format contains binary,
runtime files, lengths/checksums and attestation data. Project pinning, machine updates and
rollback are distinct native CLI operations. A subsequent project open can refresh managed
files; include that in a separately authorized dry-run/apply scope. [Distribution lifecycle](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/guide/18-install-and-lifecycle.md)

**Learning Loop and checks.** The host surfaces durable user corrections at an approval gate.
The person picks project, team or discard. The tool deterministically validates and persists
selected practices (or a proposed Sensor binding) and records provenance. The prose conflict
check uses an LLM. The writer does not independently enforce that judgment, and already selected
rule files may be reread within the same run. This supports local practice capture. It does not
provide immutable package promotion, independent skill evaluation or cross-project disclosure
authority. The native Sensor CLI returns a structured outcome and may exit zero when a check
failed or failed to run. Check the verdict and output digest as well as process status.
[Learning Loop](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/guide/09-rules-and-the-learning-loop.md) ·
[Learning tool source](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/core/tools/aidlc-learnings.ts) ·
[Sensor contract](https://github.com/awslabs/aidlc-workflows/blob/v2.12.0/docs/reference/07-sensor-system.md)

**Reuse.** Pin the release's methodology definitions, stage IDs and compatible deterministic
validators by digest. Evaluate actual Sensor and plugin interfaces against real fixtures.
Use the upstream executable directly for a qualified AI-DLC-owned intent profile or bounded
helper tasks. In Spec Kit profiles, bind selected checks and stage meaning to canonical
artifact refs. Use isolated scratch inputs where upstream helpers require a native workspace
shape. Native `persist` and stage progression remain with the native owner. Import only
authorized source-labeled correction/evidence refs into Evolution.

## AWS Samples Collaborative AI-DLC

**Architecture and state.** An early-preview deployable AWS sample with a browser SPA, AWS
durable Lambda orchestration and a Bedrock AgentCore container. DynamoDB stores process records
and callbacks on an execution. Neptune stores authoritative authored artifacts in the sample
and graph/traceability relationships. S3 holds blobs and methodology content. Cognito and
scoped authorization guard API and realtime access. Deployments can add Yjs/ECS coordination.
Its v2 workflow compiler resolves pinned releases and composes phase/unit/stage instances,
including work per unit versus shared work, review placement, re-entry and support sessions.
[Architecture](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/v2.5.1/docs/concepts/architecture.md) ·
[Execution plan source](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/shared/v2-execution-plan.js) ·
[Data model](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/docs/concepts/data-model.md) ·
[Checkpoint record](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/shared/workflow-checkpoint.js)

**Runtime and learning.** The planned/stage-driven runtime has headless drivers for Kiro,
Claude Code, OpenCode and Codex. The source defines a narrower Claude-only native engine path.
Cloud IAM, scoped broker policy and microVM confinement are assumptions of the sample's actual
driver execution, so its driver flags cannot be transplanted into a local worker. A human
learning passed through a stage gate lands in project-learnings graph scope, with a stable
content and stage-derived identity. That is a project rule capture channel. ALVEO
evaluates and promotes cross-project competence through Evolution.
[Runtime driver source](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/agentcore/cli/drivers.js) ·
[Native compatibility](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/shared/v2-process-keys.js#L240-L246) ·
[Learning handler](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/agentcore/commands/record-learning.js)

**Reuse.** Use native workspace exports as a proposed read-only migration input. Verify the
exact methodology release, custom stage/Sensor closure and scopes before importing references.
Some exports use an official base distribution when the custom distribution is missing.
That can omit custom controls and requires remediation or explicit assisted migration.
Stable contract fixtures and isolated helper logic are candidates for reuse. Focus on the
workflow topology compiler, bounded checkpoint format, gate-receipt preconditions and
aggregation of verified versus omitted units. Reuse an isolated helper only if the release and
interface can be pinned with a small dependency closure and a parity fixture. Keep cloud
deployment, Neptune records, credentials, lifecycle ownership and private Lambda imports outside
the portable core. A deployed sample integration would be a separate owner-approved project.
[Export contract](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/docs/using-the-platform/exporting-workspaces.md) ·
[Export source fallback](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/intents/native-export-source.js) ·
[Gate preconditions](https://github.com/aws-samples/sample-collaborative-ai-dlc/blob/f7882db7691fca3e3cf5ee90dcaa1f869e5886a0/lambda/shared/gate-preconditions.js)

## GitHub Spec Kit

**Authority and execution.** Spec Kit's files hold constitution, approved spec, plans,
contracts and task checkboxes; integration manifests and per-checkout feature pointers
bind commands to those files. Native workflow YAML supports control flow, attached inputs,
adapters and persisted checkpoints. The bundled workflow has a narrower delivery scope than the
new product lifecycle. Its review verdict parameters carry user choices only through a
separate verified authority path. Run state, bound inputs, workflow snapshot and JSONL log
live under `.specify/workflows/runs/{run_id}/`. The MCP server exposes version, artifact and
installed workflow discovery. In v1.5.0 its generic command allowlist is `version` and does
not perform workflow execution.
[Workflow API](https://github.com/github/spec-kit/blob/v1.5.0/docs/workflows/api.md) ·
[Bundled workflow](https://github.com/github/spec-kit/blob/v1.5.0/workflows/speckit/workflow.yml) ·
[MCP reference](https://github.com/github/spec-kit/blob/v1.5.0/docs/overview/mcp.md) ·
[MCP command catalog source](https://github.com/github/spec-kit/blob/v1.5.0/src/specify_cli/mcp_server/catalog.py)

**Reuse.** Invoke the pinned CLI for real installation, workflow validation/definition/
run/status/resume, and platform-specific integration discovery. Invoke stage skills through
the active supported host. Prefer Spec Kit's workflow engine for full subflows when
checkpoints and privilege stay with that engine for the child invocation and its documented
control model satisfies required gates. ALVEO owns the parent action, scopes and
receipts. If the subflow cannot enforce the boundary, use separately scoped native stage
invocations. Use official extension packages, workflow steps or overlays for the opt-in
bridge rather than copying CLI source or directly importing private Python internals.
[Extensions](https://github.com/github/spec-kit/blob/v1.5.0/docs/extensions/developing.md) ·
[Workflow steps](https://github.com/github/spec-kit/blob/v1.5.0/docs/workflow-steps/developing.md) ·
[Overlay model](https://github.com/github/spec-kit/blob/v1.5.0/docs/workflows/api.md#state-and-configuration-locations)

## Superpowers

**Workflow and runtime model.** MIT skills are shared across harnesses. Host-specific native
manifests, startup mechanisms and mappings supply skills and developer tool access.
Claude can inject bootstrap via its session-start hook. Codex loads plugin skills directly.
A runtime may lack delegation or another required callable tool. Subagent-driven development
uses brief and review helpers and an ignored, plan-scoped scratch workspace. Its progress
ledger exists for implementation recovery, and a fresh review compares a Git range against
the plan. It does not serve as a project scheduler, permission policy or learning registry.
[Porting guide](https://github.com/obra/superpowers/blob/v7.0.2/docs/porting-to-a-new-harness.md) ·
[Codex manifest](https://github.com/obra/superpowers/blob/v7.0.2/.codex-plugin/plugin.json) ·
[Work area helper](https://github.com/obra/superpowers/blob/v7.0.2/skills/subagent-driven-development/scripts/sdd-workspace) ·
[Skill guide](https://github.com/obra/superpowers/blob/v7.0.2/skills/subagent-driven-development/SKILL.md)

**Reuse.** Consume the released Skills and compatible helper scripts unchanged through a pinned
native capability or locked Skill bundle, retaining license notices. Point clarification,
planning, testing and review at the existing canonical artifacts. Default Superpowers
brainstorming/writing-plans paths and the plan-shaped brief extractor require adaptation
at the bridge boundary or manual use on Spec Kit input. Short-lived implementation logs
can carry refs and recovery state. They have no authority over canonical checkboxes,
approvals, project policy or promotion.
[Writing plans](https://github.com/obra/superpowers/blob/v7.0.2/skills/writing-plans/SKILL.md) ·
[Task brief source](https://github.com/obra/superpowers/blob/v7.0.2/skills/subagent-driven-development/scripts/task-brief) ·
[Verification skill](https://github.com/obra/superpowers/blob/v7.0.2/skills/verification-before-completion/SKILL.md)

## Reuse boundary comparison

| Approach | Advantages | Boundary that determines the choice |
|---|---|---|
| Delegate every software lifecycle to AWS native workflows | Reuses existing CLI, workflow rules, orchestration, reports and Learning Loop in one system | Native writes its own deliverables and progress canon. Reserve for a separately selected native owner only. |
| Embed the Collaborative AI-DLC service | Full human UI, remote sessions and collaborative progress | AWS deployment, credentials and its authored document graph conflict with portable local default and Spec Kit authority. Reuse import contracts and suitable components. |
| Compose official adapters with versioned ArtifactRefs | Reuses frameworks in their supported scopes and retains official commands and verified state | Requires a narrow bridge for stage mapping, owner selection, evidence normalization and independent Evolution. Selected approach. |

All imported content remains untrusted until validated and explicitly authorized. Keep native
plugin activation, executable checks and workflow calls behind the existing security policy.
The project records exactly which helper, framework release and host version produced an
outcome. Unsupported combinations remain visible and do not silently substitute custom behavior
under an upstream name.
