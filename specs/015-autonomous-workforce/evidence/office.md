# T014 · Office 2.0

Local working tree on `c701f80`. The first run failed at the missing
`#inspect` control. The offline Chromium test exercises the rendered HTML
through keyboard and touch at 1400 and 390 CSS pixels.

- Select an employee in either floor layout and choose **Inspect desk**.
  Left and right arrows cycle through employees across floors. Escape
  returns keyboard focus to the selected employee. A regression test
  caught Escape dismissing the open chat draft as well. The desk now
  handles that key locally and the draft survives. The task board
  closes desk inspection.
- The monitor and accessible assignment list use the selected role's work
  entries. They preserve multiple assignments and private task labels.
  A matching short task ID from another role stays separate.
- The browser test changes a local feed from Checking to Blocked, checks
  that a stale file drops the Live label, checks the warning for an
  imported snapshot and verifies an empty roster clears the previous
  assignments and disables inspection.
- Reduced motion freezes the illustration. Playing it changes pixels while
  the recorded work remains identical. The employee's typing gesture is
  reserved for a simulation or a fresh feed with running or checking work.
  No animation produces a journal event or grants access.

Verification uses temporary synthetic inputs, local Chromium and an existing
Playwright installation. The file picker supplies test files. The browser
remains offline and the suite checks that the page requests no resources.
Real accounts, direct host actions and other browser engines are outside
this check.

```sh
ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -q -p no:cacheprovider tests/acceptance/test_office_browser.py
python -m pytest -q -p no:cacheprovider tests/unit/test_office.py tests/integration/test_office_{assignments,chat_selection}.py -k 'not installed'
node --check tests/acceptance/office.cjs
ruff check src/alveo/ui/office.py tests/acceptance/test_office_browser.py
mypy src/alveo/ui/office.py tests/acceptance/test_office_browser.py
```

Result on Node 24.10.0 and Playwright 1.58.2. The browser test passed
in 43.96 seconds. The focused Python suite passed 42 tests. The two
installed-wheel cases require the uv cache and are excluded from this
local count. Both the rendered script and the browser runner passed Node
syntax checks. Ruff, formatting and mypy passed on the two Python files.
The tested working files have SHA-256 prefixes `c72a90594136` (HTML),
`c6d4ff14cb97` (JS), `189c4b7cdb59` (browser scenarios)
and `6943ba5eb672` (pytest entry).
