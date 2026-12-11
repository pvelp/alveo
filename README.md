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
- **Task handoff.** Prepare a package that records the task, source versions and execution
  scope. Review it before adding work to the local queue. A preflight check catches stale inputs,
  and queued work can be cancelled.
- **Roles, teams and tools.** Draft roles and teams, inspect dependencies and requested permissions,
  and package reusable Skills and Powers. A Skill describes a repeatable procedure. A Power groups
  capabilities and declares the permissions they need. [Starter Power catalog](docs/power-catalog.md)
- **Project knowledge and learning.** Search project sources, trace drafts back to their sources,
  and bring approved experience records into Evolution for review.
- **Local integrations.** Read project context and preview setup from MCP clients. Observe runs
  over local HTTP or AG-UI. [Local API and MCP](docs/sidecar.md)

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

## Roadmap

- [ ] Run approved tasks in isolated Codex and Claude Code sessions with cancellation and resume.
- [ ] Coordinate agents across dependent tasks with separate workspaces, permissions and budgets.
- [ ] Bring back code changes, test results and review evidence so maintainers can accept the work
  and update its status in the source task list.
- [ ] Use Evolution to evaluate and approve improvements to Skills and Powers for reuse across projects.

## Install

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

## Example 1 · Read a feature from a product repository

Run this in the repository you cloned above, or substitute the feature path from another
Spec Kit project.

```sh
alveo setup
```

Choose `software`, select Spec Kit and review the registration before confirming. Then
inspect the files and versions ALVEO associates with the feature.

```sh
alveo project context --feature specs/001-platform --json
alveo bootstrap guide --runtime codex
```

The second command prints the setup instructions for an agent. The CLI guide shows how to
prepare and queue a specific task from the same feature. [Working from Spec Kit](docs/cli-guide.md#plan-work-from-spec-kit)

## Example 2 · Prepare roles and a team

In your project, open the role wizard to define what a contributor should do. In the team
wizard, choose slots from the bundled roles and set a review policy.

```sh
alveo agent create
alveo team create
```

The commands produce definitions for review. The team preview lists the exact role versions and
any capabilities that still need to be provided.

[CLI guide](docs/cli-guide.md) · [Contributing](CONTRIBUTING.md) · [Apache-2.0 license](LICENSE)
