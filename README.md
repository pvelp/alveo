![ALVEO](docs/assets/readme/alveo.svg)

**English** / [Русский](README.ru.md) · [Start](#quick-start) · [Checks](#which-checks-can-i-run) · [Office](#team-office) · [Context](#same-chat-recovery) · [Review](#code-review) · [Team](#agent-teams)

**ALVEO is a local CLI for building software with AI agents.** Start with an idea, a Markdown request or a Spec Kit task. ALVEO suggests a team, gathers context and shows you a plan.

You choose what to share, who reviews the work and which changes to accept.

![ALVEO’s isometric office with six teammates. Frontend is selected and Backend has a context warning](docs/assets/readme/office.png)

*Development build · Simulated team. [Try the office locally](#team-office) without an account or project.*

## Quick start

### Install with uv

For the **Codex chat guide and office demo**, install [ALVEO Core v0.1.0-alpha.3](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.3) with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12+ on macOS ARM64 or Linux ARM64 / x86-64.

```sh
uv tool install https://github.com/pvelp/alveo/releases/download/v0.1.0-alpha.3/alveo_cli-0.1.0a3-py3-none-any.whl
alveo start --guide
```

For the **interactive terminal, automatic stack detection and custom checks** below, [install the development build](docs/cli-guide.md#install-from-a-local-checkout) instead. Run `uv tool install .` from the ALVEO checkout, then switch to your project folder. Local setup needs neither Docker nor a model account.

### Start in Codex

Open the folder in Codex. You can ask the coordinator to set up the project before it has an ALVEO Skill. Pick the prompt closest to your situation.

**New project**

> Read `alveo start --guide` and follow it here. I want a portfolio and a technical blog. Show the newest published posts first and keep drafts private. Draft the brief and first task. Give me a team of three, including you, with separate chats for a frontend developer and a reviewer. Show me the plan first.

**Existing project**

> Read `alveo start --guide`. Keep our existing plans and backlog. Find the next ready task for site search. Show me who should take it, which files they need and how we’ll test it. Wait for my approval.

| Starting point | What ALVEO proposes |
| --- | --- |
| Empty folder | A brief in `brief.md`, a design in `architecture.md` and a first task in `request.md` |
| Existing codebase | A team and checks based on your goal and project files. Existing documents stay in place |
| Spec Kit project | Work from the selected feature’s `spec.md`, `plan.md` and `tasks.md`. Spec Kit keeps the backlog |

### Start in a terminal · development build

In the project directory, run `alveo start` and answer the prompt, or give it the goal directly.

```sh
alveo start "Build a portfolio with a searchable technical blog" --size 3
```

The team size includes the coordinator. Review the roles, Skills, files and checks. Type `edit` when offered to refine the draft, `yes` to save or press Enter to cancel. Local setup installs the project Skill. Ask Codex to create the employee chats when you’re ready.

When you return, run `alveo team resume` to see recorded progress and the next step. If you chose a custom journal, pass its original path with `--store`.

### One project, separate chats

Talk to the coordinator in the main chat or ask a specialist directly in their own persistent chat. Independent tasks that edit different files can run in parallel.

1. **Approve setup.** Review the proposed files, team, any tool downloads and chat greetings.
2. **Approve the work.** Check the tasks, files and recipients. In **Balanced** mode, the default, the coordinator runs the agreed tests, requests independent review, allows up to one repair per task and retests the combined patch. Choose **Guided** with `--guided` for step-by-step decisions.
3. **Review the patch.** You decide whether to apply it. Keep the coordinator chat active while it works.

> Take the independent tasks from this Spec Kit feature. Show me one plan. After approval, come back with a verified patch or a blocker.

[Start from chat](docs/cli-guide.md#start-from-a-project-chat) · [Connect employee chats](docs/cli-guide.md#keep-a-team-in-separate-codex-chats) · [Ask only when a decision is needed](docs/coordinator.md#ask-only-when-a-decision-is-needed)

![Balanced workflow from the project chat through parallel frontend and backend tasks, tests, independent review and a separate decision to apply the patch](docs/assets/readme/balanced.svg)

### Which checks can I run?

The development build reads project markers such as `package.json`, `pyproject.toml` and `go.mod` without running project scripts. A suggested command is a starting point for review.

| Project | Verification options |
| --- | --- |
| Python | [Isolated `unittest` checks](docs/cli-guide.md#develop-a-python-change-from-chat). A detected pytest suite needs its own compatible runner |
| JavaScript, TypeScript or a static site | [Node tests and static checks](docs/cli-guide.md#develop-a-web-project-from-chat) |
| React, static Next.js or Astro | [Playwright in Chromium](docs/cli-guide.md#test-react-and-nextjs-with-playwright) for React and Next.js. [Separate Astro checks](docs/astro.md) for published posts, drafts and empty collections |
| Go, Rust, Java, .NET or another stack | [Use your own test runner](docs/project-checks.md) with a pinned local Docker image, fixed command and JUnit XML output |

Add `--prepare` to `alveo start` to preview compatible tools and downloads. If several stacks are present or the choice is unclear, you can still plan work and select tools later. A custom check covers one explicitly approved assignment and runs offline on the selected files.

### Team office

> Where did we stop? Show the office, flag blockers and suggest who should take the next task.

Try the office with a fictional team. Run this command and open the new file in your browser.

```sh
alveo team office --demo --output studio.html
```

In the development build, switch between **Isometric** and **Classic** without losing your selection. Choose **Backend** on the office floor, open **Tasks** and turn on **Selected only** to see that teammate’s activity.

![Five tasks on the ALVEO board. Backend is checking T020, its context needs attention and QA has a patch ready for T016](docs/assets/readme/tasks.png)

The **!** beside Backend flags a context warning. T020 stays in **Checking**. Ask the coordinator to compare the latest reply with the assignment before continuing.

**The demo is read-only.** For your own project, [follow the private journal](docs/office.md#follow-your-project) or [switch between saved snapshots](docs/office.md#switch-projects-offline). The animation illustrates recorded work. Keep exports private.

With a [Spec Kit feature open](docs/office.md#pick-ready-tasks-from-spec-kit), drag a ready task to a teammate or select both by keyboard. Review the draft under **Plan a task** and copy it to the coordinator. The office sends nothing on its own.

### Same-chat recovery

> Is frontend still working on T018? Check the original task and tell me what changed.

The coordinator checks for changed inputs, missing new files and repeated test failures. When Codex has observed the running turn, the Skill can also check the reply marker and an explicitly named task. A warning helps you review the plan in the **original chat**. It never triggers a resend or resets the repair limit.

**Context Health** shows which employees have a verified check, an unresolved warning or no current evidence. Ask the coordinator to suggest specialists for the next tasks or [find lessons from accepted work](docs/daily-learning.md#find-lessons-from-other-completed-tasks).

![The coordinator compares the task with the journal and either continues checks or flags a mismatch for review in the same chat](docs/assets/readme/context.svg)

[How the checks work](docs/coordinator.md#recover-context-in-the-same-chat) · [24 retrieval experiments](specs/008-knowledge/evidence/context-rot.md)

## Your first task

**Already in Codex?** Ask the coordinator to review the first request or ready Spec Kit task and show the proposed assignment. You can skip the manual setup below.

<details>
<summary><strong>Register a project manually with the setup wizard</strong></summary>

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

To preview the setup without saving, run the following command.

```sh
alveo setup --dry-run --json
```

</details>

**Prefer the CLI?** In a registered project, pick the source of the task. The examples below use `../alveo-state`. Substitute your original journal path if you have one. For a new journal, run `mkdir -m 700 ../alveo-state` once.

### From a Markdown file

For a project without a specification provider, write the request in `change.md`. Here's a small change with a testable requirement.

> Show the three newest published posts on the home page. Exclude drafts even when they are newer. If there are no posts, show “No articles yet”.

```sh
alveo run plan --request change.md \
  --store ../alveo-state
```

### From Spec Kit

Substitute your feature directory and an open task ID from `tasks.md`. Requirements, plans and tasks stay in Spec Kit.

```sh
alveo run plan \
  --feature specs/001-blog \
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
│ start         Start from an idea or use --guide in chat.                     │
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
