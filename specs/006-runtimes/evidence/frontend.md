# React, Next.js and Playwright in persistent chats

2026-12-15 · [ADR-040](../../../docs/project/adr.md#adr-040--react-and-nextjs-browser-checks-in-project-chats)
· [Requirements](../spec.md#us4--react-and-nextjs-in-chromium-p0)
· [Profile plan](../plan.md#react-and-nextjs-browser-delivery)
· [Sources and licenses](../../../docs/project/integrations.md#frontend-browser-profiles)

## Scope and environment

Local macOS ARM64, Python 3.13.8, uv 0.11.7, Apple Git 2.50.1,
Docker client and Linux ARM64 engine 28.5.1. The verified build used
Node 24.24.0, React 19.3.1, Next.js 16.5.1 and the Linux ARM64 SWC
package. The separate Playwright 1.64.0 image used Node 24.21.0 and
the browser manifest selected Chromium headless shell revision 1248.
The [tool pins](../../../src/alveo/providers/runtimes/web_tools.py)
and [lock](../../../src/alveo/providers/runtimes/frontend.lock.json)
identify the reviewed images and npm distributions.

The CLI, installed wheel, Git worktrees, Docker builds and Chromium were
real. The projects, Codex host turns, author proposals, repair and reviewer
answers were synthetic. No user site, live model account or external
destination was tested. No package publication or automatic acceptance
was part of the exercise.

## Reproduction

Use the locked development environment and an offline uv cache. Prepare
the two [browser profiles](../../../docs/cli-guide.md#test-react-and-nextjs-with-playwright)
in the same owner-only `STATE` directory. For previous suites prepare
[web](../../../docs/cli-guide.md#prepare-once-per-team) in `WEB_STATE`
and the [Python container](../../../docs/client-delivery.md#review-a-python-change).
Use native Linux images matching the host architecture.

```sh
umask 077
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_BROWSER_STORE="$STATE" python -m pytest -q -rs --tb=short \
  tests/acceptance/test_frontend_installed.py tests/contract/runtimes/test_frontend*.py \
  tests/integration/test_frontend_delivery.py
ALVEO_TEST_CHAT_DOCKER=1 ALVEO_WEB_STORE="$WEB_STATE" \
  python -m pytest -q -rs --tb=short --ignore-glob='*test_frontend_*.py'
ruff check src tests
ruff format --check src tests
mypy src
git diff --check
```

The frontend selection passed 137 tests in 351.70 seconds, followed by
the added documentation example in 37.62 seconds. These are 138 distinct
checks. The final tool subset passed 21 checks after an additional
rejection assertion. With browser opt-in unset, the earlier frontend
selection plus the installed documentation tests reported 112 passed
and 35 explicit skips. These repeat runs overlap. Ruff 0.17.7 checked
468 files for lint and formatting. Mypy 2.4.1 checked 222 source files.

The disjoint regression selection passed 2,905 tests in 404.37 seconds.
Fourteen skips covered three optional native AI-DLC, Sensor and Compose
checks and eleven separately authorized live or client checks. Across the
two selections and added example, 3,043 passed and 14 skipped out of
3,057 collected. The Git whitespace check passed.

## Acceptance observations

- **T034 · FR-006-019 · SC-006-011.** Scope tests covered extension
  selection, restricted configuration, immutable scenario paths, screening
  of decoded strings, duplicate keys, URL and selector grammar, stale
  source checks, limits, review and repair. The original Python and plain
  web contracts remained separate.
- **T035 · FR-006-020 · SC-006-011.** Verified 24 distinct package archives
  on ARM64. In a separate partial cache the Next preview requested exactly
  React, @next/env and playwright-core. Approval downloaded those three
  pinned archives. Both profiles subsequently returned ready without
  downloads (11 packages for React and 23 for Next including the browser).
  Unit checks separately covered stale approval, substitution, unsupported
  profile and native architecture mismatch.
- **T036 · FR-006-020 · SC-006-012.** Built real JSX and typed React
  component bundles with local styles and Next App and Pages Router static
  exports. Type errors, disabled checks, missing CSS and server-only
  rendering failed before browser execution. Tools were unpacked in
  temporary container storage. The general temporary directory uses
  noexec. Only Next has a separate executable tmpfs for its native compiler.
- **T037 · FR-006-021 · SC-006-012.** Exercised form filling, keyboard
  input, navigation, scroll, clicks and visible text. Checked independent
  storage, restricted requests, late exceptions, blocked resources, page
  errors and overflow isolated to one viewport and motion setting.
  Desktop uses 1280 × 800 and phone emulation uses 390 × 844. Both run
  with normal and reduced motion. A 250 ms final observation interval
  catches short delayed UI changes. Events scheduled later can be missed.
- **T038 · FR-006-019–021 · SC-006-011.** The stage boundary passes a
  maximum of 512 static assets and 8 MiB decoded data. Checked malformed
  paths, duplicate keys, wrong test counts, changed read-only checks,
  interrupted build and cleanup failures. Only the browser receives
  scenarios. Two separately assigned Next.js pages with distinct checks
  each passed four contexts. Integration retested both pages in eight
  contexts. The patch included both pages and excluded the read-only
  checks. The entire original checkout remained byte-identical.
  No host files are mounted. Runtime summaries contain state
  and counts. Browser activity and project console output stay private.
- **T039 · FR-006-019–021 · SC-006-012.** Each installed profile exercised
  the blog button with a wrong heading, a repair request to the original
  actor, a corrected heading, a distinct reviewer and integration. Each
  test stage ran four browser contexts. Final patch SHA-256 matched the
  private artifact, the original inputs were unchanged and acceptance
  remained false. A separate test loads the example directly from the
  [guide](../../../docs/cli-guide.md#example-browser-check) and verified
  that opening the menu reveals Articles in all four contexts.

## Review and limitations

Independent design and code review called for two separately confined
phases, verified stage identities, native-only executable storage, a
machine architecture check and union testing. An initial phone check
missed overflow when Chromium widened its layout viewport. Comparing
against the requested width fixed this. A delayed click error initially
passed because navigation had already reached network idle. Added an
explicit settling interval and final layout measurement. Follow-up review
found no remaining implementation blockers. A test isolation correction
removed an unintended Docker inspection in a cache fixture.

These results cover the [documented subset](../../../docs/cli-guide.md#limits)
on one host. They do not prove x86_64, WSL2, authenticated handoff,
arbitrary framework configurations, a production server, real devices,
visual quality or screenshot comparison. T018 and release gates remain
separate.


## Reviewed inputs

The base commit was the private development baseline. These SHA-256 values refer to
the scoped working files, including uncommitted changes. Runtime command
identities bind both stage programs, tool pins, images and isolation flags.

| Profile | Command SHA-256 |
| --- | --- |
| react | `d3e9fb8d1ded845f516b04e78984b2cd327d3d2446eae5ff80ca02dee47bfed6` |
| next | `aea496d229901b3d8f9cfa85c5d0b64eb984c8eb7c1892358585b1fc4d4e4efe` |
| web | `3dc3cfea170ccb0c32a836e01aacc1b876c164191032f2e080a097be330cc709` |
| unittest | `108ccc93ac30fefeb9dd32d342bbd7c00ed7f3fa11e5154033fcc774f953f204` |

| File | SHA-256 |
| --- | --- |
| `specs/006-runtimes/spec.md` | `44e184d2d39fc991dcc604da3045c89f6de0e1ca5ae86f3747d01da223c04510` |
| `specs/006-runtimes/plan.md` | `e154041e50d8e98e22e5268640fcfdff6be42dbfdc4b995c8cf5b021b3e386f4` |
| `docs/project/adr.md` | `6c453072e6ff567152920901469e7bbb1f94337abd4f4d5fb24752b26b0651a2` |
| `docs/project/integrations.md` | `7d786602203d2da666e6e6e6c6fe6a32b6cd5267d68b2c8748bdc4cab4927f82` |
| `docs/cli-guide.md` | `c4aa10d7c45258b9c0589bb088b61dcac06a92f040c6e5b4b537181605a9464b` |
| `README.md` | `1e20f56313f8421fff6a3fc810591d47e742a85d4f0cf921a9604c1500411a33` |
| `README.ru.md` | `a18d419b720929d1e5362571cf60dc30f9280339725b460b4530c29167362fee` |
| `src/alveo/catalog/skills/alveo/SKILL.md` | `a376d5209115b39d8f8bfc177cc87b383f90e3fbaedd5fed512a2c8f28b9378c` |
| `src/alveo/cli/project_chats.py` | `78b1956a8ad237575e920d112ad0d22fa882d77796a7c98b785cadf1cb4c7e8f` |
| `src/alveo/orchestration/chat_delivery.py` | `5ac756de9568d4dc333a562ee0cc41798c816233ccc81e36644ffb56d7eb4067` |
| `tests/conftest.py` | `2467a8112652aa88d3704993bcaf52ae829afe8d97ff4d205d53a6cb2384295f` |
| `src/alveo/providers/runtimes/code_contract.py` | `1860426dc8a5384a303e86250a8d29ed57d60451f0c3602ac1dab7aadbe7f0c5` |
| `src/alveo/providers/runtimes/chat_code.py` | `461ea0f3c2447e86cb11a8b89d81c3af9c7477337e1b24c1019169f186ea343f` |
| `src/alveo/providers/runtimes/chat_worktree.py` | `6b8763eb02e1c52690a7be9840ce3c6998417a79275ea1b28e677bba24295582` |
| `src/alveo/providers/runtimes/scenarios.py` | `8759559d60e3acf7ae3080fa335f053c731cdcad87428a1e34427a02aeb30208` |
| `src/alveo/providers/runtimes/codex_client.py` | `319061f0ed4ba2027bbe2afc5b3c4b327dcfd3415865193ab93959b31ed61b31` |
| `src/alveo/providers/runtimes/web_tools.py` | `5cef0a7979b80a52f5b2cd0078bb6edc984c779fa72b85fe09ab436cb1d01659` |
| `src/alveo/providers/runtimes/testbox.py` | `18f33c1ea5025c2651a148128ab11d81828c4a5c0ba28e0a1451f67ecee100e9` |
| `src/alveo/providers/runtimes/frontend.lock.json` | `1548e6d80f36ba98e1c293816793facde2278082faf0d1a22c455f399628e441` |
| `src/alveo/providers/runtimes/frontend_bootstrap.cjs` | `5f06308c848aff7c18b9982a0d8eafe84ddaec09a39d31f9b251147b148cacaa` |
| `src/alveo/providers/runtimes/frontend_build.cjs` | `246da56e1179d64765900105837da1f2c5bd5fdd108afc396cd194486cea500f` |
| `src/alveo/providers/runtimes/frontend_browser.cjs` | `a12dc69d0debc256457c77ecec2eeef38eae3499cb0847d0b07a8315c2ae53e9` |
| `tests/acceptance/test_frontend_installed.py` | `adf8c5b8e8a27b3cb8ba45278ebf278168d018392f7daf842d172a068ae94451` |
| `tests/contract/runtimes/test_frontend_browser.py` | `3104a5ad2e8822499ec69b917182df5178038762262d205bc8d34dd68f5aa8af` |
| `tests/contract/runtimes/test_frontend_build.py` | `dada07e3fe0aa2a2081366445e916e61bc28e85650eb3fbb47b0f8426166b23b` |
| `tests/contract/runtimes/test_frontend_scope.py` | `3d5d8bbc3d63a796620d6b6b6fe01542737923eb3056659124ee1164ade7e8f7` |
| `tests/contract/runtimes/test_frontend_tools.py` | `cd72d355be30e05f87f2d0152785cc8f27a327dd20380a5b314785c60b0642ca` |
| `tests/integration/test_frontend_delivery.py` | `5ec3147a8936f01db416062b6cb25348a74bd0c23f0f1c35f508fd6442ab0711` |
