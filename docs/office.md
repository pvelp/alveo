# Team office

Ask your coordinator to “show the office and tell me who is blocked”.
In a registered project with the local development build, run
`alveo office .` for the interactive view. Choose **Company** in a business
workspace to see [team workload, cash flow, publishing activity and lead
conversion](universal-projects.md#read-the-company-dashboard). Choose **Office**
to return to the team floor. A software registration keeps its own workflow.

To explore the standalone demo before registering a team, choose a new
private HTML filename and run

```sh
alveo team office --demo --output studio.html
```

Open the file locally. Choose a character, a name in the roster or a
recent reply to see that member's work. Use Tab and Enter to navigate.
Rooms hold six people each. Labels can be hidden and the animation
pauses by default when your system requests reduced motion.

![The simulated team and selected coordinator](assets/readme/office.png)

In the development build, choose **Inspect desk** to zoom in on the selected employee. Their
monitor shows the current assignment or the number of assignments.
Read the list below it for individual task states. With focus in the
desk controls, use the left and right arrows to visit teammates across
floors. Escape returns focus to the selected employee on the floor.
On a phone use the arrow buttons and **Back to floor**.

Read the feed label before interpreting activity. The animation
illustrates the snapshot. Only recorded assignments change progress.
**Simulation** uses fictional tasks and cannot send work.

![Simulated frontend desk showing the active assignment and team](assets/office-desk.png)

[See the mobile layout](assets/office-mobile.png)

## Work through Needs you

The development build opens with **Needs you** above the floor. Start
with the first row. Unconfirmed turns and missing application receipts
come first, followed by blockers and context warnings, patch decisions,
guided checks and planning. For an overdue turn, check the original chat
and its receipt before doing anything else. For an uncertain application,
check the patch receipt with the coordinator. Avoid repeating either action.

Choose **View** to open the employee's profile, including teammates on
another floor. Review the reason, suggested next step and recorded work.
Use **Back to inbox** to return to the same decision. For **Ready to
assign**, choose **Plan** to jump to the first ready task. Use Tab to
choose another. These steps only change your view.

The counts summarize recorded assignments, including waiting work and
applied patches. Routine Balanced checks stay on the task board. The
inbox can be clear while the team is working. Check the source label
before acting. A paused feed, import or simulation cannot confirm the
current state. Review the feature and task in the coordinator, especially
when the same short ID appears more than once.

## Follow your project

Use the original project and private journal. Keep the output in a
private directory outside the checkout. The command creates new files
and refuses to overwrite an existing export.

```sh
alveo team office --root . --store "$STORE" --output "$PRIVATE/team.html" --watch
```

Open the HTML file in a local browser that supports the file picker.
Choose **Follow** and select the adjacent **team.office.json** created
by this command. Only select the matching file. Stop following in the
page or press Ctrl-C in the terminal to stop the observer. The page
shows when the feed is stale. Without a supported picker, or without
`--watch`, the exported page works as a standalone snapshot.

The observer reads the registered journal every three seconds. The
coordinator must still record new host activity. Walking and gestures
illustrate work. Only recorded status changes count. A passed integration
still needs [separate acceptance](accept.md). A recorded application
does not close the backlog item. Use [team resume](coordinator.md)
for full task details including the feature directory when IDs repeat.

Both files contain roles, states and short task IDs. Keep them private.
They omit messages, source files, checkout paths, host IDs and approval
tokens. A random session identifier pairs each watched export with its
updates. It grants no permissions. The page makes no network requests.

## Send one request from a live office

Ask the original coordinator **“Use live office controls for this feature.”**
This requires a local host that can verify the current chat, keep a private
process open and show a confirmation. With a read-only host use the
[task planner](#inspect-an-employee-and-plan-a-task) instead.

1. Open the private page from the coordinator. Within five minutes choose
   **Follow** and select its adjacent `live.office.json`.
2. Select an employee. For **Assign**, first plan a ready task. The
   **Plan** route in **Needs you** takes you to the task tray. Choose
   **Preview** beside a recommended employee to see the draft and move
   focus to **Assign** when available. Check the recipient and task
   before choosing **Assign**. For
   **Request review**, choose the author of a single tested proposal.
   **Pause runner** requests a stop at the next safe point for one matching
   group. **Go to chat** targets that employee's bound chat.
3. Select the same folder's `request.json` and allow the browser to save it.
   The file carries just one selection. The temporary folder closes when
   the coordinator receives it or the session expires.
4. Review the exact action in the coordinator. Confirm within three minutes
   of selection or cancel. If the task, chat or journal has changed, open
   a new session. Check the coordinator's receipt before trying again.

The browser cannot approve work. Normal exports, simulations and imported
projects have no write controls. Requesting a pause preserves grants and
does not interrupt a running tool. A review still needs an independent
reviewer. Neither action applies a patch.

### Host protocol

Launch `alveo team controls --root . --store "$STORE" --feature "$FEATURE"`
with private pipes. Read the `follow` event for the page location. After
`selected`, supply one JSON line containing `coordinator` and the current
`threads` as for assignment, with explicit `archived: false` on each.
The host must authenticate these observations independently. Never take
them from the browser. Display the returned preview. Only after owner
approval repeat the fresh observations with `approve` set to its digest.
Close stdin to cancel.

For `reserved`, use the existing send and observe protocol once. For
`target-matched`, recheck the active project and target before using host
navigation. For `stopping`, wait for the runner to acknowledge the stop.
If the connection drops, inspect the journal before any retry.

## Switch views

Use **Tasks** to inspect work in progress, reviews and tests, items
needing attention and delivery. Select a card to return to the worker in
the office, including workers in other rooms. The board keeps parallel
tasks visible even when the avatar shows only the most recent state.
No card assigns, approves or changes a task.

Use **Night** to switch between the rainy skyline and sunset. Pause
also stops the passing train, rain and office screens. Select the cat
by the lounge table for a small interaction. These changes remain local
to the page and never affect a journal entry.

## Inspect an employee and plan a task

In the development build, select a worker to see recorded work,
[context checks](coordinator.md#pick-specialists-and-resume-the-same-employee)
and suggested practices for their role. These names describe general role
guidance. They do not certify active Skills. A scene at an architect's
table, a handoff, a test or a review illustrates the available records.
Confirm status in the journal before acting.

Select **Plan a task**, enter a Spec Kit ID such as `T018`, select the
prompt and copy it to the original project coordinator. Confirm the
feature if multiple lists use that ID. The coordinator checks the worker,
scope and dependencies before showing the usual assignment preview.
Nothing leaves the page until you copy it yourself.

## Request a worker's chat

Start the office with `--watch`, choose **Follow** and select the matching
updates file. Select a bound worker and choose **Open chat**. The page
selects a request you can copy to the original project coordinator. It
contains the role and a check value tied to this project and journal.
In the original coordinator, explicitly ask to open that employee's
chat. The copied line alone grants no permission.

The matching development Skill checks the private journal and fresh
local Codex metadata, then asks the native app to show the existing
chat. The browser and CLI stay offline. No message is sent and the
coordinator does not read the conversation. If a chat is archived,
the binding changes, the active turn cannot be checked from metadata
or the app lacks navigation tools, the coordinator stops. Refresh the
original view before trying again. A local match alone does not mean
the app opened the chat.

The control stays disabled in demos, imports and static snapshots.
Changing workers, losing the feed or receiving a different binding clears
the request. If the file is over 15 seconds old, check the observer and
select **Follow** again after it resumes.

## Switch projects offline

From a second registered project, export a single snapshot to a new
private filename. Use that project's journal.

```sh
alveo team office --root . --store "$STORE" --output "$PRIVATE/second.html" --snapshot
```

Open the project picker in the first office and choose
`second.office.json`. This stops following the original project. An
import is a static, unverified view. Return to the original office and
select **Follow** again to resume updates. Project names and paths are
omitted, so use recognizable private filenames.

## Compare selected projects

Choose **Projects** and **Add snapshots**. Select up to eight private
`.office.json` files. The dashboard numbers them in selection order.
It reads only the selected files and keeps the extra views in memory
until you forget them or reload the page. A batch with an invalid file
adds nothing. Use **Switch project** for a one-time view instead.

Each card lists the team and counts applied, blocked and stale work
entries. A block includes a failed check, exhausted retries or an
application awaiting reconciliation. Entries can share a task ID.
The applied count covers recorded patches only. Consult the canonical
task list for overall completion.

**View** opens one team's office and clears the previous drafts.
Only the original project supports **Follow**. Imported files are
unverified snapshots that cannot reflect later changes in permissions
or work. **Forget** drops the selected view and returns to the original
if needed. It leaves the source file untouched. Keep exported files
private and replace outdated copies yourself.

## Read the development timeline

Open **Timeline** to inspect up to 100 recent transitions in journal
order. Use the event type filter to isolate authorizations and
revocations, agent activity, proposed changes or check outcomes. The
numbers count displayed transitions in the full history, including
the older entries omitted from the window. Older exports can lack a
timeline entirely.

Read **Elapsed** beside a result to see how long the stage took in the
local journal. Worker turns run from reservation to final report,
including any wait for dispatch, reminders or observation. Tests,
integration and regression checks run from check start to result.
Patch application runs from authorization to receipt. Parallel stages
can overlap. These intervals include waiting time and cannot measure
active effort. Missing, invalid or reversed times appear as **unknown**,
as do results in older snapshots without timing data. The timeline
exports durations only and keeps timestamps private.

An integration can pass before the owner authorizes a patch. **Patch
applied** requires a separate application receipt. If application is
uncertain, check the original coordinator before trying again.
When a feed expires, loses history or contradicts recent entries,
the view pauses. Check the original observer and select **Follow**
again after it resumes. A static export cannot verify a live grant.

![A synthetic project's journal through independent review](assets/readme/timeline.png)

## Compare delivery measurements

To use **Efficiency**, supply one anonymous campaign in the
[paired measurement format](../specs/014-universal-integration/measurements.md#review-a-paired-campaign).
Only include consenting participants. Keep the comparison conditions
and follow-up window consistent. Arrange pairs in observation order.

```sh
alveo team office --root . --store "$STORE" --output "$PRIVATE/measured.html" \
  --measurements < "$PRIVATE/pairs.json"
```

The report shows how many pairs had two acceptances and the accepted
fraction for each approach. Elapsed time, active operator time, defects
and context errors include every attempt, including failures. The trend
shows context errors per attempt for the last eight pairs in input order.
This is a fixed campaign summary in the original HTML. Live feeds and
snapshot files omit it. Without a campaign the dashboard reports missing
measurements. The office collects no timings in the background.

## Pick ready tasks from Spec Kit

Ask in your coordinating chat, “Open the office for specs/001-site with
ready tasks.” You can also create this private view directly.

```sh
alveo team office --root . --store "$STORE" --feature specs/001-site \
  --output "$PRIVATE/site.html" --watch
```

1. Choose a worker, then **Plan a task**. Pick a **Ready task**. Check
   the suggested role and the selected recipient. You can choose a
   different worker before copying the request.
2. Use **Select prompt**, copy the complete line starting with
   `ALVEO office` and paste it into the original coordinator chat.
   For parallel work copy one line per independent task and paste the
   lines together. Each worker can take one task in the group.
3. Check the recipients and actual task text in the coordinator's
   preview. Confirm once for the group if correct. This requests text
   proposals only. Code changes need a separately scoped plan.

The list contains at most 32 eligible IDs from the first open wave.
A task can be ready individually but incompatible with another selection.
Pending calls and unresolved blockers can leave the list empty. The page
cannot check current host availability. The coordinator [checks the group
again](coordinator.md#validate-an-office-group) before handing it off.

Without a feature, the office still offers a plain planning prompt.
Use the development CLI and its matching project Skill for scoped requests.

## Choose a view and stage an assignment

Switch between **Isometric** and **Classic** without losing the selected
employee. Select a character to inspect context warnings and filter recent
activity. The animation illustrates recorded states and respects reduced
motion preferences.

In a feature-scoped office, drag a ready task to an eligible employee
or select a task and choose the employee by keyboard or touch. Escape
cancels the selection. Check the draft before copying it into the
coordinator chat. A project change clears the selection. The demo
contains fictional activity and disables task planning. Selecting a
filtered reply moves keyboard focus to the employee it belongs to.
