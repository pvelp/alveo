# ALVEO

**English** · [Русский](README.ru.md)

ALVEO is a local toolkit for building software products with AI agents. It connects a product
repository, its requirements and tasks, and the roles and tools available to agents. Developers
can review the scope of a task and the permissions it needs before any work starts.

The name stands for **Agent Lifecycle, Verification, Evolution, and Orchestration**.
The software workflow uses Spec Kit for requirements and tasks and AI-DLC for delivery stages.

## What works today

- **Project setup and context.** Connect an existing repository and read its requirements,
  tasks and project documents. Spec Kit files stay where the team already maintains them.
- **Workspaces.** Group projects, knowledge folders and Git repositories in a local Workspace. Assign one versioned employee to several projects, select a runtime per assignment and move the reviewed configuration to another machine. [Workspace setup](docs/cli-guide.md#bind-a-workspace)
- **Vault discovery.** Find Obsidian Vaults under the folders you select. The scan stops before opening notes. [CLI example](docs/cli-guide.md#find-an-existing-obsidian-vault)
- **Task handoff.** Preview and queue a Spec Kit task or a local request file. ALVEO records
  the reviewed source versions, checks for stale inputs and supports cancellation.
  Spec Kit tasks can also be frozen into scoped work packages.
- **Codex and OpenBot Desktop on macOS.** Check installed clients with
  `alveo runtime clients`. Ask one client for a Python patch, run its tests
  offline in Docker and have the other client review the tested changes.
  You choose the files and approve each step. [Setup and example](docs/client-delivery.md#review-a-python-change)
- **Roles, teams and tools.** Draft roles and teams, inspect dependencies and requested permissions,
  and package reusable Skills and Powers. A Skill describes a repeatable procedure. A Power groups
  capabilities and declares the permissions they need. [Starter Power catalog](docs/power-catalog.md)
- **Project knowledge and learning.** Search project sources, trace drafts back to their sources,
  and bring approved experience records into Evolution for review. Preview
  [task context and estimated tokens](docs/cli-guide.md#inspect-a-workspace-task-context)
  or generate a [Markdown dashboard](docs/cli-guide.md#publish-a-workspace-dashboard).
- **Local integrations.** Read project context and preview setup from MCP clients. Observe runs
  and review plans over local HTTP or AG-UI. [Local API and MCP](docs/sidecar.md)

## How ALVEO works with agents

```mermaid
flowchart TD
    TEAM["Developer or product team"] --> REPO["Product repository: code, requirements and tasks"]
    REPO --> ALVEO["ALVEO: project context and work package"]
    CATALOG["Roles, Skills and Powers"] --> ALVEO
    ALVEO --> JOURNAL["Human approval and local run journal"]
    JOURNAL -.-> AGENTS["Isolated agents: implementation, tests and review"]
    AGENTS -.-> RESULT["Changes and verification evidence"]
    RESULT -.-> REVIEW["Maintainer review and acceptance"]
    REVIEW -.-> REPO
    RESULT -.-> LEARN["Evolution: evaluate improvements"]
    LEARN -.-> CATALOG

    classDef coordination fill:#5145B8,stroke:#8679ED,stroke-width:2px,color:#FFFFFF
    classDef approval fill:#FFE6AB,stroke:#AA670C,stroke-width:2px,color:#5F3300
    classDef project fill:#CFE6FF,stroke:#3673C2,stroke-width:2px,color:#12345C
    classDef execution fill:#BCF1F6,stroke:#147E94,stroke-width:2px,color:#074451
    classDef evidence fill:#C3F4D9,stroke:#208559,stroke-width:2px,color:#07442D
    classDef learning fill:#FBD7EA,stroke:#B34A84,stroke-width:2px,color:#661744
    class ALVEO coordination
    class TEAM,JOURNAL,REVIEW approval
    class REPO project
    class AGENTS execution
    class RESULT evidence
    class CATALOG,LEARN learning
```

Dotted arrows show the end-to-end automation still in development. In the current preview,
developers can prepare the handoff, review the scope and record an approved task in the local journal.

## How an agent team is structured

The `software-engineering` template gives a product feature a lead, implementation roles,
specialists and a separate reviewer. The diagram shows who does what.

```mermaid
flowchart TD
    OWNER["Maintainer · sets scope and accepts the work"] --> LEAD["Lead · breaks down the work and coordinates the team"]
    LEAD --> DESIGN["Analyst and architect · clarify requirements and design"]
    LEAD --> WORK["Backend and frontend engineers · implement the feature"]
    LEAD --> SUPPORT["QA, AppSec, DevOps and technical writer · contribute checks and documentation"]
    DESIGN --> WORK
    WORK --> REVIEW["Independent reviewer · checks changes and evidence"]
    SUPPORT --> REVIEW
    REVIEW -->|Changes requested| LEAD
    REVIEW -->|Ready for acceptance| OWNER

    classDef coordination fill:#5145B8,stroke:#8679ED,stroke-width:2px,color:#FFFFFF
    classDef approval fill:#FFE6AB,stroke:#AA670C,stroke-width:2px,color:#5F3300
    classDef execution fill:#BCF1F6,stroke:#147E94,stroke-width:2px,color:#074451
    classDef verification fill:#C3F4D9,stroke:#208559,stroke-width:2px,color:#07442D
    class LEAD coordination
    class OWNER approval
    class DESIGN,WORK,SUPPORT execution
    class REVIEW verification
```

The design draws on Anthropic's **orchestrator-workers** and **evaluator-optimizer** patterns.
The lead delegates work, and a separate reviewer can send it back for changes. You can define
and preview teams today. Automated team execution is on the roadmap.
[Anthropic's workflow patterns](https://www.anthropic.com/engineering/building-effective-agents)

### Team options

- **Solo (`solo`)** — one agent with human review.
- **Fixed (`fixed`)** — a predefined set of roles for a repeatable workflow.
- **Elastic (`elastic`)** — a team definition that allows its size to vary within configured limits.

Built-in templates for building a product include these teams.

| Template | Mode | Use it for |
| --- | --- | --- |
| `software-engineering` | Elastic | Deliver a feature across backend and frontend with specialist support and independent review. |
| `secure-engineering` | Fixed | Implement changes with architecture and QA support and a dedicated AppSec reviewer. |
| `security-research` | Fixed | Assess your product's security and independently review the findings. |
| `business-product-research` | Fixed | Research a product decision and review the evidence behind it. |
| `content-production` | Fixed | Write and review product documentation or release content. |

Run `alveo registry catalog --json` to inspect the available templates and their roles.

## Capability matrix

| Workflow | Available in this preview | Requires separate verification |
| --- | --- | --- |
| Local projects | Setup, Workspace bindings, portable employee assignments and rollback | Your own data migration and recovery plan |
| Delivery | Task planning, file exchange and one approved text delivery | Live account access and supervised project execution |
| Runtime adapters | Offline inspection, qualification reports and protocol tests | Authenticated Codex and Claude sessions with enforced isolation |
| Integrations | Optional local HTTP, MCP and AG-UI interfaces | A deployed OpenBot round trip and its account permissions |
| Distribution | Local uv installation and verification scripts | Release approval and results for every supported platform |

## Roadmap

- [ ] Verify reviewed task exchange with authorized ChatGPT Work clients.
- [ ] Run approved tasks in isolated Codex and Claude Code sessions with cancellation and resume.
- [ ] Coordinate agents across dependent tasks with separate workspaces, permissions and budgets.
- [ ] Bring back code changes, test results and review evidence so maintainers can accept the work
  and update its status in the source task list.
- [ ] Use Evolution to evaluate and approve improvements to Skills and Powers for reuse across projects.

## Install

The default install gives you ALVEO Core. Its [release checks](docs/releases/README.md#core-releases)
cover macOS ARM64 and Linux ARM64 and x86_64. Managed Codex, Claude Code,
OpenBot and WSL2 each need separate evidence.

You need Git and uv. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```sh
git clone https://github.com/pvelp/alveo.git
cd alveo
uv tool install .
alveo --version
```

The examples run locally without Docker or a provider account. Commands that use a journal
require a compatible SQLite build. Check yours with `alveo doctor --json`.
[Installation details](docs/cli-guide.md#install-from-a-local-checkout)

## Example 1 · Set up a software project

The first panel of `alveo --help` shows the everyday commands.

```text
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ doctor        Check the local environment without launching runtimes.        │
│ status        Report registration state for the requested project root.      │
│ setup         Preview or apply a registration from a wizard or validated     │
│               manifest.                                                      │
│ project       Inspect canonical project context.                             │
│ run           Prepare and inspect local run plans.                           │
╰──────────────────────────────────────────────────────────────────────────────╯
```

In your product repository, preview setup without writing a registration.

```sh
alveo setup --dry-run --json
```

Choose `software`, name the project and enter `starter` at the specification provider
prompt. ALVEO keeps the existing provider when it finds one, or sets up the project without
a provider when the project has no registration or specification artifacts. Review the
proposed team and registration. Run `alveo setup` with the same answers and check
the current plan before confirming.
You can select a provider explicitly before choosing the starter team.

Use `alveo setup --advanced` to choose a runtime mode and set limits on steps, tokens,
cost and time per attempt.

To connect a shared knowledge folder, [configure a private Workspace store](docs/cli-guide.md#bind-a-workspace)
and run `alveo setup --workspace studio`. Choose a runtime to add the ten starter roles
or choose `none` to skip team setup. Check the folders with `alveo workspace list`.

For a project without a specification provider, prepare a run from a file such as
`change.md`. [Plan work from a local request](docs/cli-guide.md#plan-work-without-a-specification-provider)
or [select an assigned employee](docs/cli-guide.md#assign-a-request-to-one-employee) for the plan.
After approval, [prepare a private Markdown brief](docs/cli-guide.md#prepare-a-private-task-brief)
to review the objective, expected outputs and acceptance criteria.
For a [manual handoff](specs/006-runtimes/evidence/file-exchange.md), approve the recipient
and exact file separately, then check the signed result and independent review locally.

In a Spec Kit project, inspect the files and versions for a feature. Replace the example
path with the feature directory in your repository.

```sh
alveo project context --feature specs/001-platform --json
alveo bootstrap guide --runtime codex
```

The second command prints the setup instructions for an agent. The CLI guide shows how to
prepare and queue a specific task from the same feature. [Working from Spec Kit](docs/cli-guide.md#plan-work-from-spec-kit)

For an AI-assisted preview, give your assistant the printed guide and this prompt.

> Prepare ALVEO setup for this repository only. Preserve my current specification
> provider and backlog. Ask about ambiguous ownership. Show me the validated manifest,
> dry-run changes and plan digest. Stop before applying. If you have no shell access,
> give me the manifest and the commands I can run locally.

## Example 2 · Prepare a custom team

In your project, open the role wizard to define what a contributor should do. In the team
wizard, choose slots from the bundled roles and set a review policy.

```sh
alveo agent create
alveo team create
```

The commands produce definitions for review. The team preview lists the exact role versions and
any capabilities that still need to be provided.

[CLI guide](docs/cli-guide.md) · [Architecture](specs/001-platform/plan.md) ·
[Runtime adapters](docs/runtime-adapters.md) · [Journal hooks](docs/journal-hooks.md) ·
[Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Apache-2.0 license](LICENSE)
