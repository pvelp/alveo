# T012 — Night studio and task navigation

2026-12-15. FR-008-012, ADR-043. [User guide](../../../docs/office.md).

The new Chromium test first timed out waiting for the lighting control.
The cat test separately failed before the interaction was added. With
the local Node Playwright and Chromium installation, this selection
passed eight tests on macOS ARM64, Python 3.13.8.

```sh
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q \
  tests/acceptance/test_office_browser.py tests/unit/test_office.py \
  tests/integration/test_team_office.py tests/acceptance/test_workspace_installed.py
```

At 390 and 1400 CSS pixels the browser preserved the paused canvas after
switching back from sunset, verified the reversible cat interaction,
counted five cards for the five recorded items and reached the frontend
worker by keyboard from a task. Motion, hidden labels, room navigation,
focus after a journal update and rejection of an unrelated feed were
checked offline. File selection was controlled by the test. The office
still uses the minimized local projection and has no write or send action.
The installed CLI exported the standalone page from a clean wheel.
The simulated team and historical snapshot were also inspected separately.

Tested resource and interaction digests follow.

```text
beae1159f4a50478f2808650f599617c61ad9da7c8a837d332b1553c6fcd0eb8  src/alveo/ui/office.html
f252387f3512900a66ec310fb1285634513b11eeca84dcd2dfd47c93f07085b1  src/alveo/ui/office.js
60d730a32b2f7a5b340baeda9f766683ffe8807cabf30fda4e916760421ba667  src/alveo/ui/office.py
3516778f81e2822a03ef441d2d54198c55a5436e5093e107be9ae67decfdcb68  tests/acceptance/office.cjs
```
