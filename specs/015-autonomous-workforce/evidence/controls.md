# Local actions and notifications

## T015 · FR-015-015 and SC-015-015

[Operator and host protocol](../../../docs/office.md#send-one-request-from-a-live-office)
under the [owner-approved session boundary](../../../docs/project/adr.md#optional-office-requests).

A disposable project exercised a Guided assignment, a checked proposal
sent to the review reservation step, a pause request against one held
runner lease and a navigation target. A separate foreground CLI test
exercised the private file and stdin protocol. The preview left the
journal unchanged. Confirmation created a single matching reservation.
The browser could neither supply approval nor replay it. Tests covered
foreign sessions, replaced files, stale timestamps, changes in task or
host state, expiry, cancellation and repeated confirmation.

Independent review found that an archived chat had to be ruled out
explicitly and navigation details should be withheld until confirmation.
The added regression cases failed before the host checks changed.
Fresh observations must now include `archived: false` for every thread.
The reviewed preview contains neither a target nor a navigation tool.
The independent rerun passed all 17 then-current host and process cases.

Offline Chromium selected a worker, rejected an unrelated file and
submitted a ready task to the real foreground CLI. Playwright supplied
a file-picker adapter restricted to the disposable session files. Native
OS dialogs, live authentication, real chat delivery and navigation are
outside this test. The browser test uses no external page or server.
The coordinator remains responsible for authenticating both observations
and carrying out confirmed calls once. A reservation is not delivery.

## T017 · FR-015-017 and SC-015-017

[Opt-in notifications](../../../docs/coordinator.md#get-local-notifications)
run against coordinator decisions. A disposable two-wave milestone used
controlled test outcomes and actual application receipts. The observer
announced a patch for owner decision and counted completion only after
application. Quiet mode retained the decision and suppressed completion.
Other checks cover disabled defaults, mutually exclusive modes, repeated
observations, resolution and recurrence, and redaction.

Independent review reproduced a duplicate when an unrelated checkpoint
disappeared. The regression failed with the old position-based key. The
observer now remembers counts per feature, task list and wave count for
the lifetime of the watcher. Independent verification passed eight cases.
A stream with one completion, the same completion after removal of another
group and a second identical completion produced notice counts 1, 0, 1.

## Reproduce

Use the checkout virtual environment, offline uv cache and an existing
Playwright with Chromium on `NODE_PATH`. Without the browser flag the CLI
tests submit the same selection over a local file directly.

```bash
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{notifications,office_controls,control_room}.py
```

See the [combined verification](final-verification.md) for the installed
wheel run, environment, commands and source fingerprints.
