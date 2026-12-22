# Two-project employee isolation on an installed CLI

Partial evidence for T009 and FR-011-009 on 2026-12-15. Extend the
[installed journey](workspace-installed.md) with the same employee
holding two assignments in a shared workspace and journal. Both
projects use a request named change.md. Only one changes mid-task.

The [installed test](../../../tests/acceptance/test_workspace_installed.py)
rejects the obsolete approval and a cross-project replay. Neither
rejection writes the private packet. The untouched project's approved
packet matches its receipt and contains only the intended request.
The two project directories match the snapshot taken immediately after
the intentional edit. This verifies preparation only. A real Work/Codex
client round trip, reviewed return on this candidate and the full target
platform matrix remain outstanding.

## Integrated local verification

```sh
.venv/bin/python scripts/verify_scenarios.py "$PRIVATE/core.json" --profile core
```

All 13 local journeys passed on macOS ARM64, Python 3.13.8, SQLite
3.54.1 and pytest 9.2.0. Core reported 3,296 passes and no failures or
skips in 435.20 seconds. Journey 13 covered 379 checks including all
three installed workspace tests. The profile excluded 89 environment
cases by identity (73 Docker execution, two Compose, two native AI-DLC,
one local Chromium and 11 host or signed observations). The Chromium
office case passed separately with the [scoped picker](../../008-knowledge/evidence/office-queue.md).
The local wheel matched that earlier browser check byte for byte.
The working checkout uses development version metadata. No release or
real host qualification is implied.

| Input or result | SHA-256 |
| --- | --- |
| Candidate before and after | `24dbb6a504127b746f7242520d9cfc15e2a86d6c2075e2fcec2e15d80b66178c` |
| Wheel | `45cc54525bbefc1c2bea5f7e3293b74b16cb0cca4dbea18575a01eb9086cab6b` |
| Source distribution | `077e86aec025250259b3fce5a9f1ac33f2a782b2b662aa8dfa15912263b720a0` |
| Constraints | `ab1faa10410401bd2ee374e6423896197d858486672890e117e0e29a3808a53a` |
| Private Core report | `902059e8c867ff1c0609f4bb3724f1cecd258984f67465c01d1b042b7a88a433` |

## Integrated local verification on 2026-12-18

T009 remains open for reviewed external handoff and target platforms.
The local Core report now includes workspace enumeration in journey 13,
dependent delivery, foreground reconciliation and application in 5,
Desktop review in 9, and the offline study grader and daily learning
in 12. Previously, omitting the dependent-wave test file still produced
a passing journey in a constructed report. The regression test now
requires a not-run outcome for each missing file.

On Darwin arm64, Python 3.13.8, SQLite 3.54.1, uv 0.11.7 and pytest
9.2.0, the revised candidate passed 3,999 Core tests with zero failures
or skips in 509.12 seconds. All 13 local journeys passed. Journey 13
covered 393 checks including the clean installed distribution, migration,
two-project isolation, file exchange and six-preset context benchmark.
The deterministic input estimate still reproduced a 46.82% median
reduction. This measures neither model quality nor observed token usage.
The separate [paired review](../../009-learning/evidence/paired-review.md)
is outside the Core campaign.

The 92 exclusions were explicit. They comprised 76 provisioned Docker
checks, two Compose checks, two native AI-DLC checks, one Chromium check
and 11 separate host or signed checks. No authenticated campaign ran.
The fixture results cannot establish actual vendor access, independent
signatures or WSL2 compatibility. A preceding unprofiled run on an earlier
revision had 3,992 passes and 91 skips. Counts from different revisions
must not be combined.

The built-in verifier accepted the private report against the working
candidate. Reproduce in a locked environment with a populated local cache.

```sh
UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  .venv/bin/python scripts/verify_scenarios.py "$PRIVATE/core.json" --profile core
.venv/bin/python - "$PRIVATE/core.json" <<'PY'
from pathlib import Path
import sys
from alveo.quality.profiles import verify_suite
from alveo.quality.scenarios import candidate_digest
verify_suite(Path(sys.argv[1]).read_bytes(), "core", candidate_digest(Path.cwd()), {})
PY
```

| Input or result | SHA-256 |
|---|---|
| Candidate before and after | `9cfccf63246b109d3892d007051505afefdccfd37258cc03574a2e03f7a0c8ef` |
| Collection | `2e7692c4fe36b1411861db8d50a2f85c117c89ba790b94cbeca2cac11cba217b` |
| Private Core report | `fbecb6bb491001289fc8384a72523dfd4196b0727d857453aaaacef75c2924aa` |
