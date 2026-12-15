# Automatic planning verification

2026-12-15 · [ADR-042](../../../docs/project/adr.md#adr-042--automatic-planning-for-bounded-code-tasks)
· [FR-005-022 and SC-005-022](../spec.md#us2--automatic-code-planning)

On macOS ARM64, Python 3.13.8, uv 0.11.7 and pytest 9.2.0, an isolated
installation of the development Core wheel matched all 307 package files.
The wheel retains local 0.1.0a1 metadata. Its SHA-256 is
`79751a77a12871cbee7d8b3aa79e4636c9cb41c1589dd7f1c42f42485d4de6b5`.
SHA-256 prefixes of the feature specification, ADR file and planning
test file were `d928bcf13e717321`, `cefffbf41b6379df` and `b5f6acea8fdb959d`.

With the locked offline uv cache, pinned local images, verified tool
archives and Docker available, run the following in Bash with
ALVEO_WEB_STORE and ALVEO_BROWSER_STORE set to the prepared private stores.

```bash
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ALVEO_TEST_CHAT_DOCKER=1
python -m pytest -q -rs --tb=short \
  tests/integration/test_{chat_planning,team_chat,chat_delivery,balanced,web_delivery,frontend_delivery,chat_team,start}.py \
  tests/unit/test_start_*.py tests/acceptance/test_start_installed.py \
  tests/acceptance/test_documentation.py
ruff check src tests
ruff format --check src tests
mypy src
git diff --check
```

All 200 selected tests passed with no skips. Ruff checked formatting on
484 files and mypy checked 230 source files. A separate overlapping
39-test run included release artifact checks and a fresh installed
automatic assignment. This is a focused regression run.

Initial failures reproduced the missing automatic path and a web preview
for an unsatisfiable collection task. The new tests cover standalone
Python and web selection, stale approval, busy or missing recipients,
mixed or unsafe scopes, symlinks, existing files and text-only fallback.
Independent review identified false positives for deferred builds,
missed build requests and ambiguous filenames. Added English and Russian
cases, root file and quoted runtime-like filename tests, then verified
the fixes. Literal matching still requires human review of intent.

The installed automatic preview on the owner's project produced the
same staff, target files, messages, profile, reviewer, repair budget and
retirement of a stale proposal as the independently prepared explicit
preview. Their approval digests differed because the inputs differed.
The journal was unchanged. The live run used the exact explicit plan
the owner approved. See the [separate live record](../../011-release/evidence/native-chat-delivery.md).
