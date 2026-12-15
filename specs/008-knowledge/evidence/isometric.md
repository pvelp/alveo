# Isometric office and task placement

2026-12-15 · T017, T018, T019 · ADR-043, ADR-047, ADR-048, ADR-050

On macOS ARM64, Python 3.13.8, uv 0.11.7, Node 24.10.0, local
Playwright 1.58.2 and Chromium 145.0.7632.6. Both browser contexts
operated offline with reduced motion at startup. The first run failed
before launch because the OS sandbox denied Chromium startup. The
approved browser run then failed on the missing floor plan selector.
A later test exposed an overlapping hit target for the cat and one
worker. Moving the cat to the cafe fixed this at both tested widths.

Set NODE_PATH to the reviewed local Playwright modules and use a
populated offline uv cache. No development server or external service
is needed.

```sh
UV_OFFLINE=1 ALVEO_OFFICE_PLAYWRIGHT=1 .venv/bin/python -m pytest -q \
  tests/unit/test_office.py tests/integration/test_team_office.py \
  tests/integration/test_office_assignments.py tests/acceptance/test_office_browser.py
```

All 28 tests passed in 56.28 seconds. Chromium covered 1400 and
390 CSS pixels. A physical phone was not used.

- T017. Drag a ready task to an employee or avatar. For touch or keyboard
  select the task, then a worker. The preview has the same task, role and
  pin as the existing picker. Only the coordinator can validate it. No
  clipboard write, message or assignment occurs. The tests cover Escape,
  external drop data, invalid targets, stale choices, follow updates and
  demo restrictions.
- T018. Isometric and Classic preserve the selected employee. The tests
  compare paused frames, motion, skins, lighting, floor changes, handoffs,
  the meeting table, test bench, review desk and cat controls. Layout,
  lighting and animation selection leave the snapshot unchanged.
- T019. Selected only filters the recorded replies without changing their
  order or event numbers. Empty results, context warnings and switching
  workers work with illustrative motion stopped. The local Follow test
  provides a selected File to the browser. Refresh, stale session rejection
  and invalidation of a changed queue use the real reader.

An independent review checked the in-page selection, cancellation and
authority boundary. The drag payload contains a fixed marker only.
An isolated uv tool install of the locally built wheel generated
`alveo team office --demo --output demo.html`. Offline Chromium verified
the simulation label, six selectable workers, a backend selection and
both desktop and phone layouts. The four UI resources in the wheel matched
the sources below byte for byte. Parallel changes elsewhere in the checkout
are outside this verification. This build carries no release approval.

```text
0dee914dd59201fb4f3afd326b37f75e2bde0fdf21c1cb2c4ca57ef1653cf228  alveo_cli-0.1.0a1-py3-none-any.whl
ec265fdcff30a4dd9471c5cfe621d3698a97b34546d02e3c398ae1cce86dbfa8  src/alveo/ui/office.html
a79987bdd9af6c0406ada10304736c522e001b542b99be55c9dca6d8d711d8da  src/alveo/ui/office.js
e4fa02b88a80eba88699e5a9f704fdf0874917ee3dfc65ad04159f3f456eae0d  src/alveo/ui/office.py
23a90aa29fa478950c95ce732b083653b149426d87d1bc2ee6945c7243578ccc  src/alveo/ui/isometric.js
ea51fa18251a48e400ad4cacecee2afc4e28dc3e6145451cb52f297f6c7056d7  tests/acceptance/office.cjs
```

T020 remains open. Browser navigation to host chats needs separate
owner approval and a host binding that keeps identifiers private.

## Demo and keyboard follow-up

On 2026-12-15, the offline browser test failed when selecting a filtered
reply removed the focused button. It also exposed a copyable planning
prompt for an employee in a demo without a feature queue. The revised
view focuses the selected worker and disables planning in both demo
variants. The command above ran in two parts with the same environment.
All 27 unit and integration cases passed in 23.47 seconds. The Chromium
test passed in 29.98 seconds at both 1400 and 390 CSS pixels. This check
used the local rendered page. It did not open a project chat.

```text
7ef1627e3c6271655e8352e50b81dcc337ef88efd7a99043f42e7c71ad84ddc9  src/alveo/ui/office.js
5e4545c4b82f86e7aead49622d17c921d4ef21d93fb289810d239b9495f35236  tests/acceptance/office.cjs
```
