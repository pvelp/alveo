# Owner-approved Office draft

032/T033 · FR-032-033 · SC-032-033 · [ADR-091](../../../docs/project/adr.md#adr-091--one-reviewed-openbot-request-from-a-universal-office)

## Live observation

macOS arm64, 2026-12-26. Used the development CLI in a disposable HOME
and plain folder, separate from the owner's projects. Native Local scripts
authentication stayed in the system account. No messages from real projects,
provider credentials, private journal or reply files belong in this record.

1. Verified the signed 0.95.0 installation and the tagged client. Started
   Desktop and confirmed the selected existing agent using Local scripts.
2. Created the marketplace workspace from a Russian sentence, approved a
   product analyst task, started it and resumed the same assignment.
3. In offline Chromium, clicked Request OpenBot draft. The downloaded request
   contained only assignment metadata. The 0.95.0 preview stopped when the
   installed app updated. No POST occurred on that version.
4. Reverified 0.96.5, including its running executable and upstream digest.
   The owner transferred the one-message approval to that exact version.
   Verified recipient ID, name, task and the exact approved Russian text.
   The task asked for a comparison of a fictional backpack listing and cover.
5. The single approved CLI commit recorded a claim before one send and
   returned a queued receipt. A status read returned completed. The answer
   identified the 20 versus 25 litre mismatch and advised checking the
   manufacturer's specification before correction. No automatic acceptance.
6. Reopened the project. One delivery remained. Re-reading the terminal
   result left state unchanged. A fresh ordinary HTML export contained no
   answer. The owner-selected export displayed the correct answer, no agent
   ID, delivery ID or session pin, and no second draft button. Chromium
   checked both pages offline. The assignment remained active.

The live scope covers one marketplace advisory draft. It does not qualify
automatic publication, media production or agent access to the project.
The browser hands off a JSON request to the coordinator. It does not run a
listener or contact the model itself. No client configuration was changed.

## Reproduction without live calls

Use the repository development environment with Python 3.13.8, cached
dependencies and local Chromium. Set NODE_PATH to the directory containing
Playwright 1.58.2. The listener tests require loopback access.

```sh
export ALVEO_TEST_OFFICE_BROWSER=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1
python -m pytest -q tests/contract/runtimes/test_desktop.py tests/integration/test_{office_desktop,desktop_opinion,openbot_batch,brief_authoring,plugin_setup,install_skill}.py tests/orchestration/test_portable_team.py tests/test_universal*.py tests/test_{office,service}_exchange.py tests/contract/test_public_surfaces.py
```

The marketplace, video and travel fixtures each exercise recipient changes,
one-shot claims, lost receipts, repeat refusal, polling, default withholding,
selected display and preservation of task state. Separate tests check all
supported Desktop versions, including session invalidation on a same-digest
upgrade. Independent review identified a disclosure default and a missing
coordinator instruction. Both were corrected and reviewed again.

Result on this revision: 254 passed in 89.69 seconds, no skips. Ruff and
formatting checks passed for eight Python files. Mypy passed for the five
affected product modules. See [verified inputs](desktop.sha256).
