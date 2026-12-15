# Resume a team from chat

Ask “Where did we stop?” in your original coordinating chat. The ALVEO
Skill uses the registered project and its existing private journal. It
summarizes pending work and the next decision in your language. You can
also read the same local view yourself.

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
  application. A separately approved patch application leaves canonical
  acceptance and publication to their own checks.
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
suite. All assignments still require their own exact approval.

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
