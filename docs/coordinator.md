# Resume a team from chat

Ask “Where did we stop?” in your original coordinating chat. The ALVEO
Skill uses the registered project and its existing private journal. It
summarizes pending work and the next decision in your language. You can
also read the same local view yourself. Run `alveo team resume` in the
original folder when startup chose the journal. Ordinary one-shot status
includes stack signals and suggested checks. These are never test results.
Use `--feature` to see ready Spec Kit tasks. When you provided a custom
journal, keep using it explicitly.

```sh
alveo team resume --root . --store "$STORE"
alveo team resume --root . --store "$STORE" --feature specs/001-site --json
alveo team resume --root . --store "$STORE" --watch
```

Set `STORE` to the absolute path of the original private directory outside
the checkout. An empty directory cannot recover previous assignments.
If expected staff are absent, locate the original store before continuing.
Use `alveo team chat --store "$STORE" --status` for private host identifiers
and turn markers. A missing command on an older installation is a reason
to check the installed version. Keep the original setup and local Skill.

## When work stops

In the development build, ask the coordinator **“Where did we stop?”**
The first line counts recorded code tasks across the project. For example,
**2/3 verified · 1 applied · 1 unresolved** means one task has been applied,
one is in a verified patch awaiting approval, and one still needs work.
Several tasks can share a patch. Future tasks do not enter these counts.

| What you see | What to do in the same chat |
|---|---|
| Docker unavailable or a download required | Ask to preview setup without a runner. You can still plan. Request a fresh preview before preparing test tools. |
| Several groups or a different feature | Select the original group and Spec Kit feature. Check the recipients before proceeding. |
| Unconfirmed or overdue delivery | Ask to check the original turn and receipt. Five minutes of silence calls for inspection. Keep the reservation until delivery is known. |
| Chat service unavailable | Ask for one pass of approved local checks. After reconnecting, check the original receipts and refresh availability before any dispatch. |
| Worker failed | Review a proposed replacement if available. A new recipient needs a fresh assignment approval. |
| Verified patch | Review the diff, tests and independent review. Apply only the exact preview you accept. |

For the same read-only decision in a terminal with the default journal, run

```sh
alveo team resume --decisions --json
```

Keep the original project and journal together across CLI changes. Check
the [installation type and rollback procedure](local-update.md) before
upgrading. A shared uv tool store needs a different installation path.
Return to the project and compare the tasks, people and pending receipts
with the previous decision before approving new work. If the journal
cannot be found, locate the original store before continuing.

## Ask for a complete stage in one message

> ALVEO, continue this project. Show me the largest stage you can verify.
> Once I approve it, handle tests, review and repairs. Stop at a patch
> or a decision only I can make.

Use the development build with its matching [Codex Skill](../integrations/README.md).
In the original project chat, the coordinator checks the journal before
proposing work. It uses the selected Spec Kit feature when available.
If the feature has no task list yet, finish that list before asking for
new work. An outstanding message takes priority over new assignments.

Review the proposed [milestone](#run-a-reviewed-milestone) once. A busy
reviewer can delay the next step without requiring a second approval.
When the same chat returns, ask **“ALVEO, continue the approved stage.”**
An uncertain delivery requires checking the original conversation before
another send. Once the patch is ready, inspect the changes and results.
Applying the patch is a separate decision.

For changes to existing files or mixed stacks, review a narrower group
with explicit file and check scopes. An unsupported milestone does not
silently become a text assignment.

## Get local notifications

Ask **“Notify me here when a milestone finishes or you need my input.”**
From a registered project you can also run

```sh
alveo team resume --notify --watch
```

Add `--quiet` to see only blocks and decisions, including patches awaiting
approval. Add `--feature "$FEATURE"` to focus on one feature. Omit
`--watch` for one check. With `--json` each report contains a
`notifications` array of fixed labels, messages and counts.

Completion requires recorded application of the final wave. A ready patch
still needs review. The watcher suppresses repeats within this run. A block
can appear again after it clears, and restarting reads the current state
afresh. Stop with Ctrl-C. Nothing is sent outside the terminal or stored
as notification history. Use `alveo team resume` for project details.

## Ask about a decision

“What needs me?” uses `alveo team resume --decisions`. Each code group
shows the tasks, the current wave when applicable, how many tasks have
passed checks and review, and whether a combined patch is ready.
Stale proposals lose their readiness. A displayed checkpoint grants
no permission to dispatch, retry or apply changes.

“How did the team do?” uses `alveo team resume --quality`. Add
`--feature specs/001-site` to narrow the results or `--json` to read
the counts. Each author assignment counts once. Recorded repairs stay
with it. Two passing checks on successive versions count as two checks.
Each reviewer response is a separate observation. Pending operations
and confirmed unsent work stay out of the samples. A reviewed patch
becomes applied only with its application receipt. A closed text task
reflects its canonical checkbox. Neither implies a measured quality gain.

The report groups by role, task type and matching skill guidance.
This identifies the instructions supplied to the role. The current
journal cannot prove which model answered or whether it followed the
guidance. Missing values are unknown. Avoid comparing small samples.

“Which decisions apply?” uses `alveo team memory --json` in a registered
Markdown project. In a Spec Kit project select a feature and optionally
a task, for example `--feature specs/001-site --task T001`.
Add a bullet such as `- Decision [storage]: SQLite` to the existing plan.
Keep the returned revision and source lines. To check work in the same
chat, pass an explicit report on stdin with the same selectors and
`--check`. Replace the revision below with the original one.

```json
{
  "revision": "<original revision>",
  "observed": {"storage": "SQLite"},
  "covered": ["FR-001-001"],
  "complete": false
}
```

Set `complete` only for an exhaustive requirement list. Unknowns,
conflicts and stale revisions need inspection. The check compares
explicit observations and keeps chat transcripts out of project memory.

## Read the report

- **Staff** shows recorded bindings, direct activity, reservations and
  running turns. Verify availability in the host before assigning work.
  A reserved call may already have reached its recipient. Reconcile it
  against the original host turn. Never retry a call of unknown outcome.
- **Review and delivery** distinguish a returned text proposal from Guided
  and Balanced code steps. The coordinator checks previously approved inputs
  again. Stop on changed evidence, an exhausted allowance or an uncertain
  application. By default patch application leaves the checklist open.
  [Combined acceptance](accept.md) requires approval of the patch and
  exact Spec Kit checkboxes together. Publication stays separate.
- **Open and ready** use the explicit Spec Kit feature. The report lists
  up to 32 ready IDs from the first eligible wave after excluding outstanding
  work and current proposals. Review permissions, dependencies, overlapping
  writes and host capacity again at assignment. For a registered project
  without SDD omit the feature and select a local Markdown request in chat.
- **Next** recommends a decision. A report never starts a worker, tests
  a patch, approves a plan or changes a checkbox.

With `--watch` the local process samples every two seconds until Ctrl-C.
It releases the project lock between observations, emits changed snapshots
and stops if the registration or private journal identity changes. Combine
with `--json` for one JSON object per line. Native host activity becomes
visible when a coordinator records it. There is no background service or
automatic host polling.

## Ask only when a decision is needed

> Take independent tasks from the first ready group. Show the plan once.
> Continue under Balanced and bring me the verified patch or a blocker.

In the development build, use the matching coordinator Skill in the
original chat. For one task use `"code":"auto"`. For parallel work the
Skill can request `"code":"auto-group"`. The planner considers up to 32
independent rows in the first eligible wave. It pairs new modules with
their tests, uses one profile and selects distinct available authors plus
a separate reviewer. Additional authors need a matching specialty. File
names alone cannot assign a task to QA. Review each recipient, prompt
and file scope in the group's single preview. Existing files require
explicit scopes. A later wave needs its own plan.

The coordinating chat handles routine work while active. To watch
recorded progress separately, open a terminal in the project.

```sh
alveo team resume --store "$STORE" --feature specs/001-site --decisions
alveo team resume --store "$STORE" --feature specs/001-site --watch --decisions
```

Omit `--feature` for a local Markdown request. The first command shows
who needs to act now. The second exits at the first owner checkpoint.
It waits through ordinary activity and gives a reservation up to 30
seconds or a test up to three minutes to report back. These intervals
only affect notifications. Silence requires reconciliation. Never repeat
an uncertain call. Ctrl-C stops observation and leaves active work alone.

The full JSON report includes `decision` and, for Spec Kit, a `milestone`
forecast. Its task count assumes all preceding waves were accepted.
A forecast never authorizes execution. For example, a ready Astro build
can still require a scope decision. Review [static Astro checks](astro.md)
separately. A stale patch stays blocked even if the overlap looks
mechanically resolvable. The conflict summary distinguishes a candidate
needing retests from a manual decision or unavailable evidence.

## How the host advances a group

The host verifies the local project and original coordinating chat, then
reads `team chat --status`. For approved work it calls
`alveo team coordinate --chat` with private JSON on stdin containing
`coordinator` and `group`. On return it can omit the group to find one
unambiguous outstanding grant. Keep that group for subsequent calls.
The command runs eligible local checks and returns control to the host.
At refresh, include the returned `cursor` and all fresh employee `threads`
with those same two identifiers. A cursor identifies a journal position.
It cannot grant permission. The lower-level `team chat` action `advance`
is still available. Run only one coordinator.

| Result | Coordinator action |
|---|---|
| `idle` or `select` | No outstanding group or multiple possibilities. Do not start a new one. |
| `busy`, `stopped` or `reconcile` | Check the runner or original outstanding operation before continuing. |
| `refresh` | Read status and every current host thread again. Supply fresh observations with the current cursor. |
| `reserved` | Perform exactly the returned host call once. Observe the turn before continuing. |
| `wait` or `waiting` | Wait for availability or the pending reply. |
| `passed` at integration or `patch` | Show the verified result for separate [acceptance](accept.md). |
| Stale, blocked, exhausted, checking, unknown or failed | Inspect the journal and evidence. Stop on uncertainty. |

Each author can receive at most one repair within the approved allowance.
The coordinator rechecks peer inputs before running further tests. It
keeps the checkout unchanged during integration. Neither the observer
nor the office invokes the host. A [CI snapshot](github.md) is advisory.

## Recover context in the same chat

Ask “Is the backend still on the right task?” or “Refresh the plan
here.” The Skill checks the journal before continuing and when a reply
looks wrong. The JSON `context` list names up to 32 affected roles and
tasks with a signal and a short reminder. For a pending code assignment
or recorded proposal, `checkpoint` shows the stage, profile, file counts
and recorded status without copying code. Treat these as historical
observations if the inputs have changed. In watch mode a local change
to pinned code can raise a warning before a reply arrives. `context_remaining` counts
additional warnings. The local view checks whether pinned inputs still
validate, whether a validated proposal omits a declared new file and
whether both a proposal and its direct repair failed tests. Check whether
an omitted file was actually required. The scope allows partial edits.

The journal never stores unmatched replies. For a selected completed
turn previously observed running, the coordinator can also run
`alveo team resume --store "$STORE" --json --check-turn`. Supply one
private JSON object on stdin with the original `coordinator`, the idle
`thread` object used for chat observation, `turnStatus` set to
`"completed"` and `marker` set to the observed first-line token or
`null` for a missing or malformed marker. Optionally include `task` if
the answer explicitly names its current task. Keep the answer itself
out of this check. It compares only this observation and records nothing.
It rejects unrelated turns and unconfirmed reservations. Use normal
reconciliation for turns that finished before observation.

These are signs to investigate. The CLI cannot measure a model's memory
or infer intent from prose. Review the current role, task, approved files,
last verified result and next checks with the owner in the original chat.
Leave uncertain receipts pending and verify the host before continuing.
Keep the same employee binding. The diagnostic sends nothing, opens no
chat, grants no access and never restores a spent repair. Resume only
through the existing approved workflow, then verify the next result.

## Plan files and staff

Ask “What files do we need?” for a selected feature. For the first eligible
task ALVEO checks names and local metadata for explicitly mentioned Python
or standalone web files. Existing names go into `files.context` for review.
Absent names appear in `files.create`. This step never reads their contents.
A missing proposal means the coordinator needs explicit scope. Include
unnamed dependencies yourself in the review. Confirm the paths and separate
editable files from read-only baseline tests before any source disclosure.
Automatic assignment planning remains limited to new files with a named
suite. Approve the exact assignment group before dispatch.

Ask “Who else do we need?” to see the task behind each missing specialist.
Suggestions use task wording and named code suites. Only eligible roles
within the project limits appear in `staffing.roles`. The chat coordinator
can prepare a subset with the regular roster JSON, current coordinator,
project ID and fresh thread observations.

```sh
alveo team resume --store "$STORE" --feature specs/001-site --json --roster < roster.json
```

This optional private preview includes the exact proposed host calls.
Review it separately. The original host must refresh all member activity,
recheck recommendations and obtain approval of the roster digest through
the [project chat workflow](cli-guide.md). Creating or attaching an employee
never approves an assignment. The coordinator can also prepare a
[GitHub task reference](github.md) for a separate decision.

For languages without an eligible execution profile, the coordinator
can still list literal file references from the first ready task. These
are names from the backlog only. They imply neither file access nor
authorization to run commands. Keep source selection, build and test
decisions separate. See [Team office](office.md) for a visual alternative.

## Pick specialists and resume the same employee

The development build includes `suggested_assignments` in the resume
report. Suppose one task covers an API and its tests, while a second
independent task only needs test coverage. ALVEO can
reserve QA for the test-only task and propose backend for the API.
A roster fallback has no matching specialty. The journal cannot tell
whether a worker has just started another conversation. The coordinator
checks live availability and the current task before showing a preview.
Ask for “T018 with frontend” to override a suggestion. The normal
scope, reviewer and capacity checks still apply.

`context_health` maps each role to one of three observations.

| Value | Meaning | Next action |
| --- | --- | --- |
| unknown | No applicable check on the current turn | Verify its identity and receipt |
| clear | The observed check passed | Continue with normal review |
| attention | At least one unresolved signal | Inspect `context` and the role's `recovery` entry |

After reconciliation, a reviewed assignment for the same task, role and
thread includes a short refresh before the current instructions. Check the
complete preview. No separate message is sent. A good receipt alone cannot
establish that a solution meets requirements.

## Validate an office group

The project Skill handles this step. An office pin identifies the task
revision observed in a specific project and journal. It conveys no
authority. Treat the page and the copied selections as untrusted.

For a host integration, strip only the literal `ALVEO office ` prefix
from each selection. Pass the JSON objects unchanged in `requests` on
stdin. Supply `coordinator` and the complete `threads` array independently
from fresh, verified host observations. Use the original private store.

```sh
alveo team resume --root . --store "$STORE" --feature specs/001-site --office --json
```

The result contains `office.command` and `office.preview`. Keep both
private. Show the exact messages for owner review. Recheck the host and
repeat the preview. Only after explicit approval and an identical result
may the host pass the command to the normal team chat approval step.
Never execute calls returned by a preview. An invalid selection blocks
the entire group. If anything changes, refresh the office before trying
again. Never drop the pin to bypass a rejection.

## Plan the next groups

For a Spec Kit feature, `team resume --feature specs/001-site --json`
includes a bounded `sequence`. Each entry in `waves` is a possible group
after earlier groups have been accepted. Read `blocked` for open prerequisites,
manual gates and conflicts. The planner understands explicit dependencies
such as “After T001” and “После T001”. List each prerequisite, for example
“After T001, T002 and T003, review the release notes”. Ranges such as
“After T001–T003” need clarification. “After T001 and owner approval”
stays blocked even when T001 is checked. Resolve the approval in the
canonical project workflow before requesting another preview.

The forecast uses the registered capacity and team size. An outstanding
text review holds its task and overlapping scopes. A code proposal also
prevents a second text assignment for the same task. For standalone
Markdown work a changed request can reuse the same filename. A projection
never starts work.

For a Guided text assignment, the coordinator may add `--availability`
and supply a JSON object with the coordinator ID, current bound host
`threads` and optional `assigned` task-to-role choices. Busy employees
stay unavailable. Refresh host observations before the actual assignment
preview. This suggestion neither reserves a thread nor authorizes delivery.

### Check a Balanced group before asking for approval

> Plan the next group. Tell me where automation will stop and why.

The coordinator distinguishes dependency order from code readiness.
For example, the checklist may show four successive waves and then a
manual design review. If the first task requires an Astro content
collection, `milestone.code_checkpoint` identifies that task immediately.
The remaining dependency forecast is still useful for scheduling.

`milestone.conditional_tasks` counts consecutive tasks that appear to
have the necessary names, tests and roles. It checks at most 32 projected
tasks and only inspects local file metadata for current ready rows.
A later task that needs the same file will require an explicit scope.
Neither the count nor a checked dependency is evidence of execution.

| Checkpoint | Next step |
|---|---|
| `missing-artifacts` | Restore the canonical feature plan. |
| `explicit-scope` or `test-scope` | Name the files and checks needed to demonstrate the task. |
| `existing-file` or `prior-target` | Decide which files can be edited and which are read-only context. |
| `astro` | Select one [explicit Balanced scope](astro.md#work-on-an-astro-task-in-balanced) for collection work. Use `team astro --collections` for a separate snapshot. |
| `staffing` | Review the required developer and independent reviewer. |
| `limit` | Refresh the forecast after accepted work. |

For a requested group of new files, the host uses `--availability` with
`mode` set to `balanced`, the original coordinator, a fresh observation
of each bound thread and optional `focus`. Omit `assigned`. Keep explicit
assignments on the ordinary manual preview path. A busy primary author
or reviewer returns a wait decision. No text assignment is substituted.

Compare `availability.plan_id` to the `plan_id` in the full
`team chat` preview for `"code":"auto-group"`. Use the same feature,
coordinator, focus and thread order. A changed identifier requires a new
preview. This identifier cannot authorize a call. Show the actual files,
messages, recipients and digest for the owner's decision.

When tests fail or the reviewer requests changes, an authorized repair
reminds the original author of the current task, reason and omitted files.
The reminder travels in the repair itself. It cannot grant an extra attempt,
create a chat or trigger a message when files are missing.

## Run a reviewed milestone

> Plan the next two waves. Show who gets each task, which files travel
> between them, and where you will stop. Leave the patch for my review.

In a registered Spec Kit project the coordinator can ask for one approval
covering several groups. For example, an author creates a parser and
tests. Once the tests pass and a separate reviewer approves the parser,
another author can build a formatter using its verified source. Both
modules and their tests run together before you see a combined patch.
The checkout and checklist stay untouched until [acceptance](accept.md).

The host supplies action `milestone` to `team chat` with the original
`coordinator`, `feature`, fresh idle `threads` and `"waves":"auto"` for
the longest supported sequence of whole waves, up to eight. Use a number
from 1 through 8 to request an exact count. `selection.more_work` flags
remaining scope outside the approval. The preview lists every objective, author, reviewer,
new file, read-only dependency, check profile and repair allowance. The
normal approval procedure binds the complete input and journal position.
The first reservation contains only the first wave. Continue with
the same group. At `refresh` with step `wave`, refresh
the whole roster before continuing. Multiple calls in one reservation
can run in parallel. Each call is single-use.

- Use a single standalone Python unittest or web profile and up to 32
  tasks with disjoint new modules and their own tests. The combined
  snapshot must fit the normal file and prompt limits.
- Reference dependencies by task ID. All predecessors must be inside
  the approved milestone. A checked box alone carries no code evidence.
  An employee receives the listed ancestor modules as read-only inputs.
  Predecessor tests and earlier conversations stay out of the handoff.
- Keep existing-file changes, unsupported profiles, human decisions
  and ambiguous prerequisites in separate reviewed assignments.
- One failed receipt per task can trigger a same-chat reminder. The
  original host must confirm the recorded running turn, exact original
  prompt and a nonempty completed answer with a missing or wrong marker.
  Supply `originalPrompt` with the normal `observe` input for this case
  only. A fresh reservation repeats the pinned assignment with a short
  reminder. Observe the new turn. A second mismatch blocks the group.
  Never infer context loss from an absent result or an unrelated turn.

### Wait or stop

The original host can explicitly start
`alveo team coordinate --root ROOT --store STORE` and pass a private
JSON object with `coordinator`, `group` and the current `cursor` on stdin.
This foreground process watches recorded running turns and drives local
checks after receipts arrive. The host still records the replies. The
process exits when it needs fresh host input, owner review or reconciliation.
It installs no service. Ctrl-C stops local waiting. To resume, check status
and start again at the current cursor. Never resend an uncertain call.

### Continue after the chat closes

Ask “Keep checking this approved group locally for ten minutes”.
The coordinator adds `--detach --seconds 600` to the same command,
with the same private input. The default lifetime is 900 seconds and
the maximum is 3600. One group has one runner slot. The runner can
finish local checks using recorded receipts. It cannot reach the chat
host, apply a patch, start another group or install a service.

For these follow-up commands provide only the original `coordinator`
and `group` on stdin. Keep using the same project and store.

- `alveo team coordinate --status` shows activity and the next step.
  At `refresh`, return to the original chat for host observations.
  At `reconcile`, check the original turn or unfinished check before
  any further action. A lost response never justifies a second send.
- `alveo team coordinate --stop` asks the runner to stop before the
  next step. It does not undo a check in progress.
- `alveo team coordinate --resume` reconstructs the position from the
  journal. Add `--detach` only when explicitly requested again.

The private runner file holds advisory state. The original journal
remains authoritative. A process that disappears during a reservation
requires reconciliation. A revoked group cannot restart.

To withdraw further authority send action `revoke` with the same three
fields to `team chat` using fresh status. Revocation survives restart.
It cannot retract messages, undo an in-flight effect or erase a pending
acceptance receipt. Reconcile any outstanding host operations.

### Changed files and CI

If an existing-file proposal conflicts with newer edits, preview
`alveo team resolve --root ROOT --store STORE --task T001`. Add
`--feature` to disambiguate task IDs. A separate `--approve-plan DIGEST`
allows an unambiguous private merge and fresh checks. Review the
new patch separately. Ambiguous changes need a human decision.
See [draft PRs and CI follow-up](github.md#create-one-reviewed-draft-and-follow-its-ci)
for separate, revision-bound approvals. A milestone grants no GitHub access.
