# Explicit behavior and private browser review

2026-12-15. T040 and T042 cover FR-006-022 and FR-006-024 under
[ADR-044](../../../docs/project/adr.md#adr-044--additional-execution-and-observation-boundaries).
The [operator guide](../../../docs/visual-checks.md) describes the input and private results.

## Reproduction

macOS ARM64, Python 3.13.8, pytest 9.2.0, Playwright Core 1.64.0
and the existing pinned local Docker images. Set `ALVEO_BROWSER_STORE`
to a previously prepared private React and browser tool cache. The
wheel fixture also needs its local uv cache.

```sh
.venv/bin/python -m pytest -q tests/contract/runtimes/test_visual_checks.py tests/acceptance/test_visual_checks_installed.py
.venv/bin/python -m pytest -q tests/acceptance/test_visual_checks_installed.py tests/contract/runtimes/test_frontend_{tools,browser}.py
```

Before the final assertion change, the first command passed 23 tests, including a clean wheel installation.
The second passed 45 tests including the same installed test, existing
browser interactions, layout checks, isolation and tool-cache contracts.
Ruff 0.17.7 lint and formatting passed on all five scoped Python files.
Mypy 2.4.1 passed on the CLI, runtime and testbox modules.

- The CLI originally lacked the command. Test-first checks then exposed
  a profile validation gap in draft mode. The final CLI accepts only
  the web, React and Next profiles. A bounded JSON behavior produces
  a readable Given/When/Then test and a validated Playwright array.
  The tests exercise interaction order, literal inputs, URLs and
  assertions. Duplicate keys, scripts, unexpected actions, external
  navigation and encoded credential patterns fail before execution.
- Approval binds the validated behavior, site hashes, root and store
  identities, profile, browser command and capture flag. Fixture checks
  reject stale approvals, source symlinks, overlapping storage and
  missing packages. Invalid image frames, stale publication and an
  existing destination leave no partial set or overwritten content.
- Real offline Docker ran Chromium against a synthetic HTML button
  and heading. A passing default run retained no images. A deliberately
  incorrect assertion failed all four contexts and retained no images.
  A passing opt-in run produced desktop and phone PNGs for both motion
  settings under the private store. The installed CLI separately built
  a synthetic React entry and captured four images from the static
  output. Neither test edited project sources or wrote a shared log.
- This is local observation evidence only. No live project, account,
  remote site, publication, visual quality judgment or physical device
  was exercised. The new capture path was exercised on static HTML and
  React. No Next-specific capture claim is made.

## Final assertion before capture

The review fixture changes a heading to `Saved` on click and to `Failed`
150 ms later. The previous runner reported a pass across four contexts.
The runner now repeats the final text, visibility or URL assertion after
the 250 ms observation interval and network idle. Inputs run once. This
checks the state at observation time. Later changes can still occur.

After the change, 25 tests passed in 63.29 s with the existing offline
tool stores. The transient success failed the browser run and delivered
no screenshots. The stable static and installed React cases still
published four private images each. The interaction test also exercised
the standard browser command across eight fresh contexts.

```sh
.venv/bin/python -m pytest -q \
  tests/contract/runtimes/test_frontend_browser.py::test_transient_success_cannot_publish_screenshots_of_a_failed_save \
  tests/contract/runtimes/test_visual_checks.py \
  tests/acceptance/test_visual_checks_installed.py \
  tests/contract/runtimes/test_frontend_browser.py::test_fresh_context_per_scenario_and_setting_with_real_interactions
```

## Reviewed inputs

The working tree was based on the private development baseline. The updated browser
command hashes below include the locked tools, isolation and runner
programs. A prior browser command approval needs a fresh preview.

| Browser command | SHA-256 |
| --- | --- |
| Standard | `fba30c9ee5af6de5994a9ba2ce138e2d4136c1e46ab5fab3830d92812cb0a5ec` |
| Private capture | `1ed9b7e113620fc7357a562987ff07c93f78ee69d334655c7159dd0c01d2c9d4` |

| File | SHA-256 |
| --- | --- |
| `specs/006-runtimes/spec.md` | `9e673d3bbebbd73a825c88a6943b37aff3dbbb1627fb07aa029e662649f2587c` |
| `specs/006-runtimes/plan.md` | `90c8b6a5622260218f4fd3db53c59e92e047cdf1ad01e991750a92b697a72827` |
| `docs/visual-checks.md` | `d34a9102c7c9e9a592508e2409ca7eba89b7bf98c4ade302865f5fc53202c62e` |
| `src/alveo/providers/runtimes/frontend_bootstrap.cjs` | `81b721c0c63d164959d058a7bf82385373cff24704b1838a40a586c1a8fdcac4` |
| `src/alveo/providers/runtimes/frontend_browser.cjs` | `55021ea0bc9995005c7ab45a5fe0b30459d283a59b2eb2bd8800b2127aaefc99` |
| `tests/contract/runtimes/test_frontend_browser.py` | `c27ea70fe47ee38592056635bea442c4ebdffe24cb449db23119892ba8b3175a` |
| `src/alveo/providers/runtimes/visual_checks.py` | `6b4abf9c6c88fb563f0a4e5c0f557a47b35b97ab0d846df621d69ee3538e3009` |
| `src/alveo/providers/runtimes/testbox.py` | `2b8a988637c07f40b3b3bab9ff3fbcf322fe709fcdd79ab08d2e7d1f122e0393` |
| `src/alveo/cli/visual_checks.py` | `6b496b012f40bdb49713c06d01216acb23cc7f1da1a2246fd20b85d00abd6d44` |
| `tests/contract/runtimes/test_visual_checks.py` | `5b211c0f3d5fb99ef6bca9bbef9f84a14d78079b7e9f0c0325e32ef09e557a73` |
| `tests/acceptance/test_visual_checks_installed.py` | `bda020d3eb6b5c110fd4a4c15fb23e12c47fe19101a1c08d10111ae13a05c040` |
