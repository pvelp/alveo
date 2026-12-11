# ALVEO

**English** · [Русский](README.ru.md)

ALVEO is a local toolkit for developers and teams working with AI agents. It turns a task
in an existing software project into a plan you can review, tied to the requirements and
project files that were current when the plan was made.

The name stands for **Agent Lifecycle, Verification, Evolution, and Orchestration**.
Spec Kit supplies the requirements and tasks. AI-DLC describes the stages from planning
through implementation and operation.

## From a task to a reviewed plan

1. **Connect a repository.** The setup wizard finds project documents and previews the
   registration. You keep working with your existing specifications, plans and tasks in Git.
2. **Choose a task.** ALVEO reads the selected feature and prepares a run plan. You can see
   which files the plan depends on and review it before adding it to the local queue.
3. **Check the plan before work begins.** The journal records which versions of the inputs
   you reviewed. A preflight check catches changes to requirements or task files and shows
   when another review is needed. You can also cancel the plan.

For example, if you plan to add CSV export and someone updates the acceptance criteria,
ALVEO can tell you that the queued plan was based on the previous criteria.

## Beyond planning

- **Roles and teams.** Draft role and team definitions for a project. A Skill captures a
  reusable procedure. A Power groups capabilities and declares the permissions it needs.
  You can inspect those requests and check dependencies before reusing a package.
- **Project knowledge and learning.** Search project documents and trace a draft back to its
  sources. With Evolution, an owner can collect approved records of what worked for later review.
- **Standalone work.** Run workflows on a local project without a specification provider.
  The built-in private finance ledger supports transactions, reconciliation, CSV and monthly reports.
- **Local integrations.** The optional Sidecar provides authenticated HTTP and AG-UI run
  observation. MCP stdio clients can read project context and preview setup.
  [Local API and MCP](docs/sidecar.md)

ALVEO is in early preview. You can use it for project setup, planning, local review and
standalone workflows. Automatic execution with external agent runtimes is still in development.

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

## Example 1 · Plan a task from Spec Kit

Run this in the repository you cloned above, or substitute the feature path and task ID
from another Spec Kit project.

```sh
alveo setup
```

Choose `software`, select the existing Spec Kit provider and review the plan before confirming.
You can then read a feature's context and preview work on one task.

```sh
alveo project context --feature specs/001-platform --json
state=$(mktemp -d)
alveo run plan --feature specs/001-platform --task T001 --store "$state" --json
```

The plan identifies the selected task and the project files it depends on. To see the setup
instructions that ALVEO provides to an agent, run `alveo bootstrap guide --runtime codex`.

## Example 2 · Track an expense locally

Create a separate demo project. In the setup wizard, select `standalone` and confirm the plan.

```sh
project=$(mktemp -d)
state=$(mktemp -d)
cd "$project"
alveo setup
```

Record an expense of 4.25 USD and generate a report for the month.

```sh
cat > expense.json <<'JSON'
{
  "source_ref": "demo-expense-1",
  "date": "2026-12-10",
  "account": "cash",
  "currency": "USD",
  "amount_minor": 425,
  "direction": "expense"
}
JSON
alveo solo record expense.json --store "$state" --idempotency-key demo-expense-1 --json
alveo solo monthly 2026-12 USD --store "$state" --json
```

The report shows a net change of `-425` minor units. Repeating the record command with the
same key returns the existing transaction.

[CLI guide](docs/cli-guide.md) · [Starter Power catalog](docs/power-catalog.md) ·
[Contributing](CONTRIBUTING.md) · [Apache-2.0 license](LICENSE)
