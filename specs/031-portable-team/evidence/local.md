# Portable team verification

[Tasks](../tasks.md) · [Decision](../../../docs/project/adr.md#adr-089--one-local-project-and-reusable-employee-identities)

Local qualification on 2026-12-22 UTC, macOS ARM64, Python 3.13.8,
SQLite 3.54.1, uv 0.11.7, pytest 9.2.0 and Docker 28.5.1. Base
`2119a1572f2039986eeb3ea285e66a4ebddae9db`. The tested source, integration
and test index (`git ls-files -s -- src/alveo tests integrations | shasum -a 256`)
was `dc3e8c3d37e0489eea7e10e7b970f500adcd4e5d5c8e5500479af193aeecbd07`.

## Automated evidence

565 passed, zero skipped in 159.78 seconds. Run from a development checkout
with the locked test environment active, cached packages and pinned images.
Use Bash or Zsh for brace expansion.

```sh
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH="$PWD/src" UV_PYTHON="$(command -v python)" ALVEO_TEST_CHAT_DOCKER=1
python -B -m pytest -q -p no:cacheprovider --tb=short \
  tests/orchestration/test_{portable_team,batch_journal,chat_events,chat_routing}.py \
  tests/orchestration/test_batch_selection.py \
  tests/integration/test_{same_chat,chat_entry,chat_planning,chat_resolution,chat_delivery,chat_delegation,chat_atomic_pair,chat_conflicts,openbot_batch,desktop_opinion,local_client,install_skill,team_chat,chat_team,roster_start,start,start_idea,start_recovery,chat_session}.py \
  tests/contract/test_{public_surfaces,schema,assignment_defaults}.py \
  tests/contract/runtimes/test_desktop.py \
  tests/acceptance/test_{documentation,plugin_entry_installed,start_installed,start_interactive_installed}.py
```

[25 bridge cases](../../../tests/orchestration/test_portable_team.py)
include a full CLI exchange over a local fixture listener. The original
project bytes matched after the exchange. A separate run from the working
directory passed all 29 bridge, public surface and local client tests.
These overlap the larger selection. Ruff 0.17.7 passed lint and format.
Mypy 2.4.1 checked 314 files. Spec Kit prerequisites passed.

| Task | Result |
| --- | --- |
| T001 | Offline inspection preserved files. Copied registrations did not inherit views. The same display name did not merge employees. |
| T002 | Reopening an approved team produced zero new creation calls. Tested duplicate roles, a partially created pair, recovery to a selected idle thread, competing native roster and invalid thread claims. |
| T003 | Two concurrent approvals caused one fixture POST. Preflight failure left no send claim. Uncertain delivery stayed blocked. A rolled-back database, reused batch receipt, stale identity and changed text failed closed. Screened private paths stayed out of chat and reply storage. |
| T004 | [Installed CLI tests](../../../tests/acceptance/test_plugin_entry_installed.py) verified the guide and status for new and existing folders. Offline resume recognized bound and interrupted teams. The contract snapshot adds only the bridge command. |

## Independent review and limits

Read-only review identified rollback, receipt reuse, premature send claims,
partial setup, native thread conflicts and policy enforcement. Added failing
tests before fixes. Follow-up review found cross-workflow receipt mismatch
and overlapping roster reservations. Both were reproduced, fixed and
rechecked. Final review reported no local blockers.

T005 remains open. Host observations and the Desktop HTTP peer were
fixtures. No real employee, project conversation, live credential,
provider send or user installation participated. The host must verify
thread metadata and the greeting. Local status cannot establish presence,
account ownership or tool isolation. Checkpoints detect a partial restore,
not replacement of both the journal and its private checkpoints. A missing
receipt blocks another send. There is no automatic failover.
