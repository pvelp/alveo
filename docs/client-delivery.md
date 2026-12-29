# Deliver an approved objective to an installed client

Use an owner-controlled Mac for a text proposal or a
[scoped Python change](#review-a-python-change). The request must be assigned
to one employee in a Workspace, with the project specification provider
set to `none`. For Spec Kit tasks keep the canonical workflow and managed
worker gates. The default text transport sends only the screened objective
and fixed response instructions. It leaves code, role files, Skills, keys,
outbox metadata and task status local.

## Reuse OpenBot employees in Codex

**Development build only.** Use the [matching local plugin](../integrations/README.md#one-time-local-installation-for-codex)
in Codex and a [supported OpenBot Desktop](#openbot-desktop) on the same Mac.
The employee stays in OpenBot. Each linked Codex chat displays that employee’s
answers. The local project retains its registration, files and task list.

1. Open the **original folder** in Codex. If the project has never used
   ALVEO, review registration first, without creating native employee chats.
   Use a software team with eligible worker roles. Keep the original private
   journal. A copied folder or an empty replacement journal cannot restore
   the links.
2. In your project chat say **“ALVEO, reuse my existing OpenBot team in this
   folder. Show me the employees and add only missing chats.”** The coordinator
   checks the local record. For employees you have never linked, choose exact
   IDs from the permitted Desktop agents. Names and a shared role can match
   more than one person.
3. Review the proposed roles, existing threads and new greetings together.
   One approval reserves the links. Codex creates only missing chats.
   For an existing thread, choose an unused idle conversation. A native
   developer or reviewer cannot double as an OpenBot view.
4. In a linked chat try **“ALVEO, ask this employee for a checklist for
   reviewing a draft.”** Confirm the recipient and exact message separately.
   Only use an isolated text-only employee with Local scripts enabled.
   ALVEO checks the original receipt and attributes the reply. The result
   is advice. No task is accepted, file edited or role granted by a reply.
5. Next time, say **“ALVEO, continue this project.”** To check the links
   directly, use **“ALVEO, show my OpenBot team.”** Recorded links remain
   visible offline. New messages and pending replies need Desktop running.

To inspect just the local record from the original directory, run
`alveo team bridge --status`. Include `--store` with the original private
directory if you used a custom one. This command never contacts Desktop.
It reports recorded membership and pending work. Codex must still verify
the actual local threads. Without project chat tools, stop at inspection.

**Interrupted setup.** Ask the coordinator to reconcile the original
greeting. If you have verified that a greeting never started, select a spare
idle chat and approve only that missing link. If delivery is uncertain,
check the original conversation in Desktop. Never send a second copy, reset
the journal or create a substitute worker to get past a pending result.

The bridge does not copy conversations, model settings, credentials or
filesystem permissions. Both clients refer to the same local project.
Opening its folder in Codex grants the OpenBot employee no repository
access. Switching back to OpenBot means opening the original employee.
Live verification in both clients is [tracked separately](../specs/031-portable-team/tasks.md).

## Inspect the clients

```sh
alveo runtime clients --json
alveo runtime clients --codex-binary "$CODEX" --json
```

The check inspects Desktop files and checks the exact Codex binary before
running its version command in a fresh directory. It does not open a
provider account. A supported local installation still needs an authorized
recipient. Select one of the following options.

### OpenBot Desktop

Use [OpenBot Desktop 0.96.5](https://github.com/openbot-hub/openbot/tree/v0.96.5),
[0.95.0](https://github.com/openbot-hub/openbot/tree/v0.95.0),
[0.92.0](https://github.com/openbot-hub/openbot/tree/v0.92.0),
[0.89.0](https://github.com/nightly-labs/openbot/tree/v0.89.0)
or [0.88.0](https://github.com/nightly-labs/openbot/tree/v0.88.0)
in its standard Applications location. Review the
[separate license](https://github.com/openbot-hub/openbot/blob/v0.95.0/LICENSE)
before use. The [CopilotKit observer](openbot-integration.md) has its own setup.

Check that the intended Desktop app controls the local listener on a trusted
single-user host. ALVEO checks the bundle metadata, CLI digest and private
session files. It cannot independently attest the listening process or
control the agent's other privileges. Use a dedicated test agent with no
project mounts, tools or sensitive history. Check its model, account,
retention and spending limits in the app. In that agent’s settings, open **Permissions → Local scripts**. Enable it
only for the isolated agent. Other local software may then answer questions
and approvals for that agent. Query the local agent list explicitly. Disable Local scripts after use.

```sh
alveo runtime clients --agents --json
```

Select the exact ID. ALVEO reads the native automation session when needed
and accepts only a numeric loopback listener. It ignores proxy settings and
alternate automation directories. Keep the token in the app. Changing the
agent's name or restarting the app can invalidate the pinned session.
Reconcile an existing delivery in Desktop before starting new work.

### Codex

Use the [pinned 0.175.0 CLI](https://github.com/openai/codex/releases/tag/rust-v0.175.0)
on macOS ARM64. Set `CODEX` to the canonical executable path. Provision a
dedicated home directory and native login outside all sources and private
stores. `WORKER_HOME` must contain only `.codex/`, with only the native
`auth.json` in it. Both directories require mode 0700 and the single-link
file requires 0600. Keep credentials under the worker operator's control.
Never use your everyday account directory or put credentials in the project.

Set `BOUNDARY` to the absolute path of an independently reviewed macOS
sandbox profile outside that home. It must restrict access to the disposable
worker, permit the pinned executable and temporary working files under
`/private/tmp`, deny reads of the literal path supplied as the `DENIED`
parameter and restrict egress to the approved service. The operator must
verify those restrictions. The built-in positive and negative probes check
schema access only. The client runs one ephemeral read-only turn with native
tools disabled, bounded streams and a 75-second deadline. A local timeout
cannot confirm remote cancellation or charges. Use a fresh home per transfer.

## Send independent Spec Kit tasks to OpenBot

Use the interactive batch command from a registered Spec Kit project with
the packaged software team. Start with `alveo setup` and choose `starter`
if the project already uses Spec Kit. Prepare isolated Desktop agents with
Local scripts enabled. Each agent needs a separate conversation free of
private context, unrelated turns and tools. Keep the same owner-only
journal outside the project across all sessions.

```sh
mkdir -m 700 ../site-state
alveo run batch --feature specs/001-site --store ../site-state
```

For example, the canonical `tasks.md` might contain these rows.

```markdown
- [x] T001 Agree on the article format
- [ ] T002 [P] Propose keyboard navigation for src/navigation.ts
- [ ] T003 [P] Propose a reduced motion test for tests/motion.py
```

Enter `T002=frontend,T003=qa` and choose one real agent per role by number.
Review the two exact texts, recipients and call limit before confirming.
The journal remembers these role bindings. To change one on a future
batch, add `--bind frontend=AGENT_ID` using an ID from
`alveo runtime clients --agents --json`. A binding grants no background
access. Only the displayed task summaries and instructions are sent.
This is text proposal mode. Use the separate [Python change
workflow](#review-a-python-change) to exchange files, run tests and review patches.

Select the first open sequential task or a subset of the first parallel
group. Each parallel task needs a distinct role, agent and disjoint
relative paths in its summary. The coordinator checks phase boundaries
and explicit task references. Review implicit dependencies yourself.
Specify `--parallel 1` to serialize a wave. The team limit applies otherwise.
By default the batch shares two calls per selected task, including the
initial sends. Set `--max-calls` to adjust the pool before authorizing.
Project step ceilings still apply. Desktop cannot enforce per-task prices,
token counts or execution deadlines. Hard limits it cannot honor block the
batch. Check actual billing and tool permissions with your provider.

```sh
alveo run batch --feature specs/001-site --store ../site-state --assign T002=frontend --check
alveo run batch --feature specs/001-site --store ../site-state --assign T002=frontend --rework
```

The first command verifies the source snapshot and stored response, or
queries a pending delivery by receipt without sending a new message.
The second asks for feedback and previews a correction for approval.
Rework consumes the original budget. Inspect all proposals before changing
the checklist. Suggested checks have not been executed. ALVEO never marks
the tasks done or changes Desktop permissions.

An unknown outcome blocks new sends in this journal. Resolve agent prompts
in Desktop, then use `--check`. If inputs changed, use `--reconcile` instead
of `--check` with the original assignment. Explicitly confirm withdrawal
of an unsent reservation or discard a terminal result verified against the
original session. A started request without a receipt, a changed session
or a still-active delivery stays blocked. Never bypass it by switching
journals or registering again. Never resubmit an uncertain request.

## Approve one delivery

1. [Prepare a private brief](cli-guide.md#prepare-a-private-task-brief).
   Check the role, request text and source digest. Choose a self-contained
   objective with no private paths, links or credentials.
2. Follow the [exchange instructions](../specs/006-runtimes/evidence/file-exchange.md#prepare-a-manual-exchange)
   to issue a fresh portable packet. Before pinning the policy, obtain
   authorization for `deliver` in addition to `read`, `export` and `return`
   in **every** policy layer. The ordinary manual policy cannot send.
   Use the appropriate values below. Keep the two signing identities separate.

| Client | Assignment runtime | Policy destination | Other policy fields |
| --- | --- | --- | --- |
| Codex | `codex` | `codex` | Omit `desktop_agent` |
| Nightly Labs | `openbot` | `openbot-desktop` | Set `desktop_agent` to the exact approved ID |

3. Use the run ID, journal, Workspace store, outbox, issued packet SHA-256
   and independently reviewed policy pin from that exchange. The example
   runs in the registered project root.

```sh
deliver_objective() {
  alveo run deliver "$RUN" --store "$STATE" --workspace-store "$WORKSPACE" \
    --outbox "$OUT" --packet "$SHA" --authority-sha256 "$PIN" --json "$@"
}
```

For Desktop, preview with `deliver_objective`. For Codex, preview with the
following command and keep the same options for approval.

```sh
deliver_codex() {
  deliver_objective --codex-binary "$CODEX" --codex-home "$WORKER_HOME" \
    --codex-boundary "$BOUNDARY" "$@"
}
deliver_codex
```

4. Verify the exact recipient, session, objective and provider exposure.
   Desktop previews query the agent list locally. No preview sends the task.
   Sending may incur charges. After approval set `DELIVERY_APPROVAL` to
   the preview's `approval` value. Run only the matching command.

```sh
# Desktop
deliver_objective --approve "$DELIVERY_APPROVAL"
# Codex
deliver_codex --approve "$DELIVERY_APPROVAL"
```

## Inspect and recover

Run `deliver_objective` without approval to read the saved receipt. For a
pending Desktop message, `deliver_objective --refresh` queries only its
existing delivery. A `needs-person` state requires attention in Desktop.
The pending list is agent-wide. Never infer approval from chat text.
A completed delivery can have no text answer.

Read any returned `reply` relative to the private journal directory. The CLI
and journal omit the answer text. Verify the recorded digest and review the
content as untrusted input. Use the original signed exchange return and
independent human review for acceptance. ALVEO never signs on a worker's
behalf or changes the project from this response.

A claim is durable before dispatch. When the result is uncertain, inspect the
provider history and reconcile manually. Do not retry the send, restore an
older journal to bypass the claim, or infer that the provider stopped.
After cancellation, expiry or a session change, use the original client
for reconciliation. The local locks are held during bounded delivery, so
other operations in that project may wait for the command to finish.

## Review a Python change

For example, ask Codex to fix an inclusive boundary, run the tests on
the proposed files, then ask OpenBot to check missed edge cases. The
reviewer sees the objective, original code, replacements, test status and
count. Use two isolated recipients. An opposite client can still share a
model, account or history. Check those separately.

Before issuing the portable exchange above, add this property to the
private policy for a Codex assignment. Substitute the actual agent ID.

```json
{
  "code": {
    "editable": ["percent.py"],
    "context": ["test_percent.py"],
    "create": [],
    "profile": "unittest",
    "review_agent": "REPLACE_WITH_DESKTOP_AGENT_ID"
  }
}
```

For an OpenBot author, use the OpenBot assignment, set the top-level
`desktop_agent` and omit `code.review_agent`. Codex then reviews. In
each of the six layers add `code-change`, `code-test` and `code-review`
to the approved delivery operations. Recompute the policy pin and issue
a fresh exchange. The signed human return process stays separate.

- Use existing relative Python paths for `editable` and read-only
  `context`. Reserve missing paths in `create`. Include all imports and
  tests required by this example. Keep trusted tests in `context`.
- Select at most 64 distinct UTF-8 files. Each prompt and reply has a
  24,000-byte limit. Leave room for both versions in the review prompt.
  Desktop also limits the encoded request to 32,768 bytes. Inspect all
  selected content for secrets yourself. Automatic screening is incomplete.
- Have Docker running locally on the default Unix socket with the following
  image already cached. ALVEO never pulls it automatically.

```text
ghcr.io/astral-sh/uv:0.13.14-python3.13-trixie-slim@sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a
```

Use the two shell functions defined above. Run one command at a time.
Read each preview, verify the recipient, file hashes, patch and limits
where applicable, then set the corresponding variable to its `approval`.
Skip an approval to stop. Swap the client functions for the reverse order.

```sh
deliver_codex --stage change
deliver_codex --stage change --approve "$CHANGE_APPROVAL"

# Inspect the patch under $STATE before executing its contents.
deliver_objective --stage test
deliver_objective --stage test --approve "$TEST_APPROVAL"

deliver_objective --stage review
deliver_objective --stage review --approve "$REVIEW_APPROVAL"
# Only for a queued Desktop stage. Use --stage change for a Desktop author.
deliver_objective --stage review --refresh
```

Repeat the stage without approval or client options to read its receipt.
If Docker or the image is unavailable before the claim, fix the installation
and check the preview again. After an uncertain claim, reconcile manually.
Changed sources or policy require a fresh exchange.

The offline runner discovers standard-library unittest cases in the root
and in `tests/`, with the root and `src/` on the module path. It runs in a
disposable non-root container with no host mounts or network, a read-only
root, 32 MiB temporary storage, a 256 MiB memory limit and a 30-second
execution window. It does not install dependencies or run shell commands
from the model. Failures, skips and zero executed tests produce a failed
receipt and exit 2. A verified failure still permits a review. Results
are observations from the same interpreter as the submitted code.

Read the private `reply` file for the findings and the `patch` file for
the unified diff. Verify their hashes against the receipts. A reviewer
can return `approve` or `request_changes` with file and line references.
Even an approval leaves `accepted` false. Check application with
`git apply --check "$STATE/$PATCH"` from the original project root,
where `PATCH` is the relative `patch` value. Apply separately after
human review. ALVEO leaves the original checkout untouched.

## Ask for a second opinion on an applied patch

Use this optional review after accepting a chat integration. The reviewer
does not join the Codex team. Its answer cannot change the site, approve
a task or change the original decision. First check the isolated recipient
using `alveo runtime clients --agents --json`.

```sh
alveo team second-opinion --root "$ROOT" --store "$STATE" \
  --feature specs/001-site --task T001 --agent "$AGENT"
```

Read the entire diff and test summary. A task in a combined integration
selects the whole patch. The command checks the original applied receipt,
reviews, retained worktree and current files. Test counts describe the
integration run. Temporary Astro Markdown inputs may have been removed
after acceptance. They remain verified in the historical snapshot.
Dependent handoffs are outside this review mode.

Repeat exactly the preview command with `--approve-plan DIGEST` only if
you approve that disclosure. One integration can have one delivery.
Add `--check` **without approval** to poll that delivery. A session change
or lost acknowledgement requires reconciliation in the original Desktop
session. Never retry by changing the store. Read the answer as untrusted
advice and verify each proposed finding independently.
