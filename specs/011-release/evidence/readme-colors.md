# T006 · README diagrams

## Office 2.0 gallery and alpha.4 quick start

The [English](../../../README.md) and [Russian](../../../README.ru.md)
quick starts use the [verified Core wheel](core-alpha-4.md). Both examples
ran in separate empty folders with a temporary home using the installed
`0.1.0a4`. The chat guide loaded, both terminal previews suggested three
roles without writing a file and the demo produced a local HTML page.

Gallery images come from the working tree on `c701f80`. With Playwright
1.58.2 and Chromium 145.0.7632.6 offline, use reduced motion and a fresh
`alveo team office --demo --output studio.html` from the development CLI.

- Capture the floor and coordinator at 1360 CSS pixels. Select Frontend
  and Inspect desk. Toggle Night off for the daylight desk. At 390 CSS
  pixels restore Night for the narrow view.
- At 1290 CSS pixels, open Tasks and select the Backend checkpoint.
  Capture the board, activity and selected worker.
- For Timeline, use the temporary `ready` fixture from
  `tests/integration/test_chat_accept.py` with its synthetic runner.
  Render the first office snapshot, select Timeline at 1080 CSS pixels
  and capture the filters and transition list. Review approval is visible.
  No live project, provider or owner application was involved.

Independent review checked the five captions, role and task identifiers,
availability in the wheel and the return to Office before Inspect desk.
Local Markdown previews with table support loaded all nine embedded images
per page in light and dark modes at 390 and 976 CSS pixels. Opening all five
details sections did not widen the page beyond the viewport. All 75 local
link and image references per README resolved, including local anchors.
Hosted GitHub rendering and a fresh download of alpha.4 were outside this run.

The regression for source distribution contents initially failed for
`office-desk.png` and `office-mobile.png`. Both files now have explicit
source includes. The test compares each linked or embedded README visual
with the archive member byte for byte. The combined run passed all 48 cases in 110.34 seconds on macOS ARM64 with Python 3.13.8.

```bash
export PATH="$PWD/.venv/bin:$PATH" UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
# Set NODE_PATH to the cached Playwright installation.
ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -q -p no:cacheprovider --tb=short tests/acceptance/test_documentation.py tests/acceptance/test_office_browser.py tests/unit/test_office.py tests/integration/test_team_office.py tests/integration/test_office_dashboard.py tests/acceptance/test_release_artifacts.py tests/integration/test_uv_install.py
```

SHA-256 prefixes of the reviewed working files follow.

```text
542e6bb7ec7de210  README.md
0521fe8c5adc2be1  README.ru.md
325c438edb501331  docs/assets/readme/office.png
21e9acf9faa665a5  docs/assets/readme/tasks.png
04d7846f2be7a4ce  docs/assets/readme/timeline.png
b2f962bc26f1e6c0  docs/assets/office-desk.png
ad7a8967d6e71547  docs/assets/office-mobile.png
facd2e4b515e8b92  src/alveo/ui/office.py
3a6d01b46b0d212f  src/alveo/ui/office.html
1b69e24f66c1d811  src/alveo/ui/office.js
a985c7a2aa2bdfb5  src/alveo/ui/dashboard.js
e35fda067c38a585  tests/acceptance/test_documentation.py
7db93076b8d0cf2f  pyproject.toml
```

## Earlier bilingual quick start

On 2026-12-13 the README refresh replaced the Mermaid diagrams below with
a shared SVG cover and localized workflow and team diagrams. Local Chromium
145.0.7632.6 previews used GitHub-style CSS in light and dark modes at 976
and 390 CSS pixels in both languages. All three images loaded per page and
the page width stayed within the viewport. The collapsible 80-column CLI
help sample scrolls within its code block on narrow screens. The hosted
GitHub renderer was not tested.

Relative links and anchors resolved, both languages used the same shell
examples and the sdist contained both README files and all five SVGs.
The documentation, release artifact and uv install suites passed 23 tests.
In a disposable Git repository, the installed wheel previewed the ten-role
team without writing a registration, applied the confirmed plan and
produced a local AI-DLC plan from the Russian percentage example.

## Previous Mermaid design

On 2026-12-13 both nine-node system diagrams and both six-node team diagrams
rendered successfully in Mermaid's default and dark themes. Verified matching
node fills, strokes and label colors across the English and Russian versions.
Minimum node text contrast was 7.26 to 1. Minimum border contrast was 3.52 to 1
against white and GitHub dark background #0D1117. Graph labels and edges were
preserved. The hosted GitHub renderer was not exercised.

The local check extracted four Mermaid fences and used mermaid.initialize and
mermaid.render under Node 24.10.0, Playwright 1.58.2 and Chromium 145.0.7632.6.
The local Mermaid bundle SHA-256 was
`71dc54e481779b526de5e615c2eb00c99fa5acb75da9c5524d02e333d2fda89a`.

## T006 · Office and coordinator views

On 2026-12-15 the local development wheel exported a fictional six-person
team with `alveo team office --demo --output studio.html`. Offline Chromium
at 1280 pixels selected Frontend, captured Office and Tasks, and rendered
both translations of the Balanced and same-chat diagrams. Both READMEs
identify the simulation. The exports contain no real journal data.
The source archive includes both PNGs and the SVGs.

The documentation, web tools, release artifacts and Core distribution
tests passed 38 cases together on macOS ARM64 with Python 3.13.8.
The documentation tests check both languages for image references and
validate the PNG signatures and SVG titles. Kingfisher scanned the
rebuilt distribution without credential validation.
