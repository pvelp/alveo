# ALVEO

**English** · [Русский](README.ru.md)

ALVEO is a local CLI for planning and reviewing work with AI agents. Connect an existing
repository, see which requirements and tasks govern the work, and preview a run before
approving it. Existing Spec Kit files remain the source of truth.

## What you can do

- **Connect a project.** Inspect the repository and register it with a setup wizard that shows the proposed changes before applying them.
- **Plan work from Spec Kit.** Read a feature's requirements and tasks, inspect AI-DLC stages, and preview, queue or cancel runs in a local journal.
- **Prepare agents and teams.** Draft roles and teams, check dependencies, and inspect or package reusable Skills and Powers.
- **Work with project knowledge.** Search project sources and check which documents a draft was derived from.
- **Keep a private ledger.** Record income and expenses, reconcile transactions, import or export CSV, and generate monthly reports.

ALVEO is an early preview. Planning and local review are available today. Automatic execution
with external agent runtimes is still in development.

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

[CLI guide](docs/cli-guide.md) · [Local API and MCP](docs/sidecar.md) ·
[Contributing](CONTRIBUTING.md) · [Apache-2.0 license](LICENSE)
