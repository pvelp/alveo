# Integrated acceptance for scoped workspaces

[005/T012](../tasks.md) covers [FR-005-012](../spec.md) and the existing
[review and effect boundaries](../contracts/state-transitions.md).
[ADR-021](../../../docs/project/adr.md#adr-021--scheduler-observations-and-local-integration-evidence)
records the local design.

## Trusted coordinator flow

1. A running lease supplies `Workspace.stage`. For work combining accepted
   dependencies, call `collect_changes` with their original results and exact
   verification proofs in package dependency order. The coordinator holds the
   project lock while checking the live lease, journal head, project, repository
   identities, target write scope, preimages, accepted reviews and policy.
   Each path has one writer. Overlaps require a new reviewed assignment.
2. Keep the staged bytes private. `WorkerResult.manifest` returns the bytes for
   the result artifact referenced by the verification profile. It binds the
   selected tasks, generation, package, changed paths, before and after hashes,
   command IDs, argument digests, exit codes, blockers, next steps and check
   revision. The host retains the artifact and staged bytes. It submits the
   digest under the worker's lease and confirms cleanup separately. Command
   results are reports. They cannot establish a passing review.
3. The trusted verifier supplies `IntegrationChecks` to `verify_acceptance`.
   Use deterministic, bounded host functions with a reviewed revision. No
   worker script or argument is evaluated. Under the project lock, the verifier
   reconstructs the scoped postimages from current project inputs and compares
   contracts and file hashes. It runs independent contract and security checks
   per repository and an end-to-end check over the combined immutable files.
   The receipt includes content revisions of these selected trees, distinct
   from the original Git commits. A partial failure, missing observation,
   checker exception, pending blocker or nonzero command exit blocks acceptance.
4. Existing policy and budget checks control repair. An independent reviewer
   and a separate human approver are required for an eligible retry. Consumption
   checks the exact latest verification event and current files again. The
   coordinator can stage the expected-hash checkbox edit through the existing
   Spec Kit handoff. The owner retains control of editor-managed files.
   This boundary does not authorize a remote merge, push or deployment.

## Verified cases

The 22 tests in `tests/orchestration/test_integrated_acceptance.py` include
a single-repository retry with bounded exhaustion, two real Git repositories,
an accepted dependency collected under a new lease, overlapping outputs,
partial failure, independent reviewer and authority checks, a legacy unverified
workspace receipt, stale evidence during and after review, wrong generation,
duplicate and undeclared files, substituted checks and the exact owner handoff.
Tests use private temporary project and SQLite journals. The verifier's local
test functions check fixture content, contract bytes and combined version
compatibility. No external runtime, production application or deployment
environment was qualified.

## Cross-component checks

On 2026-12-12 all 274 cases below passed on macOS ARM64, Python 3.13.8,
SQLite 3.54.1 and pytest 9.2.0. The source checkout was based on
`c701f804eca59e4d58c5ab3df12c2571ac9d81fc`. This includes the CLI checks
for [advisor refresh](advisor-triggers.md) and [approval scope](team-scaling.md).
The advisor compared a previous JSON checkpoint with a changed backlog and
suppressed an unchanged proposal. The decision preview returned exactly the
same fingerprint for bound scheduler packages and for a capacity-only refresh.
[Lifecycle replay](lifecycle-hooks.md) records the dedicated producer tests.

```sh
.venv/bin/pytest -q --tb=short \
  tests/orchestration/test_advisor_inputs.py tests/orchestration/test_advisor_cli.py \
  tests/orchestration/test_team_decisions.py tests/orchestration/test_integrated_acceptance.py \
  tests/orchestration/test_repair_exhaustion.py tests/orchestration/test_hook_replay.py \
  tests/orchestration/test_leases_and_cancel.py tests/orchestration/test_multi_repo_scopes.py \
  tests/integration/test_canonical_task_updates.py tests/integration/test_context_assembly.py \
  tests/integration/test_experience.py tests/integration/test_release_gates.py \
  tests/integration/test_knowledge_reconcile.py
```

| Reviewed input | SHA-256 |
| --- | --- |
| `specs/005-orchestration/spec.md` | `bb6c952d1fd9085bc70bfb38cfcb0ef8e4af3044f0ec7bd0814c1b876449ee80` |
| `src/alveo/orchestration/integration.py` | `c702a442f70a7ab764055b1392a28912aad33187a84360f51c4e474b916c5ffe` |
| `src/alveo/orchestration/scheduler.py` | `a0a19fe1ad23e7f9a015e921f5531ae282c8a095654c89f50396fb286ad291d4` |
| `src/alveo/orchestration/convergence.py` | `db91ad36cf3f3e3a7f843b2ec9faa1bebe3580601986e34fa2d14b0d0fcf5a0e` |
| `src/alveo/security/verification.py` | `ac95eb07fea089312a0fe84825fe4577b29f747e022cf8685caba60428fb9afe` |
| `src/alveo/providers/specs/task_updates.py` | `44319176d4769fb90e5ee301355316e30934ef89d84d6bdccb7b6f569b4c51ad` |
| `tests/orchestration/test_integrated_acceptance.py` | `e34f2470a1683731438034287fa52c8264107f8258ebd897033ce948fc2b2ea6` |
| `src/alveo/cli/workflows.py` | `c2abad64825d23c1703cf5d1940681323058848b2e73e6361be25f7720e4ddbc` |
| `src/alveo/cli/team_decisions.py` | `9e22910671e16718b104537409c24ce263b0bd3d803ccd13fcd02f7d237878b6` |
| `tests/orchestration/test_advisor_cli.py` | `82ab47426b0acd2382fdf8956a35fc7f847055d8b8e83be8a5641ea40707c5f8` |

## Local distribution checks

On the same host, `sh scripts/check_distribution.sh "$(mktemp -d)"` ran with
uv 0.11.7, a private project environment and a populated offline cache. All
1,726 tests passed. Ruff 0.17.7, strict mypy 2.4.1 and the Sidecar schema
comparison passed. Both distributions installed and uninstalled through uv.
The wheel's Python sources matched the reviewed working tree.

A separate isolated uv invocation for each distribution used a disposable
registered project and the two-step recommendation fixture from
`tests/orchestration/test_advisor_cli.py`. In each project the CLI returned
attachment and planning triggers, suppressed an unchanged observation,
recorded a local review request and returned the same proposal fingerprint
for the partial API step decision. A fresh process read the same receipt.
No runtime permissions were granted. No publication or authenticated
external service test was performed.

| Local artifact | SHA-256 |
| --- | --- |
| `alveo_cli-0.1.0.dev0-py3-none-any.whl` | `1be6c8f76bd9f29de7d111c555dfd4ceda4eb2cdec67f9907a54b062607a91b3` |
| `alveo_cli-0.1.0.dev0.tar.gz` | `7848a03f6cf5ac6324809d1ad50c0ace454687a4c8c832632f3a32eb4fe10d36` |
| `sbom.cdx.json` | `fff5f6686e11b215e9f058c7f66caaa0448de53475c4e43aadfa9ae21e2cad72` |
