# Feature selection when resuming an outstanding patch

[011/T027](../tasks.md) · [Plan](../plan.md#return-to-a-project-with-an-outstanding-patch)

On 2026-12-23 UTC the installed project flow exposed a mismatch between
the active Spec Kit feature and the owner of a pending patch. Confirmed
against the first release proposal and reproduced with two synthetic
features on public main `ece26f9`. The unmodified checkout failed the
new regression test. The fix scopes both the coordinator's suggested
action and its list of patch digests to the selected feature. Ambiguous
patches stay out of feature-specific suggestions.

Independent review also identified mixed-feature groups, Office decisions,
the Office summary and employee prompt, and the missing-checklist path.
The new tests reproduced these cases before correction. The reviewer
recommended merging after reinspection. The original delivery history
and separate owner acceptance remain intact.

The local read-only return check on the existing project offered no patch
under the default feature and exactly one under the original feature.
Neither return wrote to the working tree or sent a task. No user project
data is included in this change.

## Local verification

macOS ARM64, Python 3.13.8, SQLite 3.54.1 and uv 0.11.7 with cached
dependencies. Ruff and mypy passed. Both Playwright 1.58.2 Chromium
scenarios passed, including desktop and narrow layouts. The browser
regression reproduced an erroneous handoff count before correction.

357 targeted integration, contract and installed-package checks passed
without skips. Run with the locked development dependencies, cached
artifacts and local test images using Bash or Zsh.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 UV_OFFLINE=1 ALVEO_TEST_CHAT_DOCKER=1
python -B -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_office*.py \
  tests/integration/test_{chat_entry,beta_resume,chat_accept,chat_cycle,chat_delivery,chat_conflicts,chat_resolution,coordinator,start,start_idea,start_recovery,start_stack}.py \
  tests/contract/test_{public_surfaces,schema}.py \
  tests/acceptance/test_{documentation,plugin_entry_installed,start_installed,start_interactive_installed}.py
ALVEO_OFFICE_PLAYWRIGHT=1 python -m pytest -q tests/acceptance/test_office_browser.py
```

Qualification of the refreshed release proposal still requires its own CI.
