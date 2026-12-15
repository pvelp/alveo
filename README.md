![ALVEO](docs/assets/readme/alveo.svg)

**English** / [Русский](README.ru.md) · [Start](#quick-start) · [Office](#team-office) · [Context](#same-chat-recovery) · [Review](#code-review) · [Team](#agent-teams)

**ALVEO is a local CLI for building software with AI agents.** Start with an idea, a Markdown request or a Spec Kit task. ALVEO suggests a team, gathers context and shows you a plan.

You choose what to share, who reviews the work and which changes to accept.

![ALVEO's offline office demo with six teammates and the frontend developer selected on T018](docs/assets/readme/office.png)

*Development build · Simulated team. [Try the office locally](#team-office) without an account or project.*

## Quick start

### Start in Codex with the development build

[Install from a local checkout](docs/cli-guide.md#install-from-a-local-checkout). Open an empty folder or an existing project in Codex and ask in chat. You can start without a project Skill.

If your global `alveo` lacks `start`, give Codex the absolute path to the trusted development executable and use it for every command in this workflow.

> Read `alveo start --guide` and follow it here. I want a static blog with the newest post first. Draft the brief, architecture and first task. Prepare web tests and separate chats for a frontend developer and a reviewer. Show me the plan before changing anything.

Review one setup plan, including any tool downloads and chat greetings. Approve the first assignment separately once you know the files and recipients. **Balanced** then runs fixed tests, requests independent review, allows up to one repair per task and retests the combined patch. **Guided** asks at each step. You decide whether to apply the patch.

[Start from chat](docs/cli-guide.md#start-from-a-project-chat) · [Create a Codex team](docs/cli-guide.md#keep-a-team-in-separate-codex-chats) · [Python](docs/cli-guide.md#develop-a-python-change-from-chat) · [Plain web](docs/cli-guide.md#develop-a-web-project-from-chat) · [React and static Next.js](docs/cli-guide.md#test-react-and-nextjs-with-playwright)

### One project, separate chats

Keep the project conversation with the coordinator. Each specialist has a persistent Codex chat where you can ask questions directly. Once you approve a group, independent tasks with disjoint edits can run in parallel. The coordinator tracks the results and brings the patch back to you.

![Balanced workflow from the project chat through parallel frontend and backend tasks, tests, independent review and a separate decision to apply the patch](docs/assets/readme/balanced.svg)

### Team office

> Where did we stop? Show the office, flag blockers and suggest who should take the next task.

Try the office with a fictional team. Run this command from the development build and open the new file in your browser.

```sh
alveo team office --demo --output studio.html
```

Select a teammate in **Office** to see their assignment. Switch to **Tasks** and select a card to return to its owner. In this example, frontend is working on T018 and QA has a patch ready for T016.

![Task board showing in-progress assignments, proposed changes, blockers and delivery in the same simulated team](docs/assets/readme/tasks.png)

[Follow your project](docs/office.md#follow-your-project) to refresh the board from the private journal. The animation illustrates activity. Only recorded events change the status. Keep real exports private.

### Same-chat recovery

> Is frontend still working on T018? Check the original task and tell me what changed.

The coordinator checks for changed inputs, missing new files and repeated test failures. When Codex has observed the running turn, the Skill can also check the reply marker and an explicitly named task. A warning helps you review the plan in the **original chat**. It never triggers a resend or resets the repair limit.

![The coordinator compares the task with the journal and either continues checks or flags a mismatch for review in the same chat](docs/assets/readme/context.svg)

[How the checks work](docs/coordinator.md#recover-context-in-the-same-chat) · [24 retrieval experiments](specs/008-knowledge/evidence/context-rot.md)

### Use the published alpha.2 CLI

Install [ALVEO Core v0.1.0-alpha.2](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.2) on macOS ARM64 or Linux ARM64 / x86-64 with Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). Setup runs locally without Docker or a model account.

**1. Install ALVEO**

```sh
uv tool install \
https://github.com/pvelp/alveo/releases/download/v0.1.0-alpha.2/alveo_cli-0.1.0a2-py3-none-any.whl
alveo --version
```

**2. Set up a new or existing project**

Run the wizard once in an empty folder or an existing checkout.

```sh
alveo setup
```

Enter one answer at each prompt.

| Prompt | Answer |
| :--- | :--- |
| Project kind | Press Enter for `software` |
| Project identifier | Accept the suggested name or enter `example` |
| Specification provider | Type `starter` for the software team |

ALVEO keeps an existing Spec Kit project or works without a specification provider. If it finds several, choose which one owns the backlog.

Review the **10 roles** in `team_preview` and confirm to save `.alveo/project.json`. This registers the team template. To assign work to a specific agent, [bind the roles to a runtime](docs/cli-guide.md#bind-a-workspace). Skills and execution permissions are separate.

<details>
<summary><strong>Preview only, without saving</strong></summary>

```sh
alveo setup --dry-run --json
```

</details>

<details>
<summary><strong>Prefer to set up with an AI assistant?</strong></summary>

Alpha.2 uses the earlier bootstrap guide. Generate the Codex guide and give it to your assistant with this prompt.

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

[Set up the clients and permissions →](docs/client-delivery.md#review-a-python-change) · [See the test results](specs/006-runtimes/evidence/code-delivery.md)

> **Before you run it** — This workflow needs a Workspace assignment, a Markdown request without a specification provider, configured clients and a cached Docker image. Model calls may incur charges. The patch stays in a separate file until you decide to apply it.

## Agent teams

- **Solo** · One agent and a human reviewer for a small fix.
- **Fixed** · A consistent set of roles for repeatable work.
- **Elastic** · A flexible team with an agent limit for product development.

Here's how the `software-engineering` starter team divides the work.

![The lead assigns work to analysts, architects, engineers and specialists in testing, security, operations and documentation. An independent reviewer checks the result.](docs/assets/readme/team.svg)

The lead delegates tasks and the reviewer can request changes. This division follows [Anthropic’s workflow patterns](https://www.anthropic.com/engineering/building-effective-agents). For execution in persistent Codex chats, use the [development workflow](#one-project-separate-chats).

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
| [Web delivery](docs/visual-checks.md) | Run [Astro checks](docs/astro.md), inspect browser screenshots and [review a patch](docs/accept.md) before applying it. |
| [GitHub](docs/github.md) | Link an issue or pull request to a project task. |
| [Workspace](docs/cli-guide.md#bind-a-workspace) | Connect repositories and knowledge folders. Set agent permissions per project. |
| [Task context](docs/cli-guide.md#inspect-a-workspace-task-context) | Inspect sources and estimate token usage before sending a task. |
| [Skills and Powers](docs/power-catalog.md) | Package instructions and tools for a role and review requested permissions. |
| [Evolution](docs/daily-learning.md) | Capture a lesson and propose a Skill improvement for review. |
| [MCP and AG-UI](docs/sidecar.md) | Read context and observe work in progress through a local service. |

<details>
<summary><strong>CLI reference and troubleshooting</strong></summary>

The development build lists these everyday commands in `alveo --help`.

```text
╭─ Commands ───────────────────────────────────────────────────────────────────╮
│ connect       Preview project setup, compatible clients and suggested Skills │
│               from chat.                                                     │
│ start         Start from chat with --guide or a JSON request on stdin.       │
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
