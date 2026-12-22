# Verification · 2026-12-21

[Requirements](../spec.md) · [Tasks](../tasks.md) · [ADR-079](../../../docs/project/adr.md#adr-079--exact-replacements-in-balanced)

The pinned Spec Kit prerequisite checks located feature 021 without
changing the active workspace pointer. Each of four requirements has one
task and one acceptance criterion. T003 depends on T001 and T002. T004
is independent. No change to the catalog grants or public input schemas.

## T001 · Unique line

The initial tests reproduced an author call for both supported request
forms. The exact edit tests now cover English and Russian, preserving
indentation, Unicode and CRLF, and rejecting a concealed direction change.
Sensitive input, partial matches, extra instructions, wrong files, missing
or duplicate lines, writable tests and no-ops cannot skip authorship.
Independent review found a mixed-newline case that hid a duplicate line.
The reproduction failed before fixing selection. Bare CR and nonstandard
line separators now prevent this optimization.

The original 020 ten-task sequence was also checked offline. Fixture
source SHA-256 `8c21562cf10b32009d3d2e17c8aeccb4f5cc9bb4fb390ecac51bd6f80337c49d`.
For each original objective and source pair, use the public test as
read-only context and the module as the sole editable path. Eight light
and two full recommendations, zero exact edits. All ten tasks describe
behavior. No saving is expected on that sequence. No live comparison or
general speedup is claimed.

## T002 · Atomic receipt

The journal tests cover chained replay, stale and identical reservations,
malformed receipt rejection, rollback on second insert failure and recovery
after interrupted checkpoint publication. The two events use one SQLite
transaction. The pre-existing content-addressed private packet mechanism
remains separate. No pending author operation survives a committed pair.

## T003 · Model operations and verification

Real CLI with controlled host replies on a temporary registered project.
The same input and change were used for the first two rows. All three
cases also passed with offline Docker for test and integration execution.
An operation is an issued author or reviewer request. Local CLI operations,
owner approval and polling are excluded.

| Scenario | Author operations | Independent reviews | Test executions including integration | Result |
|---|---:|---:|---:|---|
| Ordinary worker | 1 | 1 | 2 | Patch awaiting acceptance |
| Exact replacement | 0 | 1 | 2 | Patch awaiting acceptance |
| Exact replacement with missing definition | 1 repair | 1 | 3 | Patch awaiting acceptance |

The failed first test requires a real author operation. The repair fixture
supplies the missing definition and preserves the requested line. The
session test verifies a zero repair cap. Additional cases cover stale
approval, attempted self-review, installed wheel restarts and unchanged
working files. No live model, provider latency, billing or production
quality was measured.

## Reproduction

On macOS with Python 3.13.8 and SQLite 3.54.1, the selected regression
set covered 488 distinct cases across runs. The first run passed 477
with eight fixture setup errors due to sandboxed uv cache access.
The offline installation rerun passed 38 including all eight affected
cases and one additional wheel test. Two final session and reviewer
tests passed separately. The Docker repeat passed three cases. Ruff
and formatting checked 670 files, mypy checked 294 and git diff --check
passed. This is a targeted development check, separate from release CI.

```bash
export SPECIFY_FEATURE_DIRECTORY=specs/021-fewer-model-turns
export SPECIFY_FEATURE_NO_PERSIST=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never
.specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks
.venv/bin/python -m pytest -q -p no:cacheprovider --tb=short \
  tests/integration/test_{exact_edit,chat_atomic_pair,coordinator_author,adaptive_execution,repair_chains,mutation_delivery,start,chat_session,worker_quality,foreground_coordinator,chat_cycle,trivial_delivery,group_advance,balanced,post_review,chat_delivery,chat_accept,chat_resolution,team_chat,install_skill,chat_team,balanced_validation,chat_conflicts,review_coverage,adaptive_balanced}.py \
  tests/contract/test_{public_surfaces,local_storage,speckit_tasks}.py \
  tests/contract/runtimes/test_mutat*.py tests/contracts/test_agent_skills_format.py
ALVEO_TEST_CHAT_DOCKER=1 .venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/integration/test_exact_edit.py -k 'passing_model_operations or failed_edit'
```

## T004 · Static research

See the [source review](upstreams.md) for the inspected revisions, license
considerations, applicability and limits of both upstream projects.
