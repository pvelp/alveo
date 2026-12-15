# Team office

Ask your coordinator to “show the office and tell me who is blocked”.
This feature is available in the development build. To see the controls
before registering a team, choose a new private HTML filename and run

```sh
alveo team office --demo --output studio.html
```

Open the file locally. Choose a character, a name in the roster or a
recent reply to see that member's work. Use Tab and Enter to navigate.
Rooms hold six people each. Labels can be hidden and the animation
pauses by default when your system requests reduced motion.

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
This development build can check the match locally. It cannot open the
chat, read its messages or send anything.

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
