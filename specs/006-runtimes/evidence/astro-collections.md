# Static collection verification

2026-12-15 · T043 · FR-006-023 · SC-006-023 · [ADR-056](../../../docs/project/adr.md#adr-056--check-astro-content-collections-in-isolation)

## Installed run

The [collection command](../../../docs/astro.md#check-published-articles-and-an-empty-collection)
ran from a locally built wheel on macOS 26.6.2 arm64 with Python 3.13.8,
pytest 9.2.0 and uv 0.11.7. Reuse an approved private inventory with
`site/package.json`, `site/package-lock.json` and `cache/` as described
in [the original build observation](astro.md). Set `ALVEO_ASTRO_QUALIFICATION`
to its root and `ALVEO_WEB_STORE` to the prepared private web cache.
The installed Python chat journeys also require their pinned image.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
ALVEO_TEST_CHAT_DOCKER=1 ALVEO_ASTRO_DOCKER=1 .venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/contract/runtimes/test_astro.py tests/acceptance/test_astro_installed.py \
  tests/contract/test_core_scenarios.py tests/acceptance/test_start_installed.py \
  tests/acceptance/test_chat_code_installed.py
node --check src/alveo/providers/runtimes/astro_build.cjs
```

70 passed in 92.10 seconds across this combined selection. The two
installed Astro cases ran the real compiler. Core keeps preview and
denial tests. Only the exact external cases require additional environments.

- Real Astro 7.5.1 used 266 verified packages under Linux arm64 with
  Node 24, parse5 7.3.0 and entities 6.0.1. The image was
  `docker.io/library/node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8`.
  Manifest and lock SHA-256 values were
  `ae456420e7483622a7fb6276ecc13fc95779950701263090f62df4c7e547f94b`
  and `39324571342a7a8209a92f47530e155aa0d0f10ea81a14744ad8d9331dc4dd78`.
- One reviewed digest produced one HTML page for the populated collection
  and one for the independent empty snapshot. The host retained the original
  content sources and no project installation or output tree.
- Removing the filter, hiding the published title with an inline style,
  or generating an otherwise unmarked draft page failed the populated run.
  Hiding the empty message from accessibility failed the empty run.
  Independent review prompted a regression where hidden intervening
  text split the draft title. The original check passed that fixture
  incorrectly. Checking the visible text stream as well caught it.
- Contract tests separately simulate stale assertions, changes to files,
  parser or inventory, unapproved inputs, malformed second results and
  failures between builds. They do not substitute for the installed runs.

Only static markers and selected routes were observed. No client layout,
site checkout, live host turn, dependency download or deployment was tested.
The check confers no chat assignment, write permission or task acceptance.

## Reviewed inputs

Local tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc`.
SHA-256 digests follow.

```text
3d55f5409d1150d5e1cbaaf74364bb169a091d7c11f6d35d13728145308b7e1f  specs/006-runtimes/spec.md
65de5e98e656ee2858812f02022845795ad94092942199a1190a0d2a1b356471  specs/006-runtimes/plan.md
2c25dddaa965b932256a5523b507a69121b18413351ef318cd9d203b0fbf8521  src/alveo/cli/astro.py
314e2a705f4fac0b81c63ea06177280e2c0f391a123e7b987be3b5ace06f2456  src/alveo/providers/runtimes/astro.py
df1d972748afe9407a9aad59fa47316bec021915e648ee3d610e9481e7baa5f1  src/alveo/providers/runtimes/astro_collections.py
0e455cdc6854a345a9677da12a244602a0de7c883a51a732bec39058470e0463  src/alveo/providers/runtimes/astro_build.cjs
42446a346427d4b9b63beec9c7ab11b766c8f4c8e02d999c8766a38d550275b1  src/alveo/providers/runtimes/web_tools.py
7113f8d0e50314ec28702581ec1dc0dc17d736d9229d7f7b93e12cfc3d89b408  src/alveo/providers/runtimes/astro_lock.py
132289b355bc0058d94cc6cbba6d03e93edc675659f7c4365ea8f822258d6706  src/alveo/quality/profiles.py
150bb689c4e3145763c861050b4a6b7068ced3b4f5adfbb199d40c07eb13d96a  tests/contract/runtimes/test_astro.py
bbe6fae9cef4f613744b6d7104ebde56b49109c2c571d0358d531d2576160b37  tests/acceptance/test_astro_installed.py
0a37fbd93fcbf3f0de379164ff90a688d0a6609e6d7c3ef3dbb742cdb8fd2873  tests/contract/test_core_scenarios.py
fa3f356a6a5c4ea227d70692e2bab295d1ef7e1b98a7008d5f497aa3c52f6b88  docs/astro.md
```
