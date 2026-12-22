# Chat and operator verification

2026-12-20 · macOS ARM64 · [.venv and pinned tooling](../../../.specify/tooling/README.md).
All work used disposable registrations, generated employee observations
and private journals. No live model, chat or plugin installation is implied.

## Startup and acceptance

T003, T004 and T032. The development wheel was built and installed with
uv. Both an empty directory and an existing Python project went through
the chat contract with one setup approval. The packaged Skill matched the
guide. Each fixture approved a separate group, failed a real isolated
unittest run, repaired the proposal once, recorded a synthetic independent
review and passed the combined Docker check. Both checked unchanged files
before patch approval and the durable receipt after acceptance and restart.
The test harness drove the commands and supplied observations. The live
client and time-to-start claims remain separate.

The two-wave fixture confirmed one shared patch, two verified tasks and
zero applied tasks before acceptance. A changed input removes verified
credit. A failed first response stays unresolved. The README recovery
example was run against the installed package. The update tests checked
dedicated installations, stale inputs, interrupted activation, rejected
shared stores, preserved launchers and separately authorized rollback.
This does not qualify upgrades across published versions or architectures.

## Coordination

| Task | Check and boundary |
|---|---|
| T005 | A busy roster between dependent waves returns wait. Refresh does not duplicate work. Cancellation wins before reservation. |
| T006 | Startup and resume require the original group and feature. Ambiguous grants, revocation, unconfirmed turns and changed later inputs cannot resume automatically. |
| T007 | A local waiter reconciles unknown clocks and overdue turns after the five-minute observation window. No inference of failure or resend. |
| T008 | One confirmed failed standalone assignment can suggest a different bound specialist. A reviewer, an ambiguous match, cancellation or changed scope cannot substitute. Approval is specific to the new recipient. |
| T009 | A marker check is read-only. A valid reply produces no drift alert. A repeated mismatch after one authorized reminder returns to the operator in the same chat. |
| T010 | With the host explicitly unavailable, one local pass checks the two independent proposals and withholds new reservations. A pending turn requires reconciliation. Fresh observations on return remain the client's responsibility. This mode does not infer a provider outage or change providers. |
| T011 | The owner watch allows a reservation 30 seconds and a running check 180 seconds. Changed ordering or unrelated work stays quiet. A changed blocker, receipt scope or verified patch creates new attention. |
| T030 | A separate Python process exited before commit, after SQLite commit or after checkpoint acknowledgement. Eight cases covered claim and receipt replay and interrupted checks. The test stops before test execution, with a preflight fixture in Core. |

The initial review found four gaps in ambiguity, failed first submissions,
notification timing and changes to later milestone scope. Regression tests
reproduced each issue before the fix. Follow-up review confirmed the fixes.
The same journal position can retain its cursor across an outage. A cursor
alone is insufficient to confirm host availability.

## Reproduction

Run from the checkout with the offline development environment. The Docker
group additionally needs the already provisioned pinned Python image.
The focused groups overlap and their totals must not be added.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/017-core-readiness SPECIFY_FEATURE_NO_PERSIST=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
.venv/bin/pytest -q tests/integration/{test_coordinator_crash,test_milestone_delivery,test_stage_summary,test_notifications,test_chat_cycle,test_foreground_coordinator,test_same_chat,test_workforce_resume,test_group_advance,test_coordinator_decisions,test_coordinator,test_chat_entry,test_milestone_resume,test_milestone_checkpoints}.py -k 'not installed' --tb=short
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/pytest -q tests/acceptance/{test_documentation,test_start_installed}.py tests/integration/{test_coordinator_crash,test_reassignment,test_local_update,test_chat_cycle,test_milestone_resume,test_recurring_practices,test_start_recovery}.py --tb=short
```

The first set passed 168 tests with four installed cases excluded. The
second passed 69 tests including installed and Docker execution. Both
use local observations only. See [integration evidence](verification.md)
for later whole-tree checks.
