# Minimum team preview

[FR-024-003 and SC-024-003](../spec.md) · [T003](../tasks.md)

A fresh Balanced preview includes `team.route`, `team.reason`,
`team.participants` and `team.reviewers` in the same approval digest.
Participants include the coordinator and every independent reviewer due
after checks. Each participating chat counts once. The configured roster
does not change. The author role on a task still describes the job when
the coordinator handles it.

| Route | Selection | Initial author calls | Participating chats for one task |
|---|---|---:|---|
| `exact-edit` | Eligible standalone request with a unique, verified line replacement | 0 | Coordinator and reviewer |
| `coordinator` | Eligible isolated change with a read-only test | 1 | Coordinator and reviewer |
| `specialist` | No local author permission, risk, uncertainty or ineligible scope | 1 | Coordinator, specialist and reviewer |

The first two routes require the existing `coordinator_author` opt-in on a
capable host. For a single explicit scope with that opt-in, an idle backend
author for unittest or frontend author for web wins a roster tie. Assigned
roles and matched task hints still take priority. Grouped authors and
parallel reviewers appear only as bound by the approved plan. The preview
does not add a confirmation or grant any new authority.

## Local verification

On macOS arm64 with Python 3.13.8 and pytest 9.2.0, eight initial cases
failed before implementation. Seven lacked a team preview and the
unassigned payment change went to the architect despite an idle backend
author. All nine final cases passed, including a web availability check.
The CLI tests used temporary local project journals, synthetic host
observations and a simulated passing test runner. They verified the
reserved author calls and the actual independent review destination after
checks. There were no live model calls or latency measurements.

```sh
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ALVEO_TEST_CHAT_DOCKER=0
export SPECIFY_FEATURE_DIRECTORY=specs/024-decision-context SPECIFY_FEATURE_NO_PERSIST=1
.venv/bin/python -m pytest -p no:cacheprovider -q tests/integration/test_minimum_team.py
.venv/bin/python -m pytest -p no:cacheprovider -q \
  tests/integration/test_{minimum_team,balanced,coordinator_author,grouped_proposals,adaptive_execution,review_continuity,exact_edit}.py \
  -k "not installed" --tb=short
```

The second command passed 95 tests, including the nine above. It excluded
the installed-wheel test. Run it in Bash or Zsh for brace expansion.
Ruff 0.17.7 lint and formatting passed for the new module and tests.
Mypy 2.4.1 checked the module in strict mode.

| Input | SHA-256 |
|---|---|
| `spec.md` | `c2465a78a53a8ec5f351763d3246b5dabff8df6dc80439198db4fc28244f89fd` |
| `src/alveo/orchestration/minimum_team.py` | `7bfd6e3131f24e11625035e1ea95202f933abfb8e3803ec069a1f012d534efd3` |
| `src/alveo/orchestration/project_chats.py` during the nine-case check | `796e495660c078fdf249c413e4d5d993ac165ebd5ca767630f0351e5f84eed65` |
| `tests/integration/test_minimum_team.py` | `f6fbc104d9cfb22132c03441916df57caf60598251dc129aebe89b7ef68e1080` |
