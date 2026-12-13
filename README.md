![ALVEO](docs/assets/readme/alveo.svg)

**English** / [Русский](README.ru.md) · [Start](#quick-start) · [Review](#code-review) · [Team](#agent-teams)

**ALVEO is a local CLI for building software with AI agents.** Describe a change in Markdown or pick a Spec Kit task. ALVEO suggests a team, gathers context and shows you a plan.

Start with one agent. Bring in a second for review. You choose the files they see and the changes you accept.

## Quick start

You'll need Git, Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). Setup runs locally without Docker or a model account.

**1. Install ALVEO**

```sh
uv tool install \
git+https://github.com/pvelp/alveo.git
alveo --version
```

**2. Preview your team**

From your product repository, run the setup wizard in preview mode.

```sh
alveo setup --dry-run --json
```

Enter one answer at each prompt.

| Prompt | Answer |
| :--- | :--- |
| Project kind | `software` for the AI-DLC development workflow |
| Project identifier | A short project name such as `example` |
| Specification provider | `starter` to use the starter team and keep your current specification setup |

Look for `team_preview` in the output. You'll see **10 roles**, a requirement for independent review and an empty list of granted permissions. Your project files are unchanged.

**3. Connect the project**

Run `alveo setup` with the same answers. Review the plan and confirm creation of `.alveo/project.json`. Sending work to agents requires separate approval.

<details>
<summary><strong>Prefer to set up with an AI assistant?</strong></summary>

Generate the Codex guide and give it to your assistant with this prompt.

```sh
alveo bootstrap guide --runtime codex
```

> Inspect this repository and recommend an ALVEO team for product development. Preserve the current specifications and backlog. Show me the roles, requested permissions and dry-run results. Stop before applying changes.

</details>

## Your first task

Choose one of the two paths below. Create a private directory for the journal once, next to your project, with `mkdir -m 700 ../alveo-state`.

### From a Markdown file

For a project without a specification provider, write the request in `change.md`. Here's a small change with a testable requirement.

> Clamp a percentage to the range 0 to 100. Preserve every value inside the range, including 0 and 100.

```sh
alveo run plan --request change.md \
  --store ../alveo-state
```

### From Spec Kit

Substitute your feature directory and an open task ID from `tasks.md`. Requirements, plans and tasks stay in Spec Kit.

```sh
alveo run plan \
  --feature specs/001-accounts \
  --task T001 --store ../alveo-state
```

Both commands preview a plan. Review it before [queuing the request](docs/cli-guide.md#plan-work-without-a-specification-provider) or [preparing the Spec Kit task](docs/cli-guide.md#plan-work-from-spec-kit). Planning sends nothing to an agent.

## Code review

On macOS, ask **Codex** or **OpenBot Desktop** to propose a Python patch. ALVEO runs `unittest` offline in Docker and sends the other client the original code, proposed changes and test result for review.

![ALVEO asks for approval at each step. One agent proposes a patch, Docker runs tests, the other agent reviews the code and you decide what to apply.](docs/assets/readme/workflow.svg)

**A bug that passed the test.** In the percentage example, the test checked `-3`, `50` and `150`. All three assertions passed. The OpenBot reviewer spotted that the function would return one when `n = 0`.

```diff
-    return n or 1
+    return n
```

We added checks for `0` and `100`. The test failed on the original code and passed with the fix.

For this exercise we supplied the patch locally and ran Docker and OpenBot live. A full run with an authenticated Codex worker on a real project is still pending.

[Set up the clients and permissions →](docs/client-delivery.md#review-a-python-change) · [See the test results](specs/006-runtimes/evidence/code-delivery.md)

> **Before you run it** — This workflow needs a Workspace assignment, a Markdown request without a specification provider, configured clients and a cached Docker image. Model calls may incur charges. The patch stays in a separate file until you decide to apply it.

## Agent teams

- **Solo** · One agent and a human reviewer for a small fix.
- **Fixed** · A consistent set of roles for repeatable work.
- **Elastic** · A flexible team with an agent limit for product development.

Here's how the `software-engineering` starter team divides the work.

![The lead assigns work to analysts, architects, engineers and specialists in testing, security, operations and documentation. An independent reviewer checks the result.](docs/assets/readme/team.svg)

The lead delegates work and the reviewer can send it back for changes. These roles follow [Anthropic's workflow patterns](https://www.anthropic.com/engineering/building-effective-agents). You can assemble and preview teams today. Automated team execution is on the roadmap.

<details>
<summary><strong>Explore five templates or create your own team</strong></summary>

- `software-engineering` — ship a product feature.
- `secure-engineering` — implement a change with AppSec review.
- `security-research` — assess your product's security.
- `business-product-research` — research a product decision.
- `content-production` — write documentation or release notes.

Browse the catalog, then open the role or team wizard.

```sh
alveo registry catalog --json
alveo agent create
alveo team create
```

The wizards produce drafts for review. Check the role versions and any capabilities you still need to provide.

</details>

## What works today

| Tool | What you can do |
| :--- | :--- |
| [Workspace](docs/cli-guide.md#bind-a-workspace) | Connect repositories and knowledge folders. Set agent permissions per project. |
| [Task context](docs/cli-guide.md#inspect-a-workspace-task-context) | Inspect sources and estimate token usage before sending a task. |
| [Skills and Powers](docs/power-catalog.md) | Package instructions and tools for a role and review requested permissions. |
| [Evolution](docs/cli-guide.md#record-private-project-experience) | Capture a lesson and propose a Skill improvement for review. |
| [MCP and AG-UI](docs/sidecar.md) | Read context and observe work in progress through a local service. |

<details>
<summary><strong>CLI reference and troubleshooting</strong></summary>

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

```sh
alveo doctor --json
alveo runtime clients --json
```

The first command checks the environment and SQLite compatibility for the journal. The second reports installed clients on your Mac.

[Install and upgrade](docs/cli-guide.md#install-from-a-local-checkout) · [ALVEO Core checks](docs/releases/README.md#core-releases) · [Runtime adapters](docs/runtime-adapters.md)

</details>

## Roadmap

- [ ] Verify a full product development cycle with Codex and OpenBot Desktop.
- [ ] Verify ChatGPT Work handoffs and Claude Code execution.
- [ ] Run dependent tasks across a team with separate permissions and budgets.
- [ ] Update the original task list after human acceptance.
- [ ] Evaluate new Skills and Powers across projects.

---

**ALVEO** · Agent Lifecycle, Verification, Evolution, and Orchestration

[CLI guide](docs/cli-guide.md) · [Architecture](specs/001-platform/plan.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Apache 2.0](LICENSE)
