# Power authoring, convergence and Evolution evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11 with CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **1,006 tests** passed
without skips. Ruff lint and format, strict mypy and the generated Sidecar API schema
check passed. All 167 packaged files matched the verified source, including all 125
Python modules.

The wheel and source distribution each passed isolated `uv tool install`, concurrent WAL
checks, project reference lookup, standalone ledger verification, help for the new command
paths and removal from the isolated tool store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `39524468980a473ec3f259b8d40aa3133cd5a4323cf01ff331e7b4a0022de676` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `6b46a4a874079000e2467896e8d893020d137e84044918ecfefcbd9a61c59f5e` |
| `sbom.cdx.json` | `385b4eb2acaf85ba5c8aaf7ef8d90f1ede591c99cc9f478df2299e792d82fc6a` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 004/T010 | The mounted CLI validates and stages deterministic custom Power packages with exact dependency and legal notice pins. Static checks use independently approved intake trust. The signing command verifies an external detached signature over the exact lock. Registration uses the existing scoped lock journal and reviewed digest. Tampering, wrong scope and occupied destinations are rejected. | `tests/integration/test_power_authoring.py`, `tests/integration/test_locked_skill_lifecycle.py` |
| 005/T013 | The convergence coordinator records blocking verification and exhausted limits, requires a fresh owner decision for the current package and receipt, and admits one repair lease generation per approval. The scheduler keeps the project deadline and generation fence across restart, retry and recovery. Final acceptance requires current requirements and fresh qualified verification. | `tests/orchestration/test_repair_exhaustion.py`, `tests/security/test_acceptance_gates.py` |

## Verified foundations for open tasks

- `001/T005` proves that setup, init and attach use the existing manifest compiler.
  The interactive path produces the same digest as the agent and non-interactive flows for
  the same choices. An owner-private session resumes without retaining rejected credential-shaped
  input. Tests cover a first-write interruption, concurrent checkpoint publication, reopening
  a completed draft and a retargeted ancestor symlink. Agent and team creation wizards and
  additional execution-budget and automation inputs remain open. See
  `tests/integration/test_setup_parity.py`.
- `009/T006` verifies explicit owner-scoped import of the two pinned Learning Loop record
  formats, authenticated local scheduler evidence, exact upstream source digests, redacted
  private observations and explicit end-of-Operation capture for the native AI-DLC format.
  The Collaborative format supports capture at a reviewed stage gate. The owner attests the
  mapping to the upstream attempt where the upstream record omits it. Automatic invocation
  from a qualified workflow runtime remains open. See
  `tests/integration/test_evolution_capture.py` and the
  [pinned upstream audit](../../../docs/project/aidlc-upstream.md).
