# Choose a runtime profile

Run `alveo runtime profiles --json` to see which capabilities ALVEO can verify for each
runtime. Run `alveo doctor --json` for installations detected on this machine. Both
commands work offline and leave provider accounts untouched.

| Provider | Candidate format | CLI observed in the integration audit | Versions admitted for managed execution |
| --- | --- | --- | --- |
| Codex | 0.175.0 | 0.46.0 | None |
| Claude Code | 2.1.345 | 2.1.296 | None |

For approved text and Python exchanges on macOS, see
[Codex and OpenBot Desktop](client-delivery.md). This separate transport
does not qualify managed execution.

### Set up a project

Install the vendor CLI separately if you intend to use its native client. Configure the
account using the vendor's sign-in or API mechanism for your intended mode. Review the
packaged instructions and create a draft for an existing product repository.

```sh
alveo bootstrap guide --runtime codex
alveo bootstrap draft product --kind software --runtime codex --root . --preview
alveo doctor --require-runtime codex --json
```

Use `claude-code` in the same commands for Claude Code. The last command exits with
status 2 while execution qualification is outstanding. The draft and setup preview can
still be used locally. [Project setup guide](cli-guide.md)

### Check one installed profile

Select a profile ID to inspect the local installation and its outstanding requirements.
Add `--require` for each capability your task needs. Inspection alone exits with
status 0 when a report is available. Requiring an unavailable capability returns
the same report with status 2.

```sh
alveo runtime profiles --profile codex-headless --json
alveo runtime profiles --profile claude-code-headless --require sandbox --require files --json
```

The `installation` section reports a version hint from a recognized installation
layout. It uses the same lookup as `doctor`. The top-level `observed_version` remains
empty until a qualified binding is available. If you have an existing plain-text
capture of `codex exec --help` or `claude --help`, select it explicitly.

```sh
alveo runtime profiles --profile codex-headless --help-file codex-exec-help.txt --json
```

Use a regular UTF-8 file without symbolic or additional hard links of up to 256 KiB. ALVEO compares option declarations
with the selected headless interface. The report lists only expected options. An absent
capture leaves `flags.absent` unknown. An empty array indicates every expected option
appears in the capture. Captures carry no verified binding to an executable or isolation
policy, so runtime execution still requires independent qualification.
[Codex exec options](https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/exec/src/cli.rs) ·
[Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference)

### Interpret the evidence

Each provider has external, interactive and headless profiles. External mode describes
operator-managed work. Interactive mode requires an entitled native session. Headless
mode requires the provider's documented automation credentials and a qualified execution
boundary. Each profile lists the status and reason for shell, files, Skills, approvals,
session operations and the other runtime capabilities. ALVEO currently keeps managed
execution disabled in all six profiles.

- **Fixture** records checks of pinned file formats. Both providers have tests for native instruction and Skill projection. Headless profiles also have tests for event decoding, terminal outcomes and reported usage.
- **Audit probe** gives the historical CLI version inspected for the integration audit. The executable and version visible to the current machine's doctor can differ.
- **Live** reports qualification for release. No packaged profile currently has a complete independent campaign. A separate [native Codex 0.175.0 check](../specs/006-runtimes/evidence/native-codex.md) exercised authenticated synthetic requests, file denial, output collection, resume and process termination on one macOS ARM64 worker. Claude Code still needs an entitled API worker.

### Operator-mediated files

| Mode reported by ALVEO | Operator-selected material | Availability |
| --- | --- | --- |
| Manual file | A file chosen for a compatible client | Client-dependent. Delivery and result acceptance are unverified. |
| Work desktop | An explicitly selected local folder | Requires a suitable account, client and workspace permissions. Local-folder access can still involve cloud processing. |
| Work cloud | Files explicitly approved for upload or an authorized connector | Requires an approved destination, contents and entitled account. Delivery is unverified. |

Account access is unknown until checked by the operator. A required unavailable account
blocks that mode. The report neither opens a session nor transfers files. [Work client guidance](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

### Reproduce the checks

From the ALVEO checkout, run the contract tests and the read-only CLI test. They exercise
the provider-neutral port, both vendor formats, scoped native projection, profile
admission and the inventory. Authenticated execution requires separate live evidence.

```sh
uv run --locked pytest -q tests/contract/runtimes tests/integration/test_runtime_commands.py
uv run --locked alveo runtime profiles --json
uv run --locked alveo doctor --json
```

ALVEO ships its own adapters. The integration audit records source revisions, observed
versions and notices. Codex CLI uses Apache-2.0. Claude Code uses Anthropic's terms.
The separately audited Claude Agent SDK for Python 0.2.192 uses MIT for its SDK source,
with separate terms for the bundled CLI. [Integration audit](project/integrations.md) ·
[Codex license](https://github.com/openai/codex/blob/rust-v0.175.0/LICENSE) ·
[Claude Code terms](https://github.com/anthropics/claude-code/blob/v2.1.345/LICENSE.md)

## Add a runtime adapter

Start with the [outline adapter](../examples/runtime-plugin/outline.py). It extracts
Markdown headings with the packaged parser, hashes the result and releases the
in-memory document references after each invocation. Run it from the checkout.

```sh
uv run --locked python examples/runtime-plugin/outline.py
uv run --locked pytest -q tests/contract/runtimes/test_extension.py
```

1. Implement `alveo.domain.runtime.RuntimeAdapter` with integer `api_version = 1`.
   Return a `CapabilityReport` for the selected provider, mode, exact version and profile ID.
   Inheriting the protocol gives you typed failures for unsupported cancellation and resume.
2. Define an `ExtensionProfile` in the host, using a distinct provider and profile ID.
   Supply the exact set of capabilities independently reviewed for this offline fixture
   in `fixture_capabilities`. An empty set works for an ordinary in-memory task.
3. Register an explicitly constructed trusted adapter. The Python harness runs in the
   caller's process. Only use reviewed development code with disposable document contents.
   ALVEO never discovers or imports adapters from a project declaration.
4. Call `check_contract` from an async test. The adapter receives a synthetic scope, role
   and input reference `document`. Preserve the invocation ID and scope through collection.
   Emit one start and one successful completion. Keep provider session IDs consistent.
   Return opaque artifact references and confirm cleanup, including on failure.
   Check the returned artifact IDs against the expected result for your fixture.

```python
from alveo.providers.runtimes.generic import ExtensionRegistry

registry = ExtensionRegistry()
registry.register(profile, adapter)
result = await registry.check_contract(profile.profile_id)
assert result.evidence_kind == "fixture"
```

Use `registry.assess(profile_id, binding, required_capabilities)` to check worker eligibility.
The report treats fixture capabilities as unverified for worker execution. Live use still
requires independent runtime qualification, grants and a verified worker boundary.

## Coordinator integration

The following Python ports are for an installed, trusted coordinator. The CLI
inventory remains offline. Its six vendor profiles have no built-in execution grants.

### One managed task

1. Select the reviewed executable identity, configuration, isolated working root
   and separate private account home. Verify the current platform, confinement,
   credentials, immutable executable and required flags and capabilities.
   The host must enforce isolation across the whole process tree and prevent
   worker changes to the chosen roots. A private directory alone is insufficient.
2. Build the exact command with `CodexAdapter.plan` or `ClaudeAdapter.plan`.
   Use a screened UTF-8 prompt on stdin. For Codex, stage the exact UTF-8
   `headless.RESULT_SCHEMA` bytes in `alveo-result.schema.json` in the worker
   root. The broker checks the digest. Preview `ProcessTarget.intent`, obtain
   the required approval and bind the lease, current policy and both independent
   verifiers to a `ProcessBroker`.
3. Supply the matching `HeadlessGrant`, its live resolver, the broker and the
   approved prompt to the adapter. Prepare the exact context and role. Call
   `invoke` for a fresh task or `resume` for one expressly granted session.
   A changed project, employee role, worker, workspace, context revision or
   assignment grant invalidates the session. A new process needs a new effect
   approval. Both interfaces reject interactive approval requirements.
4. Iterate `stream` once. Progress is provisional. After completion, use
   `collect` for usage, session and artifact IDs and `artifact` for the
   validated proposal. A proposal contains a status of `proposed` or `blocked`
   and a summary. Apply the project's review policy before accepting it.
   Use `cleanup` to drop the in-memory proposal and input. The host owns the
   working directory, native session retention and disposal.
5. For a qualified cancellation profile call `cancel`, then drain the stream.
   An unknown disposition requires checking the effect journal. A process
   termination alone cannot establish whether a provider applied an effect.

The [pinned Codex exec interface](https://github.com/openai/codex/blob/rust-v0.175.0/codex-rs/exec/src/cli.rs)
uses JSONL, a read-only sandbox and a fixed approval policy. It runs in a
dedicated scratch directory without Git metadata. Provision the entitled
native OpenAI or API login inside the isolated account home beforehand.
ALVEO does not read or copy login credentials.

The [Claude print interface](https://code.claude.com/docs/en/cli-reference)
uses stream JSON, restricted tools, strict MCP configuration and the
[bare automation mode](https://code.claude.com/docs/en/headless).
For this profile an administrator must independently provision and qualify
the immutable API key helper at `/run/alveo/anthropic-api-key` in the worker.
ALVEO does not install it or pass keys in the host environment. Consumer
login is ineligible. Supply approved context explicitly. Native interactive
instruction and Skill projection is a separate workflow.

### Optional local model

`LocalModelBroker.complete` implements a bounded subset of
[Chat Completions](https://platform.openai.com/docs/api-reference/chat/create)
at `127.0.0.1` on an explicitly approved port. Use a dedicated, isolated local
server with no forwarding or external actions. Its operator must verify the
listening process, model version, capabilities and continued confinement.
A port number does not authenticate a process. Return the exact `LocalGrant`
and current `Access` from the trusted resolver, or return `None` to revoke.
The disclosure policy must permit this task's input for `local:model`.

Unmeasured optional features remain off. A required unavailable feature
blocks the request. Text-only results stay separate from validated proposals.
The only supported tool is a single argument-free `read_input` call for
the approved context digest. The coordinator must supply the scoped reader.
A response cannot select a path, command or other tool. The broker checks
access before and after the read and before the next request. It rejects
redirects, extra calls, incomplete output and unexpected model identities.
