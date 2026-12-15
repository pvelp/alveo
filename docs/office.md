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
