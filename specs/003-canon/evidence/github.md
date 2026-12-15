# GitHub reference handoff verification

2026-12-15 · T019 · FR-003-019 · [Operator guide](../../../docs/github.md)

The [local coordinator test run](../../005-orchestration/evidence/resume.md)
included all 12 GitHub cases on macOS ARM64, Python 3.13.8 and pytest
9.2.0. Ruff 0.17.7 and mypy 2.4.1 passed for the new modules. Rerun
the subset with `.venv/bin/python -m pytest -q tests/integration/test_github_link.py`.

Fixtures exercised existing issue and pull request targets, reference-only
comments, owner review, reservation before host dispatch, an interrupted
handoff, exact observed body and permalink verification, and recovery
after the local task was replaced. The tests rejected stale source and
timestamp inputs, invalid URLs, missing provider or observation, repeated
reservations and aliases of the repository, target kind or feature path.
The canonical backlog and existing source stayed unchanged by the CLI.

Only the offline host contract was tested. No GitHub reads, writes,
account checks or credentials were used. A live host must verify connector
capabilities, repository, audience, account and observed remote state
before any separately approved operation.

## Tested SHA-256 values

```text
c0b843a8fc530b7bc66bff3ccbaac8f6a9d59f6e2266b2599460a83baa0f97d7  specs/003-canon/spec.md
5d21e9d4419cf440a855f3f89d7ca11677abf62f7ef861b613afcffe037fac33  src/alveo/cli/github.py
0fb85a1b015a153e2a4bcf7fb81489308f07fbdd80d0660954ab897fd77cd3c6  src/alveo/providers/backlog/github.py
07f7610ab69ba64a0bda3c3ad5efe1af0e0ed22de1ddd809fda987753157808d  tests/integration/test_github_link.py
```
