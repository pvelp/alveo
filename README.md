![ALVEO](docs/assets/readme/alveo.svg)

**English** / [Русский](README.ru.md) · [Start](#quick-start) · [Checks](#which-checks-can-i-run) · [Office](#team-office) · [Context](#same-chat-recovery) · [Timings](#delivery-time) · [Review](#code-review) · [Team](#agent-teams)

**ALVEO coordinates a team of AI agents in your project folder.** Describe a change once. The coordinator proposes who should work on it, which files each agent needs and how to check the result. Review the plan, then come back for a tested patch or a specific decision.

> Add search to my blog. Keep drafts out of the results. Have a second agent check the change and show me the tests before applying it.

![Balanced · One request. A reviewed patch. You decide what to apply.](docs/assets/readme/balanced.svg)

## Quick start

### Install with uv

> **First Core beta** · [Preview 0.1.0-beta.1](https://github.com/pvelp/alveo/pull/12) or [try it from source](docs/cli-guide.md#install-from-a-local-checkout). See [GitHub Releases](https://github.com/pvelp/alveo/releases) for published packages. The command below installs alpha.4. Office 2.0 and grouped tasks require a newer build.

Install [ALVEO Core v0.1.0-alpha.4](https://github.com/pvelp/alveo/releases/tag/v0.1.0-alpha.4) with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12+ on macOS ARM64 or Linux ARM64 / x86-64.

```sh
uv tool install --compile-bytecode https://github.com/pvelp/alveo/releases/download/v0.1.0-alpha.4/alveo_cli-0.1.0a4-py3-none-any.whl
```

**Pick one way to start.** Local planning needs no Docker or model account. Working with agents requires a configured client.

### Start in Codex

Open your project folder and paste one of these prompts. The command in the prompt prints the instructions Codex needs. You can start without a project Skill or plugin.

**New project**

> Read `alveo start --guide` and follow it here. Build a portfolio and a technical blog. Show the newest published posts first. Draft the brief and first task. Propose a frontend developer and an independent reviewer in separate chats. Show me the plan first.

**Existing project**

> Read `alveo start --guide`. Keep our code, plans and backlog. Find the next ready task for site search. Show me who should take it, which files they need and how we’ll test it.

**Returning to a project in the beta**

> Where did we stop? Tell me what passed, what was applied and what still needs me.

Use the original coordinator chat. A verified patch waits for your approval.
If a chat or test runner is unavailable, see [how to resume safely](docs/coordinator.md#when-work-stops).
Already using a dedicated CLI installation? Check the [upgrade and rollback guide](docs/local-update.md).

### Start in a terminal

In your project folder, run `alveo start` or give it the goal directly.

```sh
alveo start "Build a portfolio with a searchable technical blog" --size 3
```

For this example, expect a coordinator, a frontend developer and a reviewer. Review the files, team and checks. Type `edit` when offered, `yes` to save or press Enter to cancel. Setup registers the project and installs its Skill. Ask Codex to create the chats when you’re ready. To pick up where you left off, run `alveo team resume`.

| What’s in the folder? | Where work starts |
| --- | --- |
| Nothing yet | Preview a brief, architecture and first task. Use `alveo brief` for an optional [AI interview](docs/cli-guide.md#turn-an-idea-into-a-project-brief). |
| An existing app | Keep existing documents. ALVEO suggests checks from project files without running scripts. |
| Spec Kit | Select a feature. Its `spec.md`, `plan.md` and `tasks.md` remain the source of truth. |

With the optional [local Codex plugin](integrations/README.md), try “ALVEO, start a portfolio site” or “ALVEO, continue this project.” Install the plugin separately.

### One project, separate chats

Talk to the coordinator in the main chat or ask a specialist directly in their own persistent chat. Independent tasks that edit different files can run in parallel.

1. **Approve setup.** Review the proposed files, team, any tool downloads and chat greetings.
2. **Approve the work.** Check the tasks, files and recipients. In **Balanced** mode, the default, the coordinator runs the agreed tests, requests independent review, allows up to one repair per task and retests the combined patch. Choose **Guided** with `--guided` for step-by-step decisions.
3. **Review the patch.** You decide whether to apply it. Keep the chat open for agent messages. In the beta you can [continue approved local steps](docs/coordinator.md#continue-after-the-chat-closes) after closing it.

> Take the independent tasks from this Spec Kit feature. Show me one plan. After approval, come back with a verified patch or a blocker.

[Start from chat](docs/cli-guide.md#start-from-a-project-chat) · [Connect employee chats](docs/cli-guide.md#keep-a-team-in-separate-codex-chats) · [Ask only when a decision is needed](docs/coordinator.md#ask-only-when-a-decision-is-needed)

#### Give the team a batch of work

> Group small independent edits where safe. Show me the people, files and checks first. Come back with one patch or a decision you need from me.

In the beta, Balanced can [group up to three ready Spec Kit tasks](docs/cli-guide.md#let-the-coordinator-size-a-balanced-change) for one developer. Each change gets its own tests and independent review. Dependent tasks run in stages.

For a single Python module, [agree on an edge case up front](docs/cli-guide.md#require-known-examples-before-review). ALVEO checks it before review, after a repair and at integration. If a past fix established a useful example, ask to see it in the next plan.

### Which checks can I run?

ALVEO reads project markers such as `package.json`, `pyproject.toml` and `go.mod` without running project scripts. A suggested command is a starting point for review.

| Project | Verification options |
| --- | --- |
| Python | [Isolated `unittest` checks](docs/cli-guide.md#develop-a-python-change-from-chat). A detected pytest suite needs its own compatible runner |
| JavaScript, TypeScript or a static site | [Node tests and static checks](docs/cli-guide.md#develop-a-web-project-from-chat) |
| React, static Next.js or Astro | [Playwright in Chromium](docs/cli-guide.md#test-react-and-nextjs-with-playwright) for React and Next.js. [Separate Astro checks](docs/astro.md) for published posts, drafts and empty collections |
| Go, Rust, Java, .NET or another stack | [Use your own test runner](docs/project-checks.md) with a pinned local Docker image, fixed command and JUnit XML output |

Add `--prepare` to `alveo start` to preview compatible tools and downloads. If several stacks are present or the choice is unclear, you can still plan work and select tools later. A custom check covers one explicitly approved assignment and runs offline on the selected files.

### Team office

![Six agents in the simulated Office. Frontend is working on T018, Backend is checking T020 and QA has a patch ready.](docs/assets/readme/office.png)

*Office 2.0 · Source build · Fictional team*

**Try it without a project.** Run this from a writable folder and open the new `studio.html` in your browser. The demo uses a fictional team and sends no messages. Choose a new filename if one already exists.

```sh
alveo team office --demo --output studio.html
```

Select **Backend** and open **Tasks**. The **!** beside Backend flags a context warning while T020 is still being checked. QA already has a patch for T016. In a real project, ask the coordinator to compare the reply with the assignment before continuing.

<details>
<summary><strong>Inside Office · From a teammate’s desk to the task board</strong></summary>

| Follow one employee · **Inspect desk** | See the whole team · **Tasks** |
| --- | --- |
| [![Frontend working on T018 at a desk at sunset](docs/assets/office-desk.png)](docs/assets/office-desk.png) | [![Tasks and activity with Backend selected and a context warning for T020](docs/assets/readme/tasks.png)](docs/assets/readme/tasks.png) |

**Office 2.0 · Source build.** Click either image to enlarge it. Switch back to **Office**, select **Frontend**, then choose **Inspect desk**. Use the arrow keys to visit teammates. [See the mobile view](docs/assets/office-mobile.png). For a real project, [follow the private journal](docs/office.md#follow-your-project). The animation illustrates recorded work. Keep exports private.

</details>

| When you want to… | Open |
| --- | --- |
| Compare teams and blockers | [Projects](docs/office.md#compare-selected-projects) · Add up to eight snapshots you choose. Imported views stay read-only. |
| See what happened before a patch | [Timeline](docs/office.md#read-the-development-timeline) · Filter approvals, changes, reviews and checks. |
| Compare direct work with Balanced | [Efficiency](docs/office.md#compare-delivery-measurements) · Supply paired measurements of elapsed time, operator effort, acceptance, defects and context errors. |

**Live controls and alerts in the beta.** In a supported client, ask **“Use live office controls for this feature.”** [Request an assignment, pause, review or chat](docs/office.md#send-one-request-from-a-live-office) and confirm the preview in the coordinator. For local alerts while you work, run [`alveo team resume --notify --watch`](docs/coordinator.md#get-local-notifications). Add `--quiet` to hear only about blocks and decisions.

### Same-chat recovery

> Is frontend still working on T018? Check the original task and tell me what changed.

The coordinator checks for changed inputs, missing new files and repeated test failures. When Codex has observed the running turn, the Skill can also check the reply marker and an explicitly named task. A warning helps you review the plan in the **original chat**. It never triggers a resend or resets the repair limit.

**Context Health** shows which employees have a verified check, an unresolved warning or no current evidence. Ask the coordinator to suggest specialists for the next tasks or [find lessons from accepted work](docs/daily-learning.md#find-lessons-from-other-completed-tasks).

![Pick up where you left off. ALVEO checks the original task in the same chat.](docs/assets/readme/context.svg)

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

<details>
<summary><strong>Plan a Markdown or Spec Kit task in the terminal</strong></summary>

In a registered project, pick the source of the task. The examples below use `../alveo-state`. Substitute your original journal path if you have one. For a new journal, run `mkdir -m 700 ../alveo-state` once.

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

</details>

## Code review

On macOS, ask **Codex** or **OpenBot Desktop** to propose a Python patch. ALVEO runs `unittest` offline in Docker and sends the other client the original code, proposed changes and test result for review.

[Set up the clients and permissions →](docs/client-delivery.md#review-a-python-change) · [See the test results](specs/006-runtimes/evidence/code-delivery.md)

> **Before you run it** — This workflow needs a Workspace assignment, a Markdown request without a specification provider, configured clients and a cached Docker image. Model calls may incur charges. The patch stays in a separate file until you decide to apply it.

## Agent teams

- **Solo** · One agent and a human reviewer for a small fix.
- **Fixed** · A consistent set of roles for repeatable work.
- **Elastic** · A flexible team with an agent limit for product development.

**In the beta**, the [team library](docs/team-library.md) lets you preview, install and roll back a preset. With [adaptive staffing](docs/staffing.md), the coordinator considers workload and prior verified results. A specialist can request scoped help from a peer.

The lead delegates tasks and the reviewer can request changes. This division follows [Anthropic’s workflow patterns](https://www.anthropic.com/engineering/building-effective-agents). For execution in persistent Codex chats, see the [coordinator workflow](#one-project-separate-chats).

<details>
<summary><strong>Explore five project templates or create your own team</strong></summary>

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
| [Evolution](docs/daily-learning.md) | Propose a Skill improvement from accepted work. The beta lets you [compare versions](docs/daily-learning.md#read-paired-results) before activation. |
| [MCP and AG-UI](docs/sidecar.md) | Read context and observe work in progress through a local service. |

<details>
<summary><strong>CLI reference and troubleshooting</strong></summary>

The beta lists these everyday commands in `alveo --help`.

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

## Delivery time

<details>
<summary><strong>How batching and independent review affected two trials</strong></summary>

In one [paired Codex trial](specs/030-autonomous-quality/evidence/grouping.md), the team made the same three edits two ways. Grouping reduced requests to the developer from three to one. The resulting code matched byte for byte.

Including setup, separate assignments took 35.05 seconds and the group took 29.91 seconds.

Timing stopped at a verified patch, before owner acceptance. In a [separate trial of 30 linked tasks](specs/029-team-efficiency/evidence/comparison.md#thirty-linked-rail-objectives), direct Codex took 139 seconds and Balanced with independent review took 293 seconds. Both completed all 30 tasks. To evaluate the trade-off in your project, [compare active human time, rework and defects](docs/office.md#compare-delivery-measurements).

</details>

## Roadmap

- **From chat to an accepted patch.** [Verify the full workflow](specs/014-universal-integration/tasks.md) with the installed Codex plugin, including leaving the project and resuming it.
- **Measure the trade-offs.** [Compare owner effort](specs/014-universal-integration/measurements.md) through acceptance with direct Codex, native Codex subagents and Balanced.
- **Reuse experience safely.** [Verify a transfer and withdrawal](specs/009-learning/tasks.md) of a reviewed Skill between two real projects.
- **Reach more environments.** [Qualify more clients](specs/014-universal-integration/tasks.md) and [verify installation and release channels](specs/011-release/tasks.md). OpenClaw and Lobster currently have [examples](integrations/README.md) only.

---

**ALVEO** · Agent Lifecycle, Verification, Evolution, and Orchestration

[CLI guide](docs/cli-guide.md) · [Architecture](specs/001-platform/plan.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Apache 2.0](LICENSE)
