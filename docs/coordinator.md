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

The project Skill reads `team chat --status` after each operation. For an
active Balanced group it passes `action` set to `advance`, the original
coordinator, group and current `groups[group].cursor` to `team chat` on
stdin. The cursor identifies the journal position. It cannot grant
permission. Manual `next` and `integrate` commands remain available.

| Result | Coordinator action |
|---|---|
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
