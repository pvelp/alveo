# Foreground coordinator

2026-12-18 · T048 · FR-005-036 and SC-005-036 · ADR-052 and ADR-054

## Local boundary

Start `alveo team coordinate --root ROOT --store STORE` explicitly. Omit
`--store` for the default journal. Supply one private JSON object on
stdin with the original coordinator, approved group and current cursor
from `team chat --status`. No host observations, permissions or commands
are accepted through this input.

The process checks the journal every two seconds while confirmed turns
are running. It reports changes as one JSON object per line. Only matching
receipts may move the cursor during a wait. The original host records
turns separately. A changed source, revoked group, unrelated event or
unconfirmed operation stops the process. Local tests and integration reuse
the approved group with an empty thread list. A refresh decision returns
control to the original host. A patch requires independent acceptance.

Ctrl-C stops this process with exit 130. For durable revocation, use the
original coordinator's `team chat` command with action `revoke` and the
fresh coordinator, group and cursor. Revocation does not undo a previous
effect. Reconcile outstanding operations before resuming. No startup hook,
listener, host connection or background service is installed.

## Checks

On macOS ARM64 with Python 3.13.8, uv 0.11.7, pytest 9.2.0 and Spec Kit
1.5.0, use an existing offline uv cache.

```sh
UV_OFFLINE=1 .venv/bin/python -m pytest -q --tb=short \
  tests/integration/test_{foreground_coordinator,group_advance,balanced,milestone_delivery}.py
```

The first test failed on the missing CLI command. A further regression
test showed that edits to a later milestone scope did not interrupt a
wait on the first wave. Rechecking the entire itinerary fixed the wait.
An intermediate run crossed a parallel update to the reminder protocol
and failed to import the new event. The integrated rerun used both changes.

The installed wheel ran as a separate foreground process. The test sent
SIGINT to that process while it was waiting, checked the unchanged journal,
restarted it and revoked the group from another process. A subsequent
start reported blocked. Disposable projects and synthetic chat receipts
covered stale positions, unconfirmed sends, unrelated journal changes,
interrupted checks, approval boundaries, minimized output and restart.
Local test outcomes used the synthetic runner. No real chat or project,
network operation or installed service was involved.

58 passed in 32.43 seconds. Ruff 0.17.7 passed lint and formatting for
the added modules and tests. Mypy 2.4.1 checked the two new modules.

The [final integrated run](milestone-delivery.md) includes the renamed delivery test module and final command registration.

## Tested bytes

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
The packaged CLI and coordinator modules matched these SHA-256 values
at the time of the isolated installation.

```text
18e541fca59c0ff45fca63d0bf589a5156fbc584574cdb0ab00d2951ebbcdc6f  alveo_cli-0.1.0a1-py3-none-any.whl
32ad5f1e743d0d85a7568cabe1eddd9454c143b745e610524e29c95b5bceb3c0  src/alveo/orchestration/foreground.py
61b0d2767925f5c5d796c4acc6beb19fc8064780d7d672b6ede1dfb834ec8c58  src/alveo/cli/foreground.py
512db9edf741d24c036af0c47ace5abab41fa3bb84107fbf6a3989e6bc9c4cfc  src/alveo/cli/__init__.py
619ba6bd650b7444ad81bdf672059b45fb1125ae1205f7fa8d524a4fa613af77  tests/integration/test_foreground_coordinator.py
2ce8ccf111c1cd1bf3154e339f40ef8316d4d07f53baa84bf4340ad8eff273e7  specs/005-orchestration/spec.md
```
