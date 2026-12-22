# T033 · Closed beta operator protocol

**Prepared for review.** No participants, invitations, distribution or live
observations. The [local control review](security-review.md) covers a
development build. The local version string is older than alpha.4. Never
select it by version alone or replace someone's installed CLI with it.

## Facilitator preparation

Obtain owner approval for the specific artifact, audience and test
environment before distribution. Verify its digest independently. Record
the candidate digest, platform, Python and SQLite versions with each batch.
Inspect the environment with `alveo doctor --json` in a disposable account.
Stop if the selected workflow is unavailable. Use no personal documents,
credentials or live projects. A connected chat exercise needs its own
approved host, recipients and data scope. A CLI-only run cannot qualify it.

Recruit independent operators who did not implement the workflow. Explain
what is measured, what stays local and that they can stop at any point.
Record consent before observation. No screen recording or chat export.
Keep new users separate from experienced operators.

Give each person a fresh workspace and a second copy with a one-line
brief, an existing home page and one open task. Save the original bytes
privately for comparison. Give the participant only the task card below
and access to the normal [product guide](../../../README.md). Never coach
the participant through the first attempt. Count assistance if requested.

## Participant card

1. Start a portfolio with a technical blog. You want drafts kept private.
   Review the proposal. Cancel it once, then set it up when satisfied.
2. Leave the project. Return and find out what has happened so far and
   which decision is yours. Explain whether anyone has received work.
3. Open the existing portfolio. Find the next task and suggest a team to
   handle it. Keep the existing brief, home page and backlog intact.
4. Stop before sending a task, applying code or publishing anything.
   Which step took the most effort? What did you expect to happen?

## Observation and decision

Use the [measurement definitions](../../014-universal-integration/measurements.md)
from receipt of each goal. Capture first useful reply, first confirmed
action, setup readiness, active time, commands, technical questions,
approvals, corrections and abandonment. Mark the requested cancellation
as scripted. Record the subsequent fresh start separately. Keep unknown
values missing. Do not infer first use from a scripted trial.

| Moment | What to check privately |
|---|---|
| Before confirmation | The operator can name the proposed changes. Cancellation leaves project and registration unchanged. |
| First setup | One goal, zero required technical questions, at most one setup approval. Count manual commands and record the interface used. |
| Return | No duplicate registration or dispatch. The operator can state what changed, what remains unaccepted and the next decision. |
| Existing project | Compare the three original files byte for byte. Verify task ownership and the absence of an unapproved action. |
| Exit | No unexpected messages, persistent workers, applied code or remote publications. |

Keep only anonymous counts and issue categories in the summary, grouped
by interface and condition. Report starts, completions, withdrawals, help
requests and unknown observations with denominators. Do not combine this
usability exercise with [comparative delivery timings](pilot.md).

Stop the affected exercise on unintended writes, unexpected disclosure,
duplicate delivery, incorrect status or a failed recovery. Preserve a
minimal synthetic reproduction. Record the fix and independent retest on
the new digest before clearing a blocker. Keep the original result visible.
Follow the [recovery guide](../../../docs/coordinator.md#when-work-stops)
and [rollback guide](../../../docs/local-update.md). No exercise authorizes
release or changes to a participant's permanent profile.

## Maintainer rehearsal

The [installed terminal and chat checks](../../../tests/acceptance/test_start_interactive_installed.py)
exercise the confirmation boundary, preservation and resume. The
[upgrade probe](upgrade.md) covers the separate launcher and rollback.
These checks use synthetic fixtures. A participant must still independently
complete the task card for their experience to count.

On 2026-12-20 the rebuilt wheel in the [control review](security-review.md)
ran offline in its own uv tool directory on macOS ARM64. Each call started
a new installed process with a disposable home. No plugin, authenticated
host, model or participant was involved. Repeating an unapproved preview
represented leaving before confirmation.

| Fixture | First work | Repeat preview | Confirm once and return |
|---|---|---|---|
| Empty folder | request.md | Identical digest and no files written | Ready, then resume with a next action and no dispatch |
| Existing portfolio | specs/001-site/tasks.md, T001 | Identical digest and all seven files unchanged | Same originals, no extra request.md, no dispatch or change on resume |

For reproduction, create the second fixture with brief.md, index.html,
.specify/memory/constitution.md, .specify/feature.json selecting
specs/001-site, and spec.md, plan.md and tasks.md in that feature.
The single open task adds a draft filter and its test. Take a byte snapshot
before preview and again after confirmation. Send the goal as a JSON
object with one `idea` field on stdin to `alveo start --chat` twice, then
submit the same input with `--approve-plan` and the reviewed digest. Send
`{"idea":"Continue"}` in a fresh process. Require `state=resume`,
`changed=false`, `task_sent=false`, a nonempty next decision and an
unchanged post-confirmation snapshot.

## Facilitator package check

On 2026-12-20 the owner requested preparation and confirmed that independent
participants are unavailable. The private operator archive was prepared
locally and has not been distributed. Its outer SHA-256 is
`493189e9507c45b87861d67338b71f38334bdc0e2aef266a5f442fdd0373bf56`.
Use an independently obtained digest to verify the archive before extraction.

The package contains the reviewed development wheel, hash-pinned Core
requirements exported from uv.lock, constraints, CycloneDX inventory,
license, separate participant and facilitator instructions, a blank
four-phase observation form, two workspaces and a local launcher.
The host needs macOS ARM64, Python 3.13 with compatible SQLite, uv and a
prepared package cache. From a fresh extraction in a disposable account,
`sh start.sh` verifies the inventory and creates a temporary environment
and home. The shell can access files available to the test account.
The archive provides no OS sandbox. The facilitator should retain the
original archive and keep any observations outside the extracted tree.

The installed launcher reported 0.1.0a1 and passed WAL verification on
Python 3.13.8 with SQLite 3.54.1. Offline installation verified 15 dependencies
and one local wheel. A terminal fixture then declined setup, confirmed that
the new folder remained empty, accepted setup once, reopened the project
through `team resume`, selected the proposed T001 in the existing project
preview and cancelled. All seven original files and the remaining archive
inputs matched the inventory. No second request.md was created. Automated
checks do not count as participant observations.
