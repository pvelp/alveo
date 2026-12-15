![ALVEO](docs/assets/readme/alveo.svg)

**English** / [Русский](README.ru.md) · [Start](#quick-start) · [Review](#code-review) · [Team](#agent-teams)

**ALVEO is a local CLI for building software with AI agents.** Start with an idea, a Markdown request or a Spec Kit task. ALVEO suggests a team, gathers context and shows you a plan.

You choose what to share, who reviews the work and which changes to accept.

## Quick start

### Start in Codex with the development build

[Install from a local checkout](docs/cli-guide.md#install-from-a-local-checkout). Open an empty folder or an existing project in Codex and ask in chat. You can start without a project Skill.

If your global `alveo` lacks `start`, give Codex the absolute path to the trusted development executable and use it for every command in this workflow.

> Read `alveo start --guide` and follow it here. I want a static blog with the newest post first. Draft the brief, architecture and first task. Prepare web tests and separate chats for a frontend developer and a reviewer. Show me the plan before changing anything.

Review one setup plan, including any tool downloads and chat greetings. Approve the first assignment separately once you know the files and recipients. **Balanced** then runs fixed tests, requests independent review, allows up to one repair per task and retests the combined patch. **Guided** asks at each step. You decide whether to apply the patch.

[Start from chat](docs/cli-guide.md#start-from-a-project-chat) · [Create a Codex team](docs/cli-guide.md#keep-a-team-in-separate-codex-chats) · [Python](docs/cli-guide.md#develop-a-python-change-from-chat) · [Plain web](docs/cli-guide.md#develop-a-web-project-from-chat) · [React and static Next.js](docs/cli-guide.md#test-react-and-nextjs-with-playwright)

### Check in with your team

> Where did we stop? Show the office, flag blockers and suggest who should take the next task.

The [coordinator](docs/coordinator.md) reads the project journal. Ask “Is the backend still on the right task?” to [check for drift in the same chat](docs/coordinator.md#recover-context-in-the-same-chat). [See the retrieval measurements](specs/008-knowledge/evidence/context-rot.md). In the [pixel-art office](docs/office.md), select a teammate to see their work. Try the simulation without a project.

```sh
alveo team office --demo --output studio.html
```

Open `studio.html` in your browser. For a registered team, ask to follow the office as the journal changes. The development build also supports [Astro checks](docs/astro.md), [browser screenshots](docs/visual-checks.md), [patch acceptance](docs/accept.md), [GitHub links](docs/github.md) and [Skill improvements](docs/daily-learning.md).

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
