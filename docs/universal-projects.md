# Universal projects in the local development build

Open a folder and ask the coordinator to read `alveo start --guide`. If you
use the terminal, try one of these in a fresh folder.

```sh
alveo start "Manage a store and one backpack listing"
alveo start "Produce a 30-second vertical video from supplied footage"
alveo start "Build a website and manage sales for a travel agency"
```

Choose one idea per folder. A terminal prompts before saving. To return,
run `alveo start "continue"`. Open a private snapshot with
`alveo team office --output studio.html` and choose a new filename next time.
The installed public beta predates this workflow.

## Start a company from chat

In a new folder, ask your coordinator “Set up my travel agency. I need
sales, marketing and a website. Show me the first tasks.” Review the
departments, roles, tools, proposed work, dependencies, rule and indicator.
Confirm once to save the plan locally. Returning to the folder keeps the
team. The starter templates cover travel, marketplace and video work.
Other briefs get a general team without a preset event rule.

With the matching local build, the coordinator passes this input to
`alveo start --chat` from the chosen folder.

```json
{"work":{"action":"company","idea":"Start a travel agency with sales, marketing and a website"}}
```

For a write, review the result and repeat the same input with
`--approve-plan DIGEST` using the returned digest. A changed plan requires
another review. A resume or room view needs no confirmation. Starting the
company creates local work only. It never signs in to a provider. After
connecting employees, use **Studio** to review moving untouched starter
tasks and their unused starter rule to those same employees. Changed
assignments require a new plan. Nothing is sent during this step.

### Run several teams under one director

In a fresh practice folder, ask “Plan Wedding Hub with product, marketing,
sales, social and video teams. Show me what can start today and what has
to wait.” The coordinator can propose this setup in the local development build.

```json
{"work":{"action":"company","idea":"Wedding Hub","teams":["product","marketing","sales","social","video"]}}
```

For a fictional travel agency choose `["sales","website","social"]`. For a
single job, keep the ordinary start. Select teams with an idea, separately
from document intake. Each team gets a lead and draft assignments. The product
brief and campaign brief can start together. The launch post waits for
acceptance of both. If the team has no product or offer source, the writer
prepares a template without claims and requests dated sources. Approval of a
dependency does not share its text. Review any handoff separately.

The coordinator acts as director. Software work here produces briefs and
test plans. Code changes belong in a separately authorized software project.
Returning to an existing workspace preserves the original roster.

### Read the Company dashboard

Open `alveo office .` in the same folder and select **Company**, or ask
“Show the last 30 days of sales through social channels and today's blockers.”
A chat client can request the same figures with the following input.

```json
{"work":{"action":"company-view","room":"business","period":"30","project":"sales","channel":"social"}}
```

Omit project and channel to see all teams and sources. Choose 7, 30 or 90
days including today in UTC, or `all`. Team workload reflects current local
assignments, replies, accepted drafts, returns and facts due for review.
Ask “What should each team do today?” or open **Company**. The director
shows up to three independent assignments. Open one to inspect it without
starting it. Each count is the number of additional tasks whose remaining
prerequisites would be met if the listed drafts were accepted in order.
A shared dependency counts once. The plan uses local availability. Starting
a task still checks current permissions and availability across workspaces.

The team filter limits recommendations and their impact. Company-wide
decisions and uncertain deliveries pause recommendations. Review outdated
facts in the Library. The brief flags a role after two verified returns so
you can review the instructions. It never changes a skill or ranks staff.
Software registrations keep their existing status view.

Use **Record activity** with fictional data, check the exact preview, then
confirm. Use **Report history** → **Void** and enter a replacement to correct
an error. Each action needs confirmation. The original remains in history.

Open **How we counted** or ask “Why do my sales and conversions differ?”
The summary counts reports in the selected team, channel and period across
all currencies. **Review excluded reports** opens the matching rows in
history. Repeated stages count once. When you void the first sale, the next
active sale for that lead counts. A sale linked to a lead acquired before
the selected period stays in history, outside the conversion calculation.
Observed dates show when activity was reported. They cannot establish
complete coverage. The last change can be a correction to an older event.

- Cash received less payments and refunds gives net cash flow. Report revenue
  and costs separately to see their difference. An absent input leaves that
  result blank. These are owner reports, not verified accounting statements.
  EUR, GBP, RUB and USD stay separate.
- Record only additional posts, views and clicks. An accepted draft does
  not count as a publication. Expand the chart to read daily amounts.
- Add a lead and use the same team, channel and anonymous lead reference
  for qualification or sale. A sale can skip qualification. Three conversions
  from seven leads acquired in the selected period give 42.9%. An additional
  sale for the same lead does not increase that rate. Voiding the original
  lead excludes its linked stages.

The dashboard uses local reports. No bank, CRM, social account, publishing
or customer access is involved. Keep personal and account data out of examples.

### Try an application export

The revised local Core 1.0 candidate includes **Import JSON**. Use a disposable
company and synthetic data for this exercise. Close earlier CLI and Office
sessions first. Keep a verified pre-import backup of the private journal
and its matching application version. Older clients cannot detect overlapping
manual entries. To roll back, keep the newer journal separately and restore
the original pair. Never let old and new clients write to the same journal.

1. In **Office → Company → Import JSON**, select **Sales** and **Website**.
   Copy the dataset ID. It belongs to this workspace, team and channel.
2. From the disposable project folder, run the
   [example producer](../specs/037-business-portfolio/contracts/example_export.py)
   with the selected ID. Choose an unused filename.

   ```sh
   python /path/to/example_export.py --dataset data-REPLACE_ME --channel website > bookings.json
   ```

3. Enter `bookings.json` and choose **Review import**. Check the source,
   UTC dates, changes and projected totals. Cancel to leave the journal intact.
   Once you confirm, filter by Sales, Website and the last 30 days. Two
   of three leads converted (66.7%). A €100 receipt less a €20 refund
   gives €80 net cash. A repeated event counts once.
4. To test a correction, copy the same snapshot to `correction.json`. Change
   the refund's `minor` from `2000` to `3000` and advance `as_of` to the current
   UTC second. Keep all identifiers and the coverage window. Choose **Review
   correction** and confirm the revised EUR 70 net cash. The two bookings
   and three leads are unchanged.
5. Open **App sources** to see each measure's coverage and prior corrections.
   **Stop imports** retains the figures and marks them stale.
   **Withdraw figures** needs a separate confirmation and excludes this
   source from the calculations. Its history stays available.

In chat, ask “Preview the Sales website export in bookings.json.” The
coordinator uses the same local transaction. Use
`{"work":{"action":"company-view","room":"business","project":"sales","channel":"website","period":"30"}}`
to inspect `reports.dataset`, `reports.metrics` and `reports.sources`.

The [export contract](../specs/037-business-portfolio/contracts/application-export.md)
defines a cumulative JSON file with up to 1,000 events and 1 MiB. No account
connection is needed. A source may supply leads, cash transfers or both.
Coverage ends at the stated UTC cutoff. A complete empty measure can be
zero. Missing coverage cannot establish a conversion rate. Manual entries
and other sources cannot claim the same measure, period and scope.
Review a changed past observation as a separate correction. Deleting the
local file leaves accepted observations intact.

### Use selected material

In a disposable business project, ask “Use the Brief line in notes/brief.md
to propose a company.” For example, put `Brief: Start a travel agency`
on its own line. The chat request replaces `idea` with `document` and `field`.
The coordinator previews the selected statement, team and file revision.
A different file or changed content requires a fresh approval. Reopening an
existing team preserves it without reading the brief again.

In **Library**, choose **Compare two excerpts**. Paste two short statements,
such as `Price: 890 EUR` and `Price: 950 EUR`. Enter distinct source names,
the label `Price`, a fact ID and an expiry. Select the source to keep. Review
both values before confirming. To compare two files from chat, explicitly
name both files, the label and the source to keep. See the [disposable
exercise](../specs/035-company-operations/evidence/operator.md#compare-two-sources).

Use one exact label per source, on its own line. A leading Markdown bullet
is optional. Labels ignore case. File inputs are limited to explicitly
selected relative Markdown or plain text files with at most 8,192 decoded
characters. The journal stores the chosen fact and source revisions.
File changes after approval do not update a snapshot. Import the revised
sources and confirm again to invalidate work bound to the old fact.

### Work from six Office rooms

Run `alveo office .` or ask for one room in chat. For example, “Show the
agency's missions and where we need measurements” uses this read-only input.

```json
{"work":{"action":"company-view","room":"analytics"}}
```

| Room | What you can do |
| --- | --- |
| Decisions | See blockers, stale assignments and requests that need you. |
| Library | Record a fact with its source and expiry date. Use `[fact:terms]` in a task title to flag dependencies. Preview impacted work before revising `terms`. |
| Training | Try `Price: 40 USD; Expiry: Friday`. Compare two observed outputs against an expected answer on a different case. Only supported English field labels are recognized. |
| Analytics | Review priorities, team gaps, dependencies and measurements. Prepare up to three local experiments. |
| Studio | Check workload and see who is waiting for you. |
| Meetings | Drag a worker here or use the keyboard to select two to eight people. Review a separate local assignment for each person. |

A fact expires at the start of its expiry date in UTC. Changing it blocks
follow-ups pinned to the old version. A title marker only shows impact.
Ask “Which information needs checking today?” or open **Company**.
The director lists changed or expired sources before upcoming deadlines.
Within each group, the source affecting more unfinished tasks comes first.
Filter by team and select **Review** to inspect one current Library record.
Check the source before choosing **Revise**. If an older version is still
pinned to work, review that work separately. The same task may rely on two
sources, so use the total in the brief instead of adding individual counts.
Checks run while Company is visible and whenever you ask in chat. Closed
teams and missing or unverifiable histories have no link to open.
The library can suggest accepted task references without copying replies.
It never scans your folders. Training stores field names, checks and
fingerprints privately. Examples are not installed as employee skills.
Use synthetic examples without customer details.

For example, ask the coordinator to propose this mission.

```json
{"work":{"action":"company-work","command":"mission","project":"sales","id":"quotes","role":"travel-agent","title":"Reduce quote turnaround in hours","baseline":"10","target":"4","deadline":"2099-12-31","hypothesis":"A short checklist reduces missing details"}}
```

In Analytics, report 7 hours with a source and a unique observation ID.
This shows 50% progress toward the target. Report only your active minutes
since the last observation. Incomplete time data leaves the rate of accepted
drafts per operator hour unavailable. Reports are self-reported. The deadline
includes its last UTC day. Each new experiment requires a fresh observation
and review of earlier work. After three experiments, review the strategy.

After accepting a draft, choose a dependent task and attach the selected
reply. A short animation marks the confirmed local attachment when both
people are visible. With reduced motion or pause the indicator stays still.
Delivery requires its own confirmation.

An existing software team can inspect these rooms. Its coordinator retains
control over code, delivery and the backlog. Office does not migrate it
to a company. Provider messages always need separate review.

### Decide what to do next

Open **Analytics** or ask the coordinator “What needs my attention today?”
The operating plan refreshes when you open the room. A delivery with an
unknown outcome comes first. Review outstanding issues in **Decisions**.
An incomplete work map also stops group preparation. Once clear, the plan
prioritizes regressions, then other measured gaps by deadline and mission ID.
An observation that is missing needs a measurement before work can begin.

For example, a quote takes 10 hours, down from 12, against a target of 4.
Open **History and what-if**. Moving halfway toward the target would mean
7 hours, or 62.5% of the intended improvement. Moving the same distance
away would mean 13 hours. Both comparisons are arithmetic assumptions.
Only the 10-hour observation is recorded, with its source and review status.

* **Team fit** separates existing employees, gaps and optional roles.
  Preview one supported addition. Confirmation adds local guidance only.
  No tools, chats or permission changes follow.
* **Work map** shows the direct links for a selected record and unfinished
  downstream tasks. Check the coverage warning before using these counts.
  The local map handles up to 256 records and 1,024 relationships.
* **Review local plan** lists the exact recipients, deadlines and drafts.
  Confirmation creates up to three local tasks, one per available employee.
  The whole group is rejected if the preview changes. Refresh after each
  decision. Sending, starting, reviewing and accepting remain separate.

In chat the coordinator can request the same view with
`{"work":{"action":"company-view","room":"analytics"}}`. If the selected
missions are exactly `quotes` and `returns`, in that order, preview
`{"work":{"action":"company-work","command":"company-plan","missions":"quotes,returns"}}`.
For a suggested role marked addable, preview
`{"work":{"action":"company-work","command":"company-staff","role":"travel-analyst"}}`.
Confirm each chosen preview with its own digest. This workflow needs no
background service. Registered software projects show only their roster
and aggregate status in Analytics.

## Interactive Office

Run `alveo office .` inside the project. Omitting the dot also selects the
current directory. For another folder use `alveo office /absolute/path/to/store`
or `alveo office --root /absolute/path/to/store`. Use one path at a time.
An unregistered folder offers the normal setup preview in an interactive
terminal. You can decline without writing files.

Pick an animated employee or use the keyboard-accessible roster. Switch
between isometric and classic views, change the lighting or pause motion.
Office starts in dark mode. Use the sun or moon in the header to change the interface theme for this tab, independently of room lighting.
The animation illustrates recorded status. Pausing motion does not stop work.
Rooms hold six people each. The browser
opens on this computer. The visible tab refreshes every three seconds.
Keep the launch link private. Use `--no-open` to print it in your terminal.
The foreground session ends after 60 minutes or Ctrl+C. Choose 1–480
minutes with `--minutes`. Closing the tab alone does not stop the session.

1. Choose **New task**, a project and an employee. The title is the entire
   instruction, for example “Compare 20 L on the label with 25 L on the cover.
   Which detail must we verify?” Keep customer data out of it.
2. Review and confirm the assignment, then choose **Start task**. Starting
   records local work. It spends no model quota.
3. Choose a client below. Check the recipient, version and exact text in
   **Review request**. **Send once** authorizes one draft for this task.
   A changed workspace or a preview older than two minutes requires a new review.
4. Choose **Show reply** when ready. An answer is a proposal. Review and
   acceptance remain separate. Pausing cannot recall a sent request.

| Client | What you need |
|---|---|
| OpenBot Desktop | Enable Local scripts for an isolated agent. Choose **Load agents** and check its ID. Office reads the saved receipt. If polling stops, check Desktop and restart Office to resume receipt checks. |
| Codex CLI | Launch with all three options `--codex-binary PATH --codex-home PATH --codex-boundary PATH` for the approved isolated macOS worker (0.175.0). Never supply your personal profile. |
| Codex chat | A verified employee binding and an active trusted coordinator. Ask the coordinator in Codex to process the approved Office queue. Without that host the task stays queued. |

A delivery marked uncertain must be checked in the original client. Reloading
does not send it again. The standalone HTML export remains available offline.
For software projects, Office discovers the default private team journal.
The coordinator and verified workers appear on the same floor. Project work
and review decisions are read-only. Use **New task** to create a separate
draft request for a worker. Drafts never close Spec Kit tasks or grant code
access. Private requests and replies live in `~/.alveo-office-v1.json`,
scoped to the current registration and team bindings. A changed roster
requires reopening Office. Earlier requests remain private to their original
team. Teams with a custom journal can still use
`alveo team office --store PATH --output NEW.html`.

### Plan work with your team

In a checkout with the team operations changes, choose **Plan a goal**. For
example, enter “Prepare our Bali launch” in a travel workspace. Inspect the
assigned roles, waves, checks and optional target date. The planner uses
local role templates and available assignments. A later wave waits for
every draft in the preceding wave. Check that the plan covers the roles you
need before confirming it. An unavailable specialist may be omitted.

Use **Board** to see groups of tasks. Drag an available card to Active or
drag an active one to Paused. You can also select the card with Enter and
choose **Start task** or **Pause task**. Each transition opens a preview.
The fourth column includes read-only project work. **Needs attention**
shows reviews and overdue tasks using the local calendar.

For a new Office assignment, use **Show reply** before **Accept draft**.
This records your local decision on that reply. It does not publish content,
accept a software patch, certify a deliverable or check off a Spec Kit task.
For one revision, enter feedback and choose **Prepare correction**. Check
the exact amended title, especially for long instructions where the feedback
becomes the entire new request. Confirm the local change, then review and
send separately to the original recipient. A further issue requires a human
decision. Previous answers, notes and files are never appended automatically.
### Run a goal in waves

1. **Team builder** suggests roles from a short English or Russian brief.
   Try “Edit a video and design the soundtrack”. Local keyword rules select
   one of seven teams and show matches, guidance and missing connections.
   Review the list. You can add missing local roles in a universal workspace.
   Software registrations show advice only. Adding guidance grants no tools
   and creates no provider accounts or chats.
2. **Plan a goal** creates separate local requests. Select a fresh goal
   and choose **Preview autopilot** when each worker has a distinct bound
   Codex chat. Review the exact requests, recipients and waves. Confirm once
   and ask your active Codex coordinator to process the approved Office queue.
   Messages can use model quota. Each worker needs a verified idle chat.
3. Inspect the replies in **Decision center**. Open a task, reveal its
   reply and decide whether to accept it or ask for one correction.
   Visible Office sessions advance approved waves after all preceding
   replies are accepted. Closing Office stops advancement. Previously queued
   work remains authorized. Use **Pause stage** to withhold unclaimed work.
   Pausing cannot recall a message already claimed.
4. To pass one result on, pause before accepting the last reply in a wave.
   Select the next request, choose a direct predecessor and use **Preview
   handoff**. Only one accepted single-line reply fits. The entire request
   including provenance must fit in 600 characters. A correction or a
   handoff changes the message. Use **Review and resume** to check the
   revised stage. Manual tasks require a separate send confirmation.

For a registered deliverable, **Select approved text** lets you choose one
accepted single-line Markdown or plain text component linked to a task in
the same project. Confirm the full request before attaching it and again
before sending or authorizing its stage. The selected text stays in the
private journal. A changed document, version, assignment or source blocks
delivery. No file is uploaded. You can include either one accepted reply
or one document in a request.

Unknown delivery stops the stage. Reconcile the original claim with the
coordinator before continuing. OpenBot and isolated Codex CLI requests always
require individual confirmation. Project approvals, code changes and
publications remain separate.

### Resolve decisions and respond to events

**Decision center** lists blocked work, outstanding reviews and owner
questions. Only local questions offer approval and decline. Each choice
shows its consequence before confirmation. Native project decisions stay
with the coordinator.

In a travel, marketplace or video workspace, open **Event rules** to create
a local rule. For example, assign “Compare weekend offers” to the travel
agent when an enquiry contains “weekend”. Enter a unique event ID and a
short description, then review the matching tasks. The match is a literal,
case-insensitive substring. Each confirmed event creates its matching drafts
once. Pausing a rule affects future matches. Up to 32 rules, including paused
rules, are stored per workspace. Recording an event never contacts a service.

### Inspect the team

**People** shows assigned guidance, recent local draft history and private
preferences or decisions for one person in one project. A different chat
binding gets a separate history. Notes have no effect on a model prompt.
**Role guides** shows seven suggested teams, quality checks, practice cases
and recommended tools. Consulting a guide neither installs a skill nor
authorizes a tool. Reviewed skill transfer uses the existing Evolution flow.

### Inspect requests and files

Open **Team activity** and select a project in this workspace. Changing
the project also changes the board filter. Choose **Whole team** or one
employee. Only local Office assignments appear. A returned draft and its
correction have separate entries. Choose **Show reply** to reveal one
completed response. Use the original task for acceptance or correction.
**New task** opens a blank assignment for the selected project and employee.
It still requires review before any message is sent.

**Registered files** lists components of current pending or accepted
deliveries linked to tasks in the selected project. Choose **Unlinked
workspace files** for deliveries registered without a task. This selection
does not switch the board. Select **View image** for a PNG or JPEG up to
8 MiB. Office checks the current version, assignments and content digest.
Other file types show metadata only. Selecting another scope, closing the
dialog or hiding the tab clears the preview.

This view cannot browse other directories, read client transcripts or
send attachments. Software registrations without registered deliverables
can still use the local request history. Older returned replies without
a stored review digest stay hidden.

### Daily routines

Choose **Daily routines**, select an employee, local time, start date and
IANA time zone, then review the schedule. Travel presets cover supplier
offers, planning, copy, design and a daily summary. Each is a separate rule.

By default, choose **Review due tasks** to recover work after a break.
The alternative **When due while Office is open** creates a local task
during a visible session within five minutes of the scheduled time. It
does not start an agent. The browser waits while a dialog is open.
Missed or skipped dates require an explicit catch-up preview. Review the
skipped count, especially after daylight saving changes or absences longer
than 31 days. Up to 32 routines can be stored in a workspace. Pausing keeps
the last processed date. After a binding change, review a new routine for
the replacement employee. No scheduler runs after Office closes.

## What stays local

The owner runs these operations from a trusted account. Project roots are
identified by absolute path and directory identity. The private file
`~/.alveo-workspaces-v1.json` holds all of this account's workspace records
and is limited to 16 MiB. Keep it outside shared or synced folders. Never give
agents access to that account or pass the owner view to staff. Employee IDs
refer to local assignments. Existing Codex or OpenBot bindings require their
own verification. Setup does not contact a model, install tools, publish, purchase or run
in the background. The optional draft flow below contacts a selected agent
only after separate approval.

## Chat protocol

Pass a single JSON request on stdin to `alveo start --chat`. For example,
the following preview creates no files.

```json
{"work":{"idea":"Curate a photography exhibition","domain":"custom","answers":{"audience":"Families","outcome":"An exhibition label"},"outputs":{"label":{"format":"facts","fields":["artist"]}}}}
```

Show the owner the proposed change. After approval, repeat the same input
with `--approve-plan DIGEST` using the returned digest. Recompute the preview
on any conflict. Read-only results need no confirmation. An explicit domain
can be marketplace, video, travel or custom. Optional setup fields include
organization, name, roles, size, lifecycle (finite, ongoing or recurring),
and answers (audience, outcome, sources and constraints). Enter new
professions after setup. An existing software registration keeps its own
workflow. On an unfamiliar goal choose custom explicitly to avoid the
legacy software default.

For the exhibition example, put an approved artist name in `facts.json`
and a draft with the same artist field in `label.json`. Submit the following
requests individually in order, following the preview rule for each.

```jsonl
{"work":{"action":"task","task":"first","role":"coordinator","command":"start"}}
{"work":{"action":"source","id":"catalogue","path":"facts.json"}}
{"work":{"action":"submit","id":"exhibit","task":"first","author":"coordinator","source":"catalogue","components":{"label":{"path":"label.json"}}}}
{"work":{"action":"inspect","id":"exhibit"}}
```

An independent person must review the exact version. Record the outcome
only after receiving it. Local records do not authenticate the reviewer.

```jsonl
{"work":{"action":"review","id":"exhibit","version":1,"reviewer":"reviewer","decision":"accept"}}
{"work":{"action":"task","task":"first","role":"coordinator","command":"finish","deliverable":"exhibit"}}
{"work":{"action":"status"}}
```

Use decision `return` with component and comment for a defect. Submit a
corrected version and review again. To replace a source, include its
previous revision as `previous`. Changed files invalidate the current view.
The source action records the new revision and reopens affected work.

## Work actions

Every row describes fields inside the work object.

| Action | Inputs and effect |
|---|---|
| brief | Edit answers before starting the first task. |
| project / close | Supply id, name and parent for a child. Close by id after all dependent work finishes. |
| department / lead | Add a department with id and name. Assign a lead with department and role. |
| capabilities | Use id, version and role to verify local inspection against a current result. Omit those fields to recheck suggested tools. A missing executable is unavailable. Finding one leaves access unverified. No external tool receives permission. |
| profession | Add role, department, duties, limits, criteria and optional name. No tool rights are granted. |
| reuse / detach | Supply role, source workspace ID in from and verified local employee ID in employee. Detach by role. |
| assign | Give id, project, role and title. |
| task | Specify task, role and command. Use start, pause, wait, delay, correct or finish. |
| note / handoff | Store text scoped to role and project. Request a handoff by active task ID. Review it before any separate sharing decision. |
| decision | Supply id, question and task. Resolve with the same id and task and outcome approve or decline. This records a local decision only. |
| office-view | Include additional owner workspace IDs in include. Select current workspace images with images entries containing id, version and name. The HTML result is private. |
| office | Wrap the downloaded Office request as work. Chat selection reports a recipient to verify. Reopen Office if its revision is stale. |
| evaluate / withdraw | Compare supplied Evolution plan and observations for a role or withdraw a procedure by role and sha256. Comparisons grant no activation. |

## Checks and ongoing work

The three starter examples use product capacity in litres, a video cut
and supplier price and expiry respectively. For other deliverables supply
outputs at creation. Each named item takes a format (document, table, facts,
image, video, audio or captions). Use contains for required text fragments
or fields for JSON keys that must equal corresponding source values. Media
checks include hashes, PNG and JPEG boundary markers, a PCM WAV end-frame
check and MP4 container duration. Cover capacity and title cue metadata
are supplied by the contributor. These checks do not decode entire files. Review the actual
picture, sound and playback before accepting.

Use action `operations` with an op. Schedule accepts id, role, title,
cadence daily or weekly, local start in YYYY-MM-DDTHH:MM and an IANA timezone.
Call tick, pause or resume with that id. Tick checks due work on demand.
Event takes id, role and kind (product-update, new-cut or enquiry). Delegate
takes department, lead and task. Observe takes id, subject, kind and a
timestamp with offset in at. Metrics pairs listed/accepted, submitted/approved
or enquiry/booked by subject. Service operations require a separate owner decision for the selected version.

## Local service exchange

Use the exchange adapter when another process can read a manifest and
produce a JSON receipt. It supports listing-submit for a store, upload for
a studio and channel-send for an agency. The originating project owner
controls both steps. No credentials, file paths or file contents are exported.
There is no automatic delivery. Do not send the workspace response to a
service. Only the envelope inside result is meant for the other process.

For example, after accepting version 1 of a listing, send the following
work object through the chat protocol. Choose a future expiry and replace
the IDs with the reviewed task details. Obtain approval for each change.

```text
{"work":{"action":"operations","op":"grant","adapter":"exchange","id":"shop-a","effect":"listing-submit","deliverable":"listing","version":1,"recipient":"local-catalogue","expires":"2030-01-01T00:00:00Z"}}
```

Repeat with op handoff, omitting expires. Only the successful commit returns
result.envelope with schema alveo.exchange.v1, reference, action, recipient,
expiry and the approved component names, byte counts and SHA-256 values.
The consumer must respect expiry, check its identity and the file hashes
and deduplicate by reference. File access is provisioned separately.

The outcome stays uncertain until reconciled, including after an interruption.
Never resend on a timeout. Have the receiving process supply a local JSON
file with exactly reference, bytes and outcome. The outcome must be confirmed
or failed. Confirmation requires the full byte count. Check the receipt
independently before approving its import. The receipt is owner-attested,
without a provider signature. A partial transfer with unknown status must
stay unresolved.

```text
{"work":{"action":"operations","op":"reconcile","adapter":"exchange","id":"shop-a","path":"receipt.json"}}
```

The fixture and receipt adapters are exclusively for synthetic exercises.

## Office and chat

Ask for a dashboard in chat or use work action dashboard. Office shows
the same active workspace totals. Additional offices are read-only snapshots
of their last recorded state. Refresh by exporting a new HTML file. A button
downloads one request for coordinator review. It does not change a task.
Only accept office requests with workspace, revision, task, employee, role
and a command of pause, correct, draft or chat. Never execute arbitrary downloads.

For a Codex chat, the coordinator uses bind-chat with role, employee and a
thread selected from the current host listing (id, cwd, title). Confirm the
identity in the preview and refresh Office after saving. For each chat
request, pass the downloaded button object as request in office-target
with a fresh threads array from the trusted client. Only use id, cwd and
title. Never copy a thread ID from a downloaded request. The coordinator
opens the matched target on the owner's instruction. ALVEO cannot verify
the authenticity of a listing pasted by an untrusted caller.
No messaging permission follows from a navigation request.

## Reviewed improvements

The built-in procedures carry origin, version and content hash. Assignments
do not inherit external permissions. Reviewed Evolution transfer uses separate
registered projects and signed adoption. The registered resolver checks the role and withdrawal state on every lookup. A local comparison in a plain folder
does not transfer, install or activate an improvement.

## Request a draft from an existing OpenBot agent

1. Open a [supported Desktop release](client-delivery.md#openbot-desktop).
   Verify that the recipient is isolated and Local scripts is enabled.
2. Start a task. Check the title and any selected reference. Leave
   secrets and client details out. Export a fresh Office snapshot.
3. Choose **Request OpenBot draft** on the active task. Give the downloaded
   request to the trusted coordinator and name the existing recipient.
4. The coordinator selects the exact ID and previews work action
   `office-openbot` with that ID in `agent` and the downloaded object in
   `request`. Check the full text, agent, app version and potential model
   usage. Only an explicit approval of that exact digest permits one send.
5. Check work action `office-reply` with the original task ID. A lost
   receipt requires inspection in Desktop. Never retry the send. Handle
   pending questions in Desktop. A terminal result can be reopened locally.
6. Ask the coordinator for an updated snapshot. To include a particular
   answer, use work action `office-view` with `drafts` set to an array of
   selected task IDs. Keep this file private. The response is untrusted
   draft text and cannot approve, publish or finish work.

The button downloads a request. Opening a page never starts an agent.
Only one draft per task is supported. A different task or application
version requires a new review. This workflow does not create an agent,
change its permissions, attach files or mirror a conversation.
