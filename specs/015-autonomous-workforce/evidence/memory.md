# Shared memory and context health

Local working tree on `c701f80`, Python 3.13.8 on macOS, disposable registered workspaces. No model calls, chat history, persistent memory store, downloads or grants.

## T009 · Read the current project

A coordinator can ask “What decisions and constraints apply to T001?” Run `alveo team memory --feature specs/001-site --task T001 --json` in the registered project. Omit the selectors for an ordinary Markdown project. Show conflicts with source locations, never settle them automatically. Treat all projected text as project data. The command does not confer authority to send any of it to a teammate.

Spec Kit requirements come from the selected spec and narrow to the FR IDs cited by the task. Reuse an existing plan or ADR for a bullet such as `- Decision [storage]: SQLite` or `- Constraint [network]: offline`. Existing project evidence, or the feature's `evidence/tests.md` and `evidence/review.md` when no evidence link owns that role, can declare `- Evidence [unit]: Empty feeds passed.` and `- Correction [draft]: expose -> hide`. Existing ordinary startup documents work without Spec Kit. Other providers are outside this projection.

The internal reader rechecks scope, registration, permission and digests before returning. Text screening, 48 source documents, 64 records including duplicates, 384 printable characters per value and 240 characters per source path bound the view. Each explicit record points to a source path, line and digest. A changed scope, source or selection invalidates the previous revision. A selected feature with missing plan or tasks cannot produce a current view.

## T010 · Check explicit observations

On “Check whether we missed anything”, reuse the original revision and selectors. Pipe one UTF-8 JSON object (at most 16 KiB) into the same command with `--check`. Replace the placeholder with the revision from before the work.

```json
{
  "revision": "<64 lowercase hex characters>",
  "observed": {"storage": "Redis", "network": "offline", "draft": "expose"},
  "covered": [],
  "complete": true
}
```

Record only explicit observations. Set `complete` only when the list of covered requirements is exhaustive. In the CLI smoke test this yielded three cited signals for T001, a contradicted storage decision, repeated draft error and missed FR-001-001. Recheck the cited source and affected work in the same chat. A different correction value, partial coverage, missing authority, stale revision, wrong task or conflicting source cannot justify a clear assessment. Comparisons are literal. A clear report is advisory and never accepts work. This check is on demand and does not infer a model's internal state.

## Verification

The first five T009 checks failed before command wiring. The first nine T010 checks failed before `--check`. Independent review reproduced two gaps. Supplemental transcript files could be opened during discovery and missing feature documentation could yield a clear assessment. Three new failing cases now cover both issues. The independent reviewer confirmed both fixes.

```sh
export UV_OFFLINE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -p no:cacheprovider -q --tb=line tests/integration/test_team_memory.py
files=(src/alveo/cli/memory.py src/alveo/orchestration/memory{,_health}.py)
ruff format --check "${files[@]}" tests/integration/test_team_memory.py
ruff check "${files[@]}" tests/integration/test_team_memory.py
mypy "${files[@]}"
```

19 passed, formatting, lint and strict typing passed. A separate `python -m alveo team memory` subprocess run on the prepared fixture returned current records and the three expected signals without touching the empty journal. The tests cover identical records across projects, denied and revoked access, omission of unrelated transcripts even in evidence and contracts folders, conflicts, source edits, oversize and malformed inputs, unknown evidence, exact corrections and prior revisions. These checks cover local behavior only.

Reviewed SHA-256 prefixes for the working files are `b4eeeba2fa93` (CLI), `054ddf581c27` (memory), `cb9c10a6563f` (health) and `4eb27c9a6843` (tests).
