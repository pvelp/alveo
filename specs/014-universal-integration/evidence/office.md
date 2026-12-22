# T005 · Office assignment preview

FR-014-005 / SC-014-005, 2026-12-19. With a recommended worker, one activation
opens the same task, role and snapshot pin preview as selecting a task and
worker separately. The user still copies the request to their original
coordinator for review. Tasks without a recommendation retain manual selection.

Offline synthetic checks on macOS 26.6.2 arm64, Python 3.13.8, pytest 9.2.0,
Node 24.10.0, cached Playwright 1.58.2 and Chromium build 1208. Use the local
Playwright module directory for NODE_PATH. No installation or live host.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export SPECIFY_FEATURE_DIRECTORY="$PWD/specs/014-universal-integration" SPECIFY_FEATURE_NO_PERSIST=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/unit/test_office.py tests/integration/test_office_assignments.py tests/integration/test_office_chat_selection.py -k 'not installed'
ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -p no:cacheprovider -q tests/acceptance/test_office_browser.py
```

42 unit and integration cases passed, including stale input rejection and
preview without reservation. Two installed-wheel tests were excluded.
The browser test passed in 43.79 s with keyboard at 1400 px and emulated
touch at 390 px. It checks focus, request contents, removal after a queue
change and invalidation on a changed pin. Before implementation the test
found zero preview shortcuts instead of one. A separate earlier canvas
comparison failed once and passed on rerun.

SHA-256 of reviewed inputs

```
9be9ea74b1803aac5614159fdbdf6afebbbdab2612a2aea416bdc7b3ca6f31fd  specs/014-universal-integration/spec.md
70159e9d2cf28d1965db7be7107096be7cbe5c917b07a72923503cb0a5f59a99  src/alveo/ui/office.html
2c0af97a9e63a022c37c6224196dc9c9bdd32b9aa8519a88deb3fd482c4dfbdb  src/alveo/ui/office.js
39f8e5a12c268ab00e04c6345844441808725ba313f3da0de08b6d84fb7acf14  tests/acceptance/office.cjs
```
