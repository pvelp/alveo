# Upstream integration audit

Review date 2026-12-11. Pins below are compatibility candidates unless the installed and
verified column says otherwise. The product will use a compatibility manifest backed by adapter
and live tests before claiming support. Upstream code and licenses were inspected for the
integration surfaces described here. Keep this file as planning evidence rather than a test log.

## Development toolchain

| Component | Pin and license | Evidence in this workspace |
|---|---|---|
| GitHub Spec Kit | 1.5.0, `5e688358d1b016b4ea9ff0c06d463e0a526bdecf`, MIT | The exact Git tag was resolved and CLI synced into `.specify/tooling/.venv`. The real CLI initialized the project, verified the Codex integration manifests and listed bundled workflow 1.0.2. The inherited global CLI is 1.1.3. |
| Superpowers | 7.0.2, `22f0b463e7a5e579904dd6211a520321035526f7`, MIT | Local Codex plugin 7.0.1 used for development. Lock and inspect production catalog contents independently. |
| uv | host 0.11.7, MIT or Apache-2.0 | Used to lock and sync the Spec Kit environment. The product clean-install scenarios remain pending. |

- Spec Kit's packaged CLI and integrations manage templates, extensions, workflows and
  artifacts. The Codex integration emits skills in `.agents/skills`. The CLI's integration
  status distinguishes installed integrations from the active default. An explicit feature
  path comes from `SPECIFY_FEATURE_DIRECTORY`; the project-local pointer uses
  `.specify/feature.json`. Disable shared pointer persistence via
  `SPECIFY_FEATURE_NO_PERSIST=1` for explicitly bound scripts. Test feature creation and
  workflow against their actual write behavior. The bundled workflow covers specify, review,
  plan, review, tasks and implement. Invoke analyze, verification and convergence through
  the installed stage surface with actual capability checks. A prompt-level implementation
  scope is insufficient for worker isolation. Discover available MCP commands instead of
  treating it as a generic stage runner.
  [Release](https://github.com/github/spec-kit/releases/tag/v1.5.0)
  [Pinned source](https://github.com/github/spec-kit/blob/v1.5.0/scripts/bash/common.sh)
  [Workflow](https://github.com/github/spec-kit/blob/v1.5.0/workflows/speckit/workflow.yml)
  [License](https://github.com/github/spec-kit/blob/v1.5.0/LICENSE)
- Superpowers provides engineering practice skills. Project plans and status stay in Spec Kit.
  Agent Skills uses versioned frontmatter and progressive resource loading. The optional
  `allowed-tools` metadata can inform compatibility and has no granting authority.
  Preserve notices for redistributed assets. The inspected Agent Skills spec pin is
  `217be548739f21d6008915c29aefe320ea1a90af`, Apache-2.0. Anthropic's skill-creator directory
  at `b9e19e6f44773509fbdd7001d77ff41a49a486c1` uses Apache-2.0 for that directory.
  [Superpowers release](https://github.com/obra/superpowers/releases/tag/v7.0.2)
  [Superpowers license](https://github.com/obra/superpowers/blob/v7.0.2/LICENSE)
  [Agent Skills specification](https://github.com/agentskills/agentskills/blob/217be548739f21d6008915c29aefe320ea1a90af/docs/specification.mdx)
  [Anthropic skill-creator](https://github.com/anthropics/skills/tree/b9e19e6f44773509fbdd7001d77ff41a49a486c1/skills/skill-creator)
  [AGENTS.md convention](https://agents.md/)
- Use `uv tool install .`, `uv tool install <wheel>` and an immutable Git source for the
  ALVEO executable. The project's uv lock governs development and CI. A clean tool
  install resolves from the built package's dependency metadata. Test the released wheel
  path in an isolated tool environment and document release constraints for repeatability.
  [uv tools](https://docs.astral.sh/uv/concepts/tools/)
  [Building packages](https://docs.astral.sh/uv/guides/package/)
  [uv MIT license](https://github.com/astral-sh/uv/blob/main/LICENSE-MIT)

## Specification and backlog providers

- **OpenSpec 2.3.0**, `1cd87c4e811dbfe6f3bd380fe111aafa2fee017e`, MIT. Current specs are
  canonical under `openspec/specs/`. Per-change proposal, design, tasks and spec deltas are under
  `openspec/changes/<id>/`. Archive is a mutation. Probe installed skill profiles and use
  CLI `list`, `show`, `status` and `validate` where supported. The npm build requires Node
  22.20.0+. Standalone builds have their own supported platform matrix. CLI absent on PATH
  during this audit. Actual fixtures and live invocation pending.
  [Release](https://github.com/Fission-AI/OpenSpec/releases/tag/v2.3.0)
  [Concepts](https://github.com/Fission-AI/OpenSpec/blob/v2.3.0/docs/concepts.md)
  [CLI](https://github.com/Fission-AI/OpenSpec/blob/v2.3.0/docs/cli.md)
  [License](https://github.com/Fission-AI/OpenSpec/blob/v2.3.0/LICENSE)
- **cc-sdd 3.1.0**, `240740031f857b04322a29e0927c517ce3f71ea1`, MIT. Steering and
  requirements/design/tasks under the detected Kiro root, default `.kiro/`. Source exposes
  project-local `--codex-skills`, `--dry-run`, `--overwrite skip` and `--kiro-dir`.
  Agent subroles depend on actual runtime capability. Direct npm execution was not run.
  [Release](https://github.com/gotalab/cc-sdd/releases/tag/v3.1.0)
  [Installer](https://github.com/gotalab/cc-sdd/blob/v3.1.0/tools/cc-sdd/src/index.ts)
  [Compatibility](https://github.com/gotalab/cc-sdd/blob/v3.1.0/docs/guides/agent-compatibility.md)
  [License](https://github.com/gotalab/cc-sdd/blob/v3.1.0/LICENSE)
- **GitLab Issues and Jira Cloud REST** are independently hosted systems. Their issue APIs
  distinguish list/read and permitted writes. GitLab project-scopes issues and uses issue
  IID within the project. Jira exposes supported edit and transition operations separately.
  Prefer read-only discovery, approved field ownership and pagination. If an endpoint lacks
  provable concurrency and idempotency, require reconcile before retrying an ambiguous write.
  Do not assume service contracts cover Jira Data Center or every GitLab instance version.
  No tracker connection was made.
  [GitLab Issues API](https://docs.gitlab.com/api/issues/)
  [Jira Cloud issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/)

## Runtimes, OpenBot and interoperability

| Upstream | Candidate pin and licensing | Local proof |
|---|---|---|
| Codex | CLI 0.175.0, `e238de1bcd1053af0d24da373a37391f5dd4df63`, Apache-2.0 | CLI 0.46.0 on PATH. A [temporary 0.175.0 worker](../../specs/006-runtimes/evidence/native-codex.md) passed a scoped native test. Managed execution remains unqualified. |
| Claude Code | 2.1.345, `5efafcb7de1a3075ecef3e21e3097e7e9831417a`, proprietary. Python Agent SDK 0.2.192, `a9cb12499e45131a14c4dadc9d574d05f3fb3eb3`, MIT SDK source with separate bundled CLI terms | CLI 2.1.296 on PATH. Local help only. Authentication, tool boundaries and sessions unverified. |
| CopilotKit/OpenBot | 1.2.16, `c1c2776f1f919b26354aa0c8d7794d012fb945b0`, MIT app with separately licensed CopilotKit Intelligence | Required target by brief. No verified live instance. |
| Nightly Labs OpenBot | Desktop 0.88.0, PolyForm Noncommercial 1.0.0 | [Local scripts protocol and installed client evidence](../../specs/006-runtimes/evidence/operator-delivery.md). Live recipient unverified. Separate from CopilotKit. |
| AG-UI | 1.0 protocol, release/2026-12-08, `887c180fc9ef1711f2e48d0268b85a21c72023ea`, MIT. Python package `ag-ui-protocol==1.0.0` | Scoped run observations passed with the official Python event schema over real loopback HTTP. Interrupts and OpenBot client E2E remain open. |
| MCP | 2026-07-28 current revision. Python SDK 2.3.0, `2118f14f8a19bc158d8a1cf90af58d85d187f849`, MIT | Discovery, scoped context and preview passed with the official subprocess client. The local profile rejects other revisions. Remote OAuth and approved effect decisions remain open. |
| Local HTTP stack | FastAPI 0.167.0, MIT, Starlette 1.10.0 and Uvicorn 0.56.0, BSD-3-Clause | Optional dependency set verified with the console entry point, loopback listener and generated OpenAPI. Bind and auth behavior are local service tests. |

- **Codex**. Use documented `exec` JSONL, output schema, scoped working directory and sandbox
  options when supported. App Server exposes independent JSON-RPC approval and interrupt
  flows. Confirm each negotiated capability against real session behavior. Isolate local MCP
  processes and native file/tool paths. Use official authentication without extracting login
  credentials. [Release](https://github.com/openai/codex/releases/tag/rust-v0.175.0)
  [Exec flags](https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/exec/src/cli.rs)
  [Exec events](https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/exec/src/exec_events.rs)
  [App Server](https://learn.chatgpt.com/docs/app-server)
  [License](https://github.com/openai/codex/blob/rust-v0.175.0/LICENSE)
- **Claude**. Use documented print/stream JSON, configured schema, tool allow/deny and
  resume options. The Bash sandbox does not cover native file or web tools, local MCP and
  command hooks. Require a verified process boundary for required containment. Use documented
  API auth for third-party Agent SDK operation. Keep native interactive handoff separate.
  [Agent SDK](https://github.com/anthropics/claude-agent-sdk-python/releases/tag/v0.2.192)
  [CLI license](https://github.com/anthropics/claude-code/blob/v2.1.345/LICENSE.md)
  [Sandbox](https://code.claude.com/docs/en/sandboxing#what-runs-outside-the-sandbox)
  [SDK authentication](https://code.claude.com/docs/en/agent-sdk/overview#get-started)
- **CopilotKit/OpenBot**. Tenant packages require brand, agents, channels, model and knowledge.
  Optional skill and coworker resources depend on pinned loader rules. Preserve tenant ID,
  existing bots and channel access. A built-in bot uses `system_prompt`; a remote AG-UI bot
  uses its endpoint and role description. `knowledge.yaml` is validated but this version
  does not load source contents from it. Use documented manual registration unless the
  exact release confirms API parity. Intelligence requires separate terms and local licensing.
  Report absent live instance, licensed backend or credentials as proof gaps.
  [Release](https://github.com/CopilotKit/OpenBot/releases/tag/v1.2.16)
  [Tenant configuration](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/docs/configuration.md)
  [Runtime licensing](https://github.com/CopilotKit/OpenBot/blob/v1.2.16/README.md#open-source-local-operation-and-licensing)
  [Nightly Labs desktop identity](https://github.com/nightly-labs/openbot/blob/v0.88.0/electron-builder.yml)
  [Nightly Labs license](https://github.com/nightly-labs/openbot/blob/v0.88.0/LICENSE)
- **Nightly Labs Desktop**. Use the installed client's Local scripts protocol
  independently of the CopilotKit package format. Do not bundle the desktop client,
  its CLI or upstream code. Review commercial permissions independently.
  [0.89.0 Local scripts](https://github.com/nightly-labs/openbot/blob/v0.89.0/docs/automation.md) ·
  [0.89.0 license](https://github.com/nightly-labs/openbot/blob/v0.89.0/LICENSE) ·
  [0.88.0 client](https://github.com/nightly-labs/openbot/tree/v0.88.0) ·
  [License](https://github.com/nightly-labs/openbot/blob/v0.88.0/LICENSE)
- **AG-UI and MCP**. Check request/response and event schemas on real HTTP/SSE round trips.
  AG-UI 1.0 interrupts use a finished event with interrupt outcome and a new resume request
  for the same thread. OpenBot UI support needs its own live receipt. A resume response
  references a stored approval decision. MCP 2026-07-28 is stateless with per-request version
  metadata and HTTP header. Legacy negotiation/session contracts differ. Validate OAuth
  audience, scopes and per-tool schema and authorization.
  [AG-UI schema](https://docs.ag-ui.com/spec/1.0/schema.json)
  [AG-UI interrupts](https://docs.ag-ui.com/concepts/interrupts)
  [MCP versions](https://modelcontextprotocol.io/specification/versioning)
  [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
  [SDK license](https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/LICENSE)
- **OpenAI-compatible local endpoints**. Negotiate against the actual locally configured server
  and validate streaming and tool schema fidelity. Restrict addresses, bind tool turns to
  scoped authorization, and avoid sending data to a remote endpoint under an offline profile.
  No local server is assumed. [Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

## Packaging and runtime constraints

- Candidate dependencies include Pydantic and Typer (MIT), optional FastAPI (MIT), Python
  stdlib SQLite (SQLite upstream is public domain) and safe YAML. Review transitive release
  lock metadata and native wheels during packaging. Local Python 3.12 and 3.14 report SQLite
  3.50.4. Concurrent WAL profiles require a verified fixed build or backport. Platform
  evidence must identify the actual linked library, Python distribution and OS.
  [Pydantic license](https://github.com/pydantic/pydantic/blob/main/LICENSE)
  [Typer license](https://github.com/fastapi/typer/blob/master/LICENSE)
  [FastAPI license](https://github.com/fastapi/fastapi/blob/master/LICENSE)
  [SQLite public domain](https://www.sqlite.org/copyright.html)
  [SQLite WAL fixes](https://sqlite.org/wal.html#the_wal_reset_bug)
- Docker CLI 28.5.1 observed. The daemon was not verified. Compose syntax,
  actual container health, volume layout, network containment and non-root policy are
  release checks. Pin OCI digests and CI action commits. Build GitHub Actions and GitLab
  CI from independently verified templates. [Compose specification](https://docs.docker.com/reference/compose-file/)
  [GitHub Actions security reference](https://docs.github.com/en/actions/reference/security/secure-use)
  [GitLab CI YAML](https://docs.gitlab.com/ci/yaml/)
- Anthropic's workflow patterns, Kiro Powers and experiential learning research inform the
  design. ALVEO's Power manifest is its own versioned schema. Evals and human review
  govern portable procedural knowledge separately from private histories.
  [Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
  [Kiro Powers](https://kiro.dev/docs/powers/)
  [ExpeL](https://arxiv.org/abs/2308.10144)
  [Voyager](https://arxiv.org/abs/2305.16291)

## Release automation

Reviewed 2026-12-13 for ADR-032. All actions run from immutable commits.
They are CI tools and add no dependencies to the installed CLI.

| Component | Role and boundary |
| --- | --- |
| [Release Please Action 5.0.2](https://github.com/googleapis/release-please-action/tree/668c1de704f17c706ec89857d41bc761a4835d9a) and [Release Please 17.12.0](https://github.com/googleapis/release-please/tree/2768360c56c9ed25f74e0d25f6953f607043f5f9), Apache-2.0 | Derive draft PRs from Conventional Commits. Its Python updater writes SemVer. Normalize the project and lock atomically. Disable native release creation. |
| [Download Artifact 8.0.2](https://github.com/actions/download-artifact/tree/9000827ccba6bdab643e8b6fd33ac0654aef8333), MIT | Retrieve one named Core artifact by run. Cross-run access uses a read-only token. Recheck the reviewed digest before publication. |
| [Attest 4.2.2](https://github.com/actions/attest/tree/1e69f48acb82d1966a394da916b4c1698aa569d6), MIT | Generate provenance on the trusted main workflow after host checks. Verify each file against the expected signer and revision. |
| [PyPA Publish 1.14.3](https://github.com/pypa/gh-action-pypi-publish/tree/7245906fb61fa33a13554f9d5fb856fe61758086), BSD-3-Clause | Upload the two Python artifacts with OIDC and PEP 740 attestations. Requires a matching publisher registered by the owner on PyPI. |
