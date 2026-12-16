# Offline project views

2026-12-15 · macOS ARM64 · Python 3.13.8 · ADR-047

```sh
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q tests/acceptance/test_office_browser.py tests/unit/test_office.py
.venv/bin/python -m pytest -q tests/integration/test_team_office.py
```

Three browser and unit tests and five integration tests passed with a
locally installed Node Playwright and Chromium. Initial failures covered
a missing snapshot option, unknown health on a verified patch and a
missing task card for pending text review. A current proposal now moves
through review, stale and closed states in the task projection.

At widths 1400 and 390, Chromium exercised keyboard controls, motion
settings, distinct scenes for meetings, tests, reviews and handoffs,
floor navigation, worker history, task drafts, invalid imports, interrupted
live updates and return to the original project. Inspected a fictional
nine-member office on both floors. Confirmed the selected architect
produced a request for T025. Tests also cover private create-only exports
and excluded project paths. Role practices are suggestions. Short IDs can
repeat between features, so the animation is illustrative. The browser
neither authenticates a project nor sends a task to a host.
