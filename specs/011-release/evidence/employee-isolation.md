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
