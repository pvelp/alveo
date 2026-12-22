# T031 · Local Core security control review

2026-12-20 · Darwin arm64 · Python 3.13.8 · SQLite 3.54.1 · pytest 9.2.0.

Two independent Codex reviewers worked in separate contexts without changes
to the implementation. One evaluated the Core release controls under
[ADR-027, ADR-032 and ADR-045](../../../docs/project/adr.md). The other
mapped the [threat model](../../../docs/project/threatmodel.md) to existing
control tests. Both recomputed the initial content digest. Their decisions
are scoped to the local Core profile. Neither is a third-party certification,
a signed release receipt or a finding about live infrastructure.

| Input | SHA-256 |
|---|---|
| Initial [Core snapshot](core-summary.json) | `6cf4385261c42481d8bc0d2074772fd714d4076cfbf45b066f94bb2b0910e51d` |
| With four new regression cases, before task checkoff | `67aa919d5448266d1d4b9bfe852ed97ad3e3af83874145c28c778e56c9ef9a67` |
| test_workspace_context.py | `f84a85e92ab2a765fd376b6c9357e2f3f5bb306c2c3c220cbb9e3ea156163c4f` |
| test_restore_and_ownership.py | `9351a987f8a32c0143dc2702e9b51963bdc1b5a6f568fe237c5e5dfc3ed95c46` |

## Decisions and remediation

The release reviewer passed 85 checks in 15.10 s. A first run stopped in
rollback staging before the simulated interruption. A prepared private uv
cache let the reviewer verify recovery. The reviewer compared
[publish permissions](../../../.github/workflows/publish.yml) and
[Core build steps](../../../.github/workflows/core-candidate.yml) with the
[publication check](../../../scripts/core_publication.py) and
[release rules](../../../src/alveo/quality/release.py). The review covered
owner approval and signature, artifact identity, job permissions, revoked
grants, replay protection and rollback. Repeated all 85 checks after adding
the regressions, with the local cache, in 16.04 s.

The policy reviewer passed 1,156 checks but withheld approval for TM-04.
The prior suite tested two workspaces and revocation separately. No product
defect was observed. The new [workspace test](../../../tests/integration/test_workspace_context.py)
warms separate caches with identical employee, project, task and document IDs
in personal, commercial and employer workspaces. Each loses its assignment
in turn. Cached resolution, direct fetch and selection from another session
must reject that assignment. Both unaffected assignments keep their original
digest, cache hits and distinct contents.

The reviewer also recommended stronger TM-07 evidence. The new
[restore test](../../../tests/orchestration/test_restore_and_ownership.py)
backs up a sealed claim and its uncertain outcome. It observes the real audit
validator during restore, compares both event identities, payloads and clocks,
checks the unchanged live head and requires reconciliation before admission.

**Recheck passed.** The independent policy reviewer reran the expanded
matrix on the second digest. All 1,160 tests passed in 53.43 s without
skips. Both new controls were independently verified and the digest matched
before and after the run. No findings remain in the reviewed scope.
The [integrated rerun](verification.md#core-after-independent-review)
reconciles the reviewed inputs with the subsequent task checkoff.

| Control | Existing evidence under tests/ |
|---|---|
| TM-01 · Authority | security/test_grant_lifecycle.py and test_human_gates.py |
| TM-02 · Isolation | security/test_worker_profile.py and test_broker_boundary.py |
| TM-03 · Intake and preservation | security/test_safe_intake.py and integration/test_attach_ownership.py |
| TM-04 · Tenant and audience | security/test_network_and_audience.py, integration/test_knowledge_acl.py and test_workspace_context.py |
| TM-05 · Recovery | orchestration/test_effect_crash_windows.py and integration/test_coordinator_crash.py |
| TM-06 · Data boundaries | security/test_privacy_flow.py, integration/test_learning_promotion.py and test_release_claims.py |
| TM-07 · Evidence | security/test_audit_integrity.py, orchestration/test_integrated_acceptance.py and test_restore_and_ownership.py |
| TM-08 · Resource limits | orchestration/test_budget_accounting.py, test_hook_replay.py and test_leases_and_cancel.py |

## Reproduce the checks

Use a prepared local uv cache and Bash. These sets overlap. The maintainer
suite initially passed 434 tests with ten setup errors when the sandbox
denied cache access. All 444 passed with offline cache access in 30.09 s.

```bash
export UV_OFFLINE=1 UV_PYTHON_DOWNLOADS=never PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export ALVEO_TEST_CHAT_DOCKER=0 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
.venv/bin/python -m pytest -q tests/contract/test_{core_publication,ci_security}.py tests/integration/test_{release_gates,coordinator_crash,reassignment}.py tests/integration/test_chat_cycle.py::test_revocation_disallows_stale_refresh tests/integration/test_chat_cycle.py::test_ambiguous_grants_need_selection tests/integration/test_learning_transfer.py::test_exact_predecessor_after_failed_trial_or_signed_rollback tests/integration/test_local_update.py::test_interrupted_activation_reports_reproducible_rollback
.venv/bin/python -m pytest -q tests/security tests/orchestration tests/integration/test_{attach_ownership,bootstrap_preimage,canonical_task_updates,coordinator_crash,discovery,feature_context_isolation,knowledge_acl,learning_promotion,learning_sanitization,learning_transfer,locked_skill_lifecycle,portable_registry_bundle,recurring_practices,release_claims,workspace_binding,workspace_context,workspace_employees,stage_summary,reassignment}.py tests/contract/test_{local_storage,learning_evals,knowledge_queries}.py
.venv/bin/python -m pytest -q tests/security tests/contract/test_{ci_security,distribution_checksums,core_publication,core_distribution,secret_checks}.py tests/acceptance/test_release_record.py tests/integration/test_{release_claims,release_gates,power_permission_boundary,package_recovery,registry_distribution}.py
```

## Artifact identity

A fresh offline build of the development snapshot matched the preceding
wheel, sdist and dependency constraints byte for byte. The CycloneDX serial
number and generation timestamp differed. The new inventory was checked
against its own local hash. This detects drift during testing and confers
no publisher identity. Kingfisher 2.22.0 passed the distribution scan with
credential validation disabled. Both packages passed separate offline
uv installations with mandatory WAL checks. The [slot probe](upgrade.md)
also restored the alpha.4 launcher and verified project preservation on
the rebuilt wheel with one pair per site type. Local metadata still says
0.1.0a1. No version-ordering or publication claim follows.

| Rebuilt file | SHA-256 |
|---|---|
| Wheel | `cab773a91fd18260557f59f6f51aee2b3db55a6774ac6c58f23de854f484f793` |
| Source archive | `86293c4bd729645d4b9a32f8860a6a0bf268a0f37ae726ed3771a6c68e0e65d3` |
| constraints.txt | `daa6d7f39cc51b2534a1c50a032360fd10292cc794e942283b20ad2bf1a0505c` |
| sbom.cdx.json | `cf014ea4a33793aa41b11520d996f558c202824402ce822b65cf25407ab15095` |
| SHA256SUMS | `c2bca71f7966934df779016c9b4039d492017df771810be38834b552c996f4fa` |

No hosted protection settings, independent operator sessions, Linux host
controls, live provider isolation or Full integrations were attested.
Recheck the final clean revision, platform evidence, live settings and
release artifacts before a publication decision.

## Installed scope check

Ran `alveo audit readiness --profile PROFILE --json` from the rebuilt
wheel in a fresh temporary home with no campaign. The read-only results
agree with the [qualification guide](../../../docs/releases/qualification.md).
An exit status of zero for a checklist means that the list was produced.

| Profile | Result | Live profiles | Required checks | Verified profiles |
|---|---|---:|---:|---:|
| core | not-required | 0 | 0 | 0 |
| core-codex | checklist | 4 | 28 | 0 |
| full | checklist | 8 | 59 | 0 |

This distinction also applies to the [operator rehearsal](beta.md).
Passing a local chat input to the installed CLI cannot demonstrate
delivery through an authenticated client.
