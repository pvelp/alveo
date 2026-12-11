# Verified acceptance and recovery evidence

## Integrated verification

The source and tests in the revision introducing this record passed on macOS ARM64 on
2026-12-11. The run used CPython 3.13.8, SQLite 3.54.1 and uv 0.11.7. All **960 tests**
passed without skips, including local HTTP, AG-UI and real MCP stdio. Ruff lint and format,
strict mypy, and the generated Sidecar API schema check passed. All 160 files under
`agentfactory/` in the wheel matched the verified source, including 118 Python modules
and the packaged documentation Skill.

The wheel and source distribution each passed isolated `uv tool install`, project reference
lookups, standalone ledger verification, help for the new recovery, draft and portable
registry commands, and removal from the isolated tool store.

| Local artifact | SHA-256 |
|---|---|
| `agentfactory_cli-0.1.0.dev0-py3-none-any.whl` | `e36d7d5a8747522ba51dc959938d00c3bd639e27077f192f8e4e1431ddc90b39` |
| `agentfactory_cli-0.1.0.dev0.tar.gz` | `56e05bf234360a0b83c5bf173760b2c06d3058706d11b5db4e3872e633a15f82` |
| `sbom.cdx.json` | `a7dce74489bef325643dd2042b0ed4f4cba3ed707f59ec7847cf51f22e2a70fe` |

Run `sh scripts/check_distribution.sh` with an empty output directory to reproduce the checks.

## Completed task evidence

| Task | Verified behavior | Reproduction suite |
|---|---|---|
| 002/T011 | The scheduler requires a current, independent verification receipt for high-risk frozen packages and projects with a quality policy. Acceptance rechecks result and check bytes, policy content, optional waivers and reviewer identity. The latest exact assessment supersedes an earlier pass. The transition records its receipt as the cause and retries under journal CAS. Repair recommendations respect the owner's configured bound. | `tests/security/test_acceptance_gates.py`, `tests/orchestration/test_package_staleness.py` |
| 004/T014 | The mounted CLI transfers screened, inert roles, teams, Skills and Powers between distinct registered projects. The round trip verifies the origin's detached signature, both owner grants, exact file and dependency pins, legal notices and revocation. Staging preserves existing files and excludes credentials and private run history. | `tests/integration/test_portable_registry_bundle.py` |
| 008/T003 | Deterministic templates produce Markdown, Mermaid, HTML and authorized internal OpenAPI drafts. Each factual statement retains an exact current source. Apply uses a reviewed digest, atomic no-replace and a recoverable provenance receipt. Internal credential-shaped text is refused. Public previews accept released facts and block whole-contract disclosure beyond those facts. | `tests/integration/test_derived_outputs.py` |

Online validator qualification remains a separate runtime obligation. This path does not
consume reported or live claims as if they were qualified evidence. Manual review remains
available for existing packages whose policy and risk classification permit it. The scheduler
receives current policy and identity from a trusted local caller. Reassessment explicitly
acknowledges its predecessor so a delayed retry cannot undo a later failed decision.

## Verified foundations for open tasks

- `005/T010` captures the scoped SQLite run checkpoint and exact referenced artifact bytes.
  The archive can contain other rows from the same project scope. It rejects identifiable
  run history from a former registration. Restoration verifies the reviewed packet and produces
  an inert copy for reconciliation.
  Reattaching runnable state after revalidating grants, receiver state, leases and budgets
  remains open. See `tests/orchestration/test_restore_and_ownership.py`.
