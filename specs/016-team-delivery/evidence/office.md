# T005 and T006 · Office decisions and live requests

[FR-016-005 and FR-016-006](../spec.md) · [Approved private session](../../../docs/project/adr.md#optional-office-requests) · [Operator guide](../../../docs/office.md#work-through-needs-you)

## Verified paths

- SC-016-005. Disposable journal replay first exposed two failures. A silent
  turn was missing from decisions and an interrupted application suggested
  checking a chat turn. The inbox now checks existing watchdog observations,
  distinguishes patch receipts and suppresses routine Balanced steps.
  Tests verify that reading decisions leaves the journal unchanged.
- SC-016-005. The new browser case first failed on the missing inbox.
  At 1400 and 360 CSS pixels, Chromium shows the highest-risk decision
  first, opens an employee on another floor, returns keyboard focus,
  distinguishes working assignments from decisions and clears old details
  on import. A subsequent failing case caught a role-wide context warning
  being attributed to one of two blockers. Ambiguous warnings stay separate.
- SC-016-006. The foreground CLI case first failed on missing connection
  guidance. The passing case follows the session, refuses an unrelated
  file, routes a decision through the recommended assignment preview,
  checks that the paired slot remains empty, disconnects, reconnects and
  records one explicitly selected request. The CLI then requires a fresh
  preview and confirmation. The existing Office case checks stale feeds,
  imports, reduced motion and keyboard and touch navigation at 1400 and
  390 CSS pixels.

## Reproduction

Local working tree based on `c701f80` on macOS ARM64. Python 3.13.8,
pytest 9.2.0, Ruff 0.17.7, mypy 2.4.1, Node 24.10.0 and Playwright 1.58.2.
Use the preinstalled Playwright package and Chromium. The macOS sandbox
blocked Chromium startup, so the browser cases ran outside it with the
browser context offline. Picker fixtures select disposable files.
No real chat, user data, live delivery, native picker testing or browser
engine beyond Chromium is covered.

```sh
export SPECIFY_FEATURE_DIRECTORY=specs/016-team-delivery SPECIFY_FEATURE_NO_PERSIST=1 UV_OFFLINE=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/unit/test_office.py tests/integration/test_*office*.py -k 'not installed'
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -p no:cacheprovider -q 'tests/integration/test_control_room.py::test_one_request_via_cli[confirm]' tests/acceptance/test_office_browser.py --tb=short
.venv/bin/ruff check --no-cache src/alveo/ui/office.py tests/integration/test_office_inbox.py tests/acceptance/test_office_browser.py
.venv/bin/ruff format --no-cache --check src/alveo/ui/office.py tests/integration/test_office_inbox.py tests/acceptance/test_office_browser.py
.venv/bin/mypy --cache-dir=/dev/null src/alveo/ui/office.py tests/acceptance/test_office_browser.py
node --check tests/acceptance/office_controls.cjs
node --check tests/acceptance/office_inbox.cjs
```

The Python group passed 68 tests with three installed-wheel cases
deselected. The browser group passed three cases. Static checks passed.

## SHA-256 at focused verification

```text
ab37cd96e398f5caf5163ec94fa6024a56e39f88da3ad72aaa13b87b13ec79fc  specs/016-team-delivery/spec.md
67834827a2c0ded0db94f018bf3a494f3a66ce3dfa6569f1e8d04027ef5fc491  specs/016-team-delivery/plan.md
650922a1ca9570fe3f14e15c6efe2ca558c00064c90f875408a213dd4f41416e  src/alveo/ui/controls.js
4d0d240a08e62cc60eb79454a4b043d0d556c98cbf01947dbe5285c9ec15cbf5  src/alveo/ui/office.js
d3696747b52893ca9b66e90172e6d5f671abe500ade9f978d5de62a0676f0d75  src/alveo/ui/office.html
3e4ec80cf328c67b2b8ad3c7b349cf4f03654b70900a410551c62a478653221e  src/alveo/ui/office.py
4d5ff88995646eda986335dcb5d22aad801e37f757fb7cbafb912de473a217dc  tests/acceptance/office_inbox.cjs
6b0fff19710cd57efd1d0506bda750eceea766a69e44c9446a9b1ead85cac666  tests/acceptance/office_controls.cjs
bf0509d957ab97b39276e4669295b4e0f78c191fe83d274901698bfc28cab389  tests/acceptance/test_office_browser.py
68cbae86254937cd3e4cd247b57a8c654fffc0e1a91795ac996ee13a1f90be54  tests/acceptance/office.cjs
ab9def5cd20aceb9439118cef2e2a1de745231620ebf70d1ee406c9ce6167b97  tests/integration/test_office_inbox.py
d9c972245196528391c5ef242a687fb18abb963e85d3e40060e331ef6ad080b9  docs/office.md
```
