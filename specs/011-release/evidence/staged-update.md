# Dedicated uv upgrade shortcut

On 2026-12-15 on macOS ARM64 with Python 3.13.8 and uv 0.11.7,
`tests/integration/test_package_recovery.py` passed six cases in 27.05
seconds. The new checks initially failed on the missing command.
The command reuses the established package switch and its exact approval.
Two local test packages exposed different launcher versions before and
after activation. Changed target contents and incorrect approvals were
rejected. The original base remained usable for rollback.

Two additional, private uv stores installed the same current ALVEO wheel
offline with copied files and compiled bytecode. The installed launcher
inferred the original base, previewed a switch and followed the reviewed
replacement after approval. Its installed doctor succeeded. The emitted
rollback preview and its separate approval restored the original launcher.
No user's installation changed. T022 covers prepared installations only.
T021 covers automated wheel staging and T019 covers PyPI.

## Integrated daily delivery checks

The [Core report](daily-delivery-core.json) for the [same package pair](../../001-platform/evidence/offline-matrix.md#adr-050-daily-delivery-installation-on-2026-12-15)
records 3,359 passing tests in 893.42 seconds, 13 complete local journeys
and 89 explicit exclusions. Inputs matched before and after the
run. No independent live campaign or publication was selected.

## Prepared-slot regression

The 2026-12-15 [coordination follow-up](../../005-orchestration/evidence/coordinator-waves.md#mixed-prerequisites-and-delivery-holds)
reran all six recovery tests in 24.05 seconds on the same platform. The
prepared-slot switch, refusal and rollback checks passed. No additional
installation privileges or updates to an owner's CLI were exercised.
